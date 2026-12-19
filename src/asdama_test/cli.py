"""Command line interface: collect the data, index it, search it and serve the demo."""

import asyncio
import csv
import io
import json
import statistics
import sys
from collections import Counter
from collections.abc import Callable, Hashable, Mapping, Sequence
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import numpy as np
import typer
import uvicorn
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from asdama_test import PROJECT_NAME, __version__
from asdama_test.app import create_app
from asdama_test.clarity import load_probe
from asdama_test.collect import collect as collect_dataset
from asdama_test.dataset import Card, DataLayout, Review, read_jsonl
from asdama_test.evaluate import (
    EdgeReport,
    Outcome,
    RankedQuery,
    Report,
    SplitRun,
    evaluate_split,
    judge_result,
    report,
)
from asdama_test.evaluate import cross_validate as cross_validate_splits
from asdama_test.images import Box, load_image
from asdama_test.index import CatalogIndex
from asdama_test.index import build_index as build_catalog_index
from asdama_test.labels import read_labels
from asdama_test.logging import get_logger, setup_logging
from asdama_test.matcher import Candidate, Thresholds, Verdict
from asdama_test.ozon import OzonLayout, OzonProduct, label_sheets
from asdama_test.ozon import collect_ozon as collect_ozon_photos
from asdama_test.preview import side_by_side
from asdama_test.search import CardChecker, PhotoVerdict, Searcher, SearchResult
from asdama_test.settings import Settings
from asdama_test.split import Split, make_split, read_same_products, with_in_base

if TYPE_CHECKING:
    from asdama_test.training_set import SharedPictures, Source
    from asdama_test.vision import PhotoEncoder

app = typer.Typer(
    help=f"{PROJECT_NAME}: find an ASDAMA toy by its photo", no_args_is_help=True
)
console = Console()
log = get_logger(__name__)

_VERDICTS = {
    PhotoVerdict.FOUND: "[bold green]Товар найден[/]",
    PhotoVerdict.AMBIGUOUS: (
        "[bold yellow]Точный товар не определён: подходят несколько карточек[/]"
    ),
    PhotoVerdict.NOT_FOUND: "[bold red]Товар не найден в тестовой базе[/]",
    PhotoVerdict.UNCLEAR: (
        "[bold yellow]Игрушку не рассмотреть: она в упаковке, далеко или кадр "
        "нечёткий. Сфотографируйте её без упаковки и крупнее[/]"
    ),
    PhotoVerdict.NO_TOY: "[bold red]Игрушку на фото не найти[/]",
}
# The evaluation's report on the test photos as the search alone answers them.
_SEARCH_ONLY = "test (search only)"
# Seconds an evaluation waits for one check: long enough to sit out a rate limit.
_PATIENT_CHECK = 600
# Embedding a few photos at a time keeps their decoded pixels out of memory.
_PROBE_BATCH = 16
_OTHER_TOY = {
    Verdict.FOUND: "[green]Ещё одна игрушка на фото — найдена:[/]",
    Verdict.AMBIGUOUS: "[yellow]Ещё одна игрушка на фото — подходят несколько:[/]",
}


def configure() -> Settings:
    """Load settings, set up logging and return the settings.

    Every command calls this first. It runs in the command, not in the callback,
    because Click runs the callback before it parses the subcommand: `settings --help`
    would otherwise read and validate configuration just to print help.
    """
    settings = Settings()
    setup_logging(settings.logging)
    # Titles are Cyrillic, and a redirected stdout on Windows defaults to cp1252.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    return settings


def _version_callback(value: bool) -> None:
    """Print the version and exit, before any subcommand is resolved."""
    if value:
        typer.echo(f"{PROJECT_NAME} {__version__}")
        raise typer.Exit


@app.callback()
def main(
    _version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_eager=True,  # else no_args_is_help resolves first, before --version runs
            help="Show the version and exit.",
        ),
    ] = False,
) -> None:
    """Run the asdama-test CLI."""


@app.command("settings")
def show_settings() -> None:
    """Print the settings the application would run with, as JSON."""
    settings = configure()
    log.debug("showing settings")
    # Secret fields must be SecretStr: it dumps masked, where a plain str would leak.
    typer.echo(settings.model_dump_json(indent=2))


@app.command()
def collect() -> None:
    """Download cards, photos, reviews and review photos of the exported listing."""
    settings = configure()
    layout = DataLayout(settings.data.dir)
    stats = asyncio.run(collect_dataset(layout, concurrency=settings.data.concurrency))
    console.print(stats)


@app.command("collect-ozon")
def collect_ozon() -> None:
    """Download the photos of the Ozon toys that scripts/export_ozon.js exported."""
    settings = configure()
    layout = OzonLayout(settings.data.dir)
    stats = asyncio.run(
        collect_ozon_photos(layout, concurrency=settings.data.concurrency)
    )
    console.print(stats)


@app.command("label-sheets")
def make_label_sheets(
    rows: Annotated[int, typer.Option(help="Buyer photos per sheet.")] = 5,
) -> None:
    """Lay each Ozon buyer photo next to its product's photos, for labeling."""
    settings = configure()
    layout = OzonLayout(settings.data.dir)
    tiles = label_sheets(layout, rows=rows)
    console.print(f"{len(tiles)} фото на {len({t.sheet for t in tiles})} листах")


@app.command()
def finetune(
    epochs: Annotated[int, typer.Option(min=1, help="Passes over the photos.")] = 8,
    blocks: Annotated[
        int, typer.Option(min=1, help="Last blocks of the tower that learn.")
    ] = 4,
    batch: Annotated[int, typer.Option(min=2, help="Products per step.")] = 24,
    lr: Annotated[float, typer.Option(help="Peak learning rate of the blocks.")] = 1e-5,
    seed: Annotated[int, typer.Option(help="Seed of the batches.")] = 0,
    negatives: Annotated[
        int, typer.Option(min=0, help="Unshown Ozon toys per step as wrong answers.")
    ] = 24,
    lookalikes: Annotated[
        float,
        typer.Option(
            min=0, max=1, help="Share of a batch for variants of its figures."
        ),
    ] = 0.5,
    augment: Annotated[
        bool, typer.Option(help="Show buyer views freshly augmented at each step.")
    ] = True,
) -> None:
    """Fine-tune the embedder on the training set, apart from the evaluation.

    Trains and validates on data/splits/training.json, which `training-set` makes,
    and saves the epoch that validates best under data/models, named by the time it
    started so that no probe or index made for older weights takes it for theirs.
    """
    from asdama_test.finetune import TowerTuner, TuneOptions, all_photos
    from asdama_test.finetune import finetune as train
    from asdama_test.training_set import (
        TrainingSet,
        distinctive,
        negative_galleries,
        ozon_toy_groups,
        products_by_part,
        same_products,
        training_products,
    )
    from asdama_test.vision import detector_name

    started = datetime.now()

    settings = configure()
    layout = DataLayout(settings.data.dir)
    chosen_path = layout.splits / "training.json"
    if not chosen_path.exists():
        console.print(f"[red]Нет {chosen_path}: сначала asdama-test training-set[/]")
        raise typer.Exit(1)
    ozon = OzonLayout(settings.data.dir)
    ozon_products = read_jsonl(ozon.products, OzonProduct)
    ozon_labels = read_labels(ozon.labels)
    toys = training_products(ozon, ozon_products, ozon_labels)
    cards = read_jsonl(layout.cards, Card) + read_jsonl(layout.unlisted_cards, Card)
    shared = _shared_pictures(layout, ozon, ozon_products, cards)
    # A picture several listings share is no product's own right answer.
    galleries: dict[tuple[Source, int], tuple[Path, ...]] = {
        ("ozon", toy.key): distinctive(toy.gallery, shared.shared) for toy in toys
    }
    galleries |= {
        ("wildberries", card.nm_id): distinctive(
            layout.card_photos(card), shared.shared
        )
        for card in cards
    }
    listing_of: dict[Hashable, tuple[Source, int]] = {
        ("ozon", int(path.parent.name)): ("ozon", toy.key)
        for toy in toys
        for path in toy.gallery
    }
    listing_of |= {
        ("wildberries", card.nm_id): ("wildberries", card.nm_id) for card in cards
    }
    chosen = TrainingSet.load(chosen_path)
    products, held_out = products_by_part(chosen, layout.root, galleries)
    unshown = negative_galleries(
        ozon,
        ozon_products,
        ozon_toy_groups(ozon_products),
        {p.toy for p in chosen.photos} | set(chosen.twins.values()),
        shared.shared,
    )
    crowded = {
        layout.root / label.photo
        for label in (*ozon_labels.values(), *read_labels(layout.labels).values())
        if label.other_toys
    }
    # By the weights' content: a retrained detector keeps its file name.
    detector = detector_name(settings.model)
    boxes = _photo_boxes(
        settings,
        layout.root,
        [*all_photos([*products, *held_out]), *(p for g in unshown for p in g)],
        layout.cache / f"boxes-{detector}.json",
    )
    sample = Table("Часть", "Источник", "Товары", "Фото", title="Выборка")
    for part, group in (("train", products), ("val", held_out)):
        for source in ("ozon", "wildberries"):
            these = [p for p in group if p.source == source]
            photos = sum(len(p.buyer) for p in these)
            sample.add_row(part, source, str(len(these)), str(photos))
    sample.add_row("неверные ответы", "ozon", str(len(unshown)), str(len(unshown)))
    console.print(sample)
    model = settings.model
    # A Hugging Face id or a local folder; either way its last part names the model.
    name = Path(model.embedder).name
    stamp = started.strftime("%Y%m%d-%H%M")
    out = layout.models / f"{name}-ozon-wb-b{blocks}-{stamp}.safetensors"
    options = TuneOptions(epochs, batch, lr, seed, negatives, augment, lookalikes)
    tuner = TowerTuner(model.embedder, blocks, model.device)
    result = train(
        tuner,
        products,
        held_out,
        boxes,
        options,
        out,
        negatives=unshown,
        crowded=crowded,
        same=same_products(shared.links, listing_of),
    )
    table = Table(
        "эпоха", "loss", "все", "Ozon", "Wildberries", title="Top-1 на отложенных"
    )
    for label, row in [("до обучения", result.baseline), *_epoch_rows(result.epochs)]:
        loss = f"{row['loss']:.3f}" if "loss" in row else ""
        shares = (row.get(key) for key in ("top1", "top1_ozon", "top1_wildberries"))
        table.add_row(label, loss, *("—" if s is None else f"{s:.0%}" for s in shares))
    console.print(table)
    console.print(f"Лучшая эпоха: {result.best_epoch}")
    console.print(f"ASDAMA_TEST_MODEL__ADAPTER={out}")


def _epoch_rows(
    epochs: Sequence[dict[str, float]],
) -> list[tuple[str, dict[str, float]]]:
    return [(str(int(row["epoch"])), row) for row in epochs]


@app.command("train-clarity")
def train_clarity() -> None:
    """Teach the search to tell a photo whose toy cannot be made out, on Ozon photos.

    Learns from the labelled Ozon buyer photos only, so every Wildberries photo still
    tests it, and only from those the embedder did not train on. Saves the probe
    under data/models, named after the embedder it was trained for, so training a
    probe for new weights never overwrites the one the settings use.
    """
    from asdama_test.clarity import UNCLEAR_AT, fit_probe, out_of_fold, probe_photos
    from asdama_test.training_set import TrainingSet

    settings = configure()
    ozon = OzonLayout(settings.data.dir)
    labels = read_labels(ozon.labels)
    chosen_path = DataLayout(settings.data.dir).splits / "training.json"
    trained = (
        {p.photo for p in TrainingSet.load(chosen_path).photos if p.part == "train"}
        if chosen_path.exists()
        else set()
    )
    photos = probe_photos(labels, trained)
    embedder = _encoder(settings).embedder
    vectors = np.concatenate(
        [
            embedder.embed([load_image(ozon.data / photo) for photo in batch])
            for batch in (
                photos[start : start + _PROBE_BATCH]
                for start in range(0, len(photos), _PROBE_BATCH)
            )
        ]
    )
    unclear = np.array([labels[photo].verdict == "unusable" for photo in photos])
    flagged = out_of_fold(vectors, unclear) >= UNCLEAR_AT
    # The adapter's name if any, else the base model's: what tells weights apart.
    weights = embedder.model_name.rsplit("+", 1)[-1].rsplit("/", 1)[-1]
    out = DataLayout(settings.data.dir).models / f"clarity-{weights}.json"
    fit_probe(vectors, unclear, embedder.model_name).save(out)
    table = Table("фото Ozon", "сколько", "названо «не рассмотреть»", title="Проба")
    table.add_row("игрушку не рассмотреть", str(unclear.sum()), _rate(flagged[unclear]))
    table.add_row("игрушка видна", str((~unclear).sum()), _rate(flagged[~unclear]))
    console.print(table)
    console.print("Доли — по пробам, обученным без этих фото.")
    console.print(f"ASDAMA_TEST_MODEL__CLARITY={out}")


def _rate(flags: np.ndarray) -> str:
    return f"{flags.mean():.0%}" if len(flags) else "—"


def _fingerprints(data: Path, paths: Sequence[Path], cache: Path) -> dict[Path, int]:
    """Return a fingerprint of each photo, computed once and then cached.

    A photo is known by its path, size and modification time, so one replaced on
    disk is fingerprinted again.
    """
    from asdama_test.images import fingerprint

    known: dict[str, list[int]] = (
        json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    )
    prints: dict[Path, int] = {}
    for path in paths:
        stat = path.stat()
        key = path.relative_to(data).as_posix()
        size, modified, value = known.get(key, (-1, -1, 0))
        if (size, modified) != (stat.st_size, stat.st_mtime_ns):
            value = fingerprint(load_image(path))
            known[key] = [stat.st_size, stat.st_mtime_ns, value]
        prints[path] = value
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(known), encoding="utf-8")
    return prints


def _shared_pictures(
    layout: DataLayout,
    ozon: OzonLayout,
    products: Sequence[OzonProduct],
    cards: Sequence[Card],
) -> SharedPictures:
    """Return which seller pictures the Ozon and Wildberries listings share."""
    from asdama_test.training_set import shared_pictures

    galleries: dict[tuple[str, int], list[Path]] = {
        ("ozon", product.sku): ozon.product_photos(product) for product in products
    }
    galleries |= {
        ("wildberries", card.nm_id): layout.card_photos(card) for card in cards
    }
    paths = sorted({path for pictures in galleries.values() for path in pictures})
    prints = _fingerprints(layout.root, paths, layout.cache / "fingerprints.json")
    return shared_pictures(galleries, prints)


def _photo_boxes(
    settings: Settings, data: Path, paths: Sequence[Path], cache: Path
) -> dict[Path, list[Box]]:
    """Return the toys found in the photos, detected once and then cached.

    The detector leaves the GPU before training starts, which needs all of it.
    """
    from asdama_test.finetune import detect_boxes
    from asdama_test.vision import detector_from_settings

    known: dict[str, list[list[int]]] = (
        json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    )
    missing = [path for path in paths if path.relative_to(data).as_posix() not in known]
    detector = detector_from_settings(settings.model) if missing else None
    if detector is not None:
        found = detect_boxes(missing, detector)
        known |= {
            path.relative_to(data).as_posix(): [list(box) for box in boxes]
            for path, boxes in found.items()
        }
        del detector
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(known), encoding="utf-8")
    return {
        path: [_box(box) for box in known.get(path.relative_to(data).as_posix(), [])]
        for path in paths
    }


def _box(values: Sequence[int]) -> Box:
    left, top, right, bottom = values
    return (left, top, right, bottom)


@app.command()
def split(
    base_size: Annotated[int, typer.Option(help="Cards in the test base.")] = 150,
    seed: Annotated[int, typer.Option(help="Seed of the random sample.")] = 0,
    into_base: Annotated[
        list[int] | None,
        typer.Option(help="A card to put into the base beside its variants."),
    ] = None,
) -> None:
    """Sample the test base and label the query photos."""
    settings = configure()
    layout = DataLayout(settings.data.dir)
    cards = read_jsonl(layout.cards, Card)
    reviews = read_jsonl(layout.reviews, Review)
    sampled = make_split(cards, reviews, layout, base_size=base_size, seed=seed)
    if into_base:
        sampled = with_in_base(sampled, cards, into_base)
    sampled.save(layout.split)

    base = [card for card in cards if card.nm_id in set(sampled.base)]
    console.print(
        f"База: {len(base)} карточек из {len(cards)}, "
        f"{len({card.imt_id for card in base})} товарных групп из "
        f"{len({card.imt_id for card in cards})}"
    )
    console.print(dict(Counter(card.subject for card in base).most_common()))
    table = Table("Часть", "Фото: в базе", "Фото: не в базе", "из них соседи по группе")
    for part in ("calibration", "test"):
        queries = sampled.part(part)
        table.add_row(
            part,
            str(sum(q.in_base for q in queries)),
            str(sum(not q.in_base for q in queries)),
            str(sum(q.sibling_in_base for q in queries)),
        )
    console.print(table)


@app.command("training-set")
def training_set(
    holdout: Annotated[
        float, typer.Option(min=0.05, max=0.5, help="Share of toys to validate on.")
    ] = 0.15,
    seed: Annotated[int, typer.Option(help="Seed of the choice.")] = 0,
) -> None:
    """Choose the photos that train and validate, apart from all the evaluation uses.

    Ozon toys and the Wildberries toys the evaluation never touches, each wholly in
    training or in validation; saved to data/splits/training.json.
    """
    from asdama_test.images import fingerprint
    from asdama_test.training_set import (
        evaluated_toys,
        make_training_set,
        ozon_toy_groups,
        toy_groups,
        training_products,
        twin_toys,
        wildberries_photos,
    )

    settings = configure()
    layout = DataLayout(settings.data.dir)
    ozon = OzonLayout(settings.data.dir)
    cards = read_jsonl(layout.cards, Card) + read_jsonl(layout.unlisted_cards, Card)
    reviews = read_jsonl(layout.reviews, Review)
    evaluation = Split.load(layout.split)
    labels = read_labels(layout.labels)
    photos = {
        review.review_id: [
            path.relative_to(layout.root).as_posix()
            for path in layout.review_photos(review)
        ]
        for review in reviews
    }
    # Only photos that could train, and those they must not repeat, are compared.
    named = {*labels, *(q.photo for q in evaluation.queries), *evaluation.reference}
    prints = {photo: fingerprint(load_image(layout.root / photo)) for photo in named}
    wildberries, excluded = wildberries_photos(
        cards, reviews, photos, labels, evaluation, prints, seed=seed
    )
    ozon_products = read_jsonl(ozon.products, OzonProduct)
    toys = training_products(ozon, ozon_products, read_labels(ozon.labels))
    for path in (path for toy in toys for path in toy.buyer):
        prints[path.relative_to(layout.root).as_posix()] = fingerprint(load_image(path))
    ozon_toy = ozon_toy_groups(ozon_products)
    shared = _shared_pictures(layout, ozon, ozon_products, cards)
    twins = twin_toys(shared.links, toy_groups(cards), ozon_toy)
    chosen = make_training_set(
        toys,
        ozon_toy,
        layout.root,
        wildberries,
        excluded,
        sorted(evaluated_toys(cards, evaluation)),
        prints,
        holdout=holdout,
        seed=seed,
        twins=twins,
    )
    out = layout.splits / "training.json"
    chosen.save(out)
    table = Table("Источник", "Часть", "Игрушки", "Товары", "Фото")
    for source in ("ozon", "wildberries"):
        for part in ("train", "val"):
            rows = [p for p in chosen.photos if p.source == source and p.part == part]
            table.add_row(
                source,
                part,
                str(len({p.toy for p in rows})),
                str(len({p.product for p in rows})),
                str(len(rows)),
            )
    console.print(table)
    console.print(f"Исключены из обучения: {chosen.excluded.model_dump()}")
    console.print(
        f"Игрушки проверки, недоступные обучению: {len(chosen.evaluated_toys)}"
    )
    console.print(
        f"Игрушки Wildberries, которые продаются и на Ozon: {len(chosen.twins)}"
    )
    console.print(f"Сохранено: {out}")


@app.command("build-index")
def build_index() -> None:
    """Embed every gallery photo of the test base."""
    settings = configure()
    layout = DataLayout(settings.data.dir)
    sampled = Split.load(layout.split)
    cards = [
        card for card in read_jsonl(layout.cards, Card) if card.nm_id in sampled.base
    ]
    photos = list(sampled.reference)
    chosen_path = layout.splits / "training.json"
    if chosen_path.exists():
        from asdama_test.training_set import TrainingSet, untrained_reference

        catalog = read_jsonl(layout.cards, Card) + read_jsonl(
            layout.unlisted_cards, Card
        )
        reviews = read_jsonl(layout.reviews, Review)
        chosen = TrainingSet.load(chosen_path)
        photos = untrained_reference(photos, reviews, catalog, chosen)
    reference = [layout.root / photo for photo in photos]
    index = build_catalog_index(cards, layout, _encoder(settings), reference)
    index.save(layout.index_dir)
    console.print(
        f"Индекс: {len(index.nm_ids)} карточек, {len(index.vectors)} векторов"
    )


@app.command()
def search(
    photos: Annotated[
        list[Path],
        typer.Argument(exists=True, dir_okay=False, help="Toy photos."),
    ],
    show: Annotated[
        bool, typer.Option(help="Open each photo next to its matches.")
    ] = False,
) -> None:
    """Find the toy in each photo among the test base cards.

    Several photos in one call share the loaded models, which take most of the time.
    """
    settings = configure()
    layout = DataLayout(settings.data.dir)
    searcher = _searcher(settings)
    thresholds = _thresholds(settings)
    cards = {card.nm_id: card for card in read_jsonl(layout.cards, Card)}
    for photo in photos:
        result = searcher.search(load_image(photo), thresholds)
        shown = _print_answer(photo, result, cards, layout)
        shown += tuple(c for toy in result.others for c in toy.decision.candidates)
        if show:
            previews = [
                (layout.card_photos(cards[c.nm_id])[0], f"{c.nm_id}  {c.score:.2f}")
                for c in shown
            ]
            name = f"{photo.parent.name}_{photo.stem}.jpg"
            typer.launch(str(side_by_side(photo, previews, Path("outputs") / name)))


def _print_answer(
    photo: Path, result: SearchResult, cards: Mapping[int, Card], layout: DataLayout
) -> tuple[Candidate, ...]:
    """Print the verdict on each toy and the cards behind it.

    Returns the cards of the main toy: the answer, or the nearest card if none is.
    """
    console.rule(escape(photo.as_posix()))
    console.print(_VERDICTS[result.verdict])
    shown = result.main.decision.candidates
    if not shown and result.verdict is PhotoVerdict.NOT_FOUND:
        console.print("[dim]Ближайшая карточка, ниже порога:[/]")
        shown = result.main.ranking[:1]
    _print_cards(shown, cards, layout)
    for toy in result.others:
        console.print(_OTHER_TOY[toy.decision.verdict])
        _print_cards(toy.decision.candidates, cards, layout)
    if result.unmatched:
        console.print(
            f"[dim]Ещё игрушек на фото, не похожих ни на одну карточку базы: "
            f"{len(result.unmatched)}[/]"
        )
    return shown


def _print_cards(
    shown: Sequence[Candidate], cards: Mapping[int, Card], layout: DataLayout
) -> None:
    for rank, candidate in enumerate(shown, 1):
        card = cards[candidate.nm_id]
        # soft_wrap leaves long links and paths whole, so they stay clickable.
        console.print(f"{rank}. [bold]{escape(card.brand)} / {escape(card.title)}[/]")
        console.print(f"   Артикул: {card.nm_id}   Оценка: {candidate.score:.3f}")
        console.print(f"   Ссылка:  {card.url}", soft_wrap=True)
        console.print(
            f"   Фото:    {layout.card_photos(card)[0].as_posix()}", soft_wrap=True
        )


@app.command()
def serve(
    host: Annotated[str, typer.Option(help="Interface to bind.")] = "127.0.0.1",
    port: Annotated[int, typer.Option(help="Port to bind.")] = 8000,
    reload: Annotated[
        bool, typer.Option(help="Restart on source changes, for development.")
    ] = False,
) -> None:
    """Serve the API of the web demo; the models load before it answers."""
    # Fails fast on bad settings, before uvicorn starts, and sets up logging for the
    # reload supervisor, which never serves itself.
    configure()
    uvicorn.run(
        # A factory by import string, which reload requires: the child imports it.
        "asdama_test.app:create_serving_app",
        factory=True,
        host=host,
        port=port,
        reload=reload,
        # The package only: the default, the working directory, would poll .venv too.
        reload_dirs=[str(Path(__file__).parent)] if reload else None,
        # Keeps uvicorn from replacing the handler setup_logging installed, so its
        # access and error logs come out in the application's format.
        log_config=None,
    )


@app.command()
def openapi(
    output: Annotated[
        Path | None,
        typer.Option(dir_okay=False, help="Write to this file instead of stdout."),
    ] = None,
) -> None:
    """Print the OpenAPI schema, the contract the web app's client is generated from."""
    schema = json.dumps(create_app().openapi(), indent=2, ensure_ascii=False) + "\n"
    if output is None:
        typer.echo(schema, nl=False)
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        # LF on every platform, where a redirected stdout would get CRLF on Windows: a
        # committed schema must not change with the OS that generated it.
        output.write_text(schema, encoding="utf-8", newline="\n")


@app.command()
def evaluate() -> None:
    """Calibrate the thresholds on calibration photos and report on test photos."""
    settings = configure()
    layout = DataLayout(settings.data.dir)
    sampled = Split.load(layout.split).merged(read_same_products(layout.same_products))
    labels = read_labels(layout.labels)
    searcher = _searcher(settings, remember=True)
    evaluation = evaluate_split(searcher, sampled, layout.root, labels)
    tuned = evaluation.thresholds
    reports = {
        "calibration (tuned)": report(evaluation.calibration, tuned),
        "test (tuned)": report(evaluation.test, tuned),
        "test (settings)": report(evaluation.test, _thresholds(settings)),
    }
    if evaluation.searched is not None:
        search_only = Thresholds(tuned.accept, tuned.margin)
        reports[_SEARCH_ONLY] = report(evaluation.searched, search_only)
    console.print(_report_table(reports))
    edges = evaluation.edges()
    if labels:
        console.print(_edge_table(edges))
    console.print(
        f"Подобранные пороги: ASDAMA_TEST_MATCH__ACCEPT={tuned.accept} "
        f"ASDAMA_TEST_MATCH__MARGIN={tuned.margin}"
    )
    for name, count in evaluation.checks.items():
        if count.unchecked:
            console.print(
                f"[yellow]Gemini не ответил на {count.unchecked} фото из "
                f"{count.checked + count.unchecked} ({name}): их нашёл поиск сам[/]"
            )
    if tuned.checked is not None:
        console.print(
            f"Пороги проверки Gemini: ASDAMA_TEST_CHECK__ACCEPT={tuned.checked.accept} "
            f"ASDAMA_TEST_CHECK__MARGIN={tuned.checked.margin}"
        )
    summary: dict[str, object] = {name: _report_json(r) for name, r in reports.items()}
    summary["checker"] = searcher.checker.fingerprint if searcher.checker else None
    summary["labelled"] = bool(labels)
    # Photos whose check failed were answered by the search alone.
    summary["checks"] = {name: asdict(n) for name, n in evaluation.checks.items()}
    summary["edge cases (tuned)"] = asdict(edges)
    layout.results.mkdir(parents=True, exist_ok=True)
    (layout.results / "evaluation.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    answers = [*evaluation.test, *evaluation.no_toy]
    _write_answers(layout.results / "evaluation.csv", answers, tuned)


@app.command("cross-validate")
def cross_validate(
    seeds: Annotated[
        int, typer.Option(min=2, help="How many random splits to evaluate.")
    ] = 5,
    base_size: Annotated[int, typer.Option(help="Cards in each test base.")] = 150,
) -> None:
    """Repeat the evaluation over random splits to see how much the score varies.

    Every split gets its own base, index and thresholds; the saved split and index
    are left alone. A photo shared by several splits is embedded once. The toys of
    the training set are left out, so no split tests on photos the model trained on.
    """
    from asdama_test.training_set import TrainingSet, without_training_toys

    settings = configure()
    layout = DataLayout(settings.data.dir)
    cards = read_jsonl(layout.cards, Card)
    reviews = read_jsonl(layout.reviews, Review)
    listed = len(cards)
    chosen_path = layout.splits / "training.json"
    if chosen_path.exists():
        catalog = cards + read_jsonl(layout.unlisted_cards, Card)
        chosen = TrainingSet.load(chosen_path)
        cards, reviews = without_training_toys(cards, reviews, catalog, chosen)
        console.print(
            f"Без игрушек обучающей выборки: {len(cards)} из {listed} карточек"
        )
    encoder = _encoder(settings)
    runs = cross_validate_splits(
        cards,
        reviews,
        layout,
        encoder,
        range(seeds),
        base_size=base_size,
        labels=read_labels(layout.labels),
        same=read_same_products(layout.same_products),
    )
    console.print(_runs_table(runs))
    tests = [_metrics(run.test) for run in runs]
    summary = {
        "embedder": encoder.embedder.model_name,
        "base_size": base_size,
        "cards": len(cards),
        "test_mean": {k: statistics.mean(m[k] for m in tests) for k in tests[0]},
        "test_std": {k: statistics.stdev(m[k] for m in tests) for k in tests[0]},
        "splits": [
            {
                "seed": run.seed,
                "calibration": _report_json(run.calibration),
                "test": _report_json(run.test),
            }
            for run in runs
        ],
    }
    name = encoder.embedder.model_name.replace("/", "--")
    out = layout.results / "cross_validation" / f"{name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")


def _write_answers(
    path: Path, ranked: list[RankedQuery], thresholds: Thresholds
) -> None:
    """Write every test photo with the answer it got, to check answers one by one."""
    with path.open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(
            [
                "photo",
                "nm_id",
                "in_base",
                "sibling_in_base",
                "verdict",
                "shown",
                "outcome",
                "toys",
            ]
        )
        for r in ranked:
            result = r.answer(thresholds)
            shown = [c for toy in result.answers for c in toy.decision.candidates]
            writer.writerow(
                [
                    r.query.photo,
                    r.query.nm_id,
                    r.query.in_base,
                    r.query.sibling_in_base,
                    result.verdict.value,
                    " ".join(str(c.nm_id) for c in shown),
                    judge_result(r.query, result).value,
                    len(result.boxes),
                ]
            )


def _thresholds(settings: Settings) -> Thresholds:
    checked = Thresholds(settings.check.accept, settings.check.margin)
    return Thresholds(settings.match.accept, settings.match.margin, checked)


def _encoder(settings: Settings) -> PhotoEncoder:
    """Load the vision models; torch is imported here so other commands start fast."""
    from asdama_test.vision import encoder_from_settings

    return encoder_from_settings(settings.model)


def _searcher(settings: Settings, *, remember: bool = False) -> Searcher:
    """Load the models, the index, the probe and the checker the settings name.

    Args:
        settings: What to load.
        remember: Keep the checker's answers in `data/cache/gemini-checks.jsonl`, so
            a rerun of an evaluation asks Gemini nothing twice.
    """
    layout = DataLayout(settings.data.dir)
    base = Split.load(layout.split).base if layout.split.exists() else None
    try:
        index = CatalogIndex.load(layout.index_dir, base=base)
        encoder = _encoder(settings)
        probe = load_probe(settings.model.clarity, encoder.embedder.model_name)
        checker = _checker(settings, index, remember=remember)
        return Searcher(encoder, index, probe, checker)
    except ValueError as error:
        # A stale index or a model it was not built with: say what to rebuild.
        console.print(f"[red]{escape(str(error))}[/]")
        raise typer.Exit(1) from error


def _checker(
    settings: Settings, index: CatalogIndex, *, remember: bool
) -> CardChecker | None:
    """Build the Gemini checker for the index's cards; None when it is off."""
    from asdama_test.check import CachedChecker, checker_from_settings

    layout = DataLayout(settings.data.dir)
    base = set(index.nm_ids)
    cards = [card for card in read_jsonl(layout.cards, Card) if card.nm_id in base]
    # Answers kept for a rerun belong to an evaluation, which waits out rate limits.
    timeout = _PATIENT_CHECK if remember else None
    checker = checker_from_settings(settings.check, layout, cards, timeout=timeout)
    if checker is None or not remember:
        return checker
    return CachedChecker(checker, layout.cache / "gemini-checks.jsonl")


def _report_table(reports: Mapping[str, Report]) -> Table:
    table = Table("", *reports, title="Оценка на фото из отзывов")
    rows = {
        "фото в базе / не в базе": lambda r: f"{r.in_base} / {r.not_in_base}",
        "пороги accept / margin": lambda r: (
            f"{r.thresholds.accept} / {r.thresholds.margin}"
        ),
        "пороги Gemini accept / margin": lambda r: (
            f"{r.thresholds.checked.accept} / {r.thresholds.checked.margin}"
            if r.thresholds.checked
            else "—"
        ),
        "top-1 поиска": lambda r: f"{r.top1:.0%}",
        "top-3 поиска": lambda r: f"{r.top3:.0%}",
        "в базе: найден точно": lambda r: f"{r.rate(Outcome.EXACT):.0%}",
        "в базе: среди вариантов": lambda r: f"{r.rate(Outcome.AMBIGUOUS_HIT):.0%}",
        "в базе: ошибка": lambda r: f"{r.rate(Outcome.WRONG):.0%}",
        "в базе: не найден": lambda r: f"{r.rate(Outcome.MISSED):.0%}",
        "не в базе: отклонён": lambda r: f"{r.rate(Outcome.REJECTED):.0%}",
        "не в базе: ложное совпадение": lambda r: f"{r.rate(Outcome.FALSE_MATCH):.0%}",
        "сбалансированная оценка": lambda r: f"{r.score:.3f}",
    }
    for name, cell in rows.items():
        table.add_row(name, *(cell(r) for r in reports.values()))
    return table


_SPLIT_ROWS: dict[str, tuple[Callable[[SplitRun], float], str]] = {
    "top-1 поиска": (lambda run: run.test.top1, ".0%"),
    "top-3 поиска": (lambda run: run.test.top3, ".0%"),
    "в базе: найден точно": (lambda run: run.test.rate(Outcome.EXACT), ".0%"),
    "в базе: не найден": (lambda run: run.test.rate(Outcome.MISSED), ".0%"),
    "не в базе: отклонён": (lambda run: run.test.rate(Outcome.REJECTED), ".0%"),
    "не в базе: ложное совпадение": (
        lambda run: run.test.rate(Outcome.FALSE_MATCH),
        ".0%",
    ),
    "оценка: калибровка": (lambda run: run.calibration.score, ".3f"),
    "оценка: тест": (lambda run: run.test.score, ".3f"),
}


def _runs_table(runs: Sequence[SplitRun]) -> Table:
    """Tabulate each split's results, a column per seed, then their mean and spread.

    Splits run as columns, as in `evaluate`, so the table fits a narrow terminal.
    """
    table = Table(
        "",
        *(f"seed {run.seed}" for run in runs),
        "среднее ± разброс",
        title="Тестовые части случайных разбиений",
    )
    table.add_row("порог accept", *(str(r.test.thresholds.accept) for r in runs), "")
    table.add_row("порог margin", *(str(r.test.thresholds.margin) for r in runs), "")
    for name, (value, spec) in _SPLIT_ROWS.items():
        values = [value(run) for run in runs]
        mean, spread = statistics.mean(values), statistics.stdev(values)
        table.add_row(
            name,
            *(f"{v:{spec}}" for v in values),
            f"{mean:{spec}} ± {spread:{spec}}",
        )
    return table


def _metrics(r: Report) -> dict[str, float]:
    """Return the report's numbers that average across splits."""
    rates = {outcome.value: r.rate(outcome) for outcome in Outcome}
    return {"score": r.score, "top1": r.top1, "top3": r.top3, **rates}


def _edge_table(edges: EdgeReport) -> Table:
    table = Table("", "фото", "доля", title="Несколько игрушек на фото и ни одной")
    table.add_row(
        "одна игрушка: добавлена лишняя", str(edges.single), f"{edges.extra_items:.0%}"
    )
    table.add_row(
        "несколько игрушек: купленная среди ответов",
        str(edges.multi),
        f"{edges.multi_found:.0%}",
    )
    table.add_row("несколько игрушек: игрушек в ответе", "", f"{edges.multi_items:.1f}")
    table.add_row(
        "нет игрушки: ни одной чужой карточки",
        str(edges.no_toy),
        f"{edges.no_toy_quiet:.0%}",
    )
    table.add_row("нет игрушки: так и сказано", "", f"{edges.no_toy_flagged:.0%}")
    table.add_row(
        "нет игрушки: сказано «не рассмотреть»", "", f"{edges.no_toy_unclear:.0%}"
    )
    table.add_row(
        "есть игрушка: сказано, что нет",
        str(edges.single + edges.multi),
        f"{edges.toy_flagged:.0%}",
    )
    table.add_row(
        "есть игрушка: сказано «не рассмотреть»", "", f"{edges.toy_unclear:.0%}"
    )
    return table


def _report_json(r: Report) -> dict[str, object]:
    return {
        "thresholds": asdict(r.thresholds),
        "in_base": r.in_base,
        "not_in_base": r.not_in_base,
        "top1": r.top1,
        "top3": r.top3,
        "outcomes": {outcome.value: r.outcomes[outcome] for outcome in Outcome},
        "score": r.score,
    }
