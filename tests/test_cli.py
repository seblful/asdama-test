"""End-to-end tests for the CLI."""

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
import uvicorn
from PIL import Image
from typer.testing import CliRunner

import asdama_test
from asdama_test import __version__, cli
from asdama_test.clarity import ClarityProbe
from asdama_test.cli import app
from asdama_test.dataset import DataLayout, write_jsonl
from asdama_test.split import Split
from asdama_test.training_set import TrainingSet
from asdama_test.vision import PhotoEncoder
from tests.fakes import (
    ChoosyChecker,
    ColorEmbedder,
    FirstCardChecker,
    make_card,
    make_review,
    palette,
    save_photo,
    write_dataset,
    write_ozon,
)

runner = CliRunner()


@pytest.fixture
def layout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> DataLayout:
    """Write a tiny dataset, point the CLI at it and swap in a fake encoder."""
    cards = [make_card(nm, imt_id=nm % 3) for nm in range(1, 13)]
    reviews = [
        make_review(f"r{nm}-{i}", nm, nm % 3) for nm in range(1, 7) for i in range(2)
    ]
    layout = write_dataset(
        tmp_path / "data",
        cards,
        reviews,
        dict(zip(range(1, 13), palette(12), strict=True)),
    )
    monkeypatch.setenv("ASDAMA_TEST_DATA__DIR", str(layout.root))
    monkeypatch.setenv("ASDAMA_TEST_MODEL__CLARITY", "")
    monkeypatch.setattr(
        cli, "_encoder", lambda _settings: PhotoEncoder(ColorEmbedder(), None)
    )
    return layout


def test_settings_command_prints_the_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`settings` prints the defaults as JSON and leaves the working dir untouched."""
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["settings"])

    assert result.exit_code == 0, result.output
    printed = json.loads(result.stdout)
    assert printed.keys() == {"logging", "data", "model", "match", "check"}
    assert printed["logging"] == {"format": "text", "level": "INFO"}
    assert list(tmp_path.iterdir()) == []


def test_settings_command_hides_the_gemini_key_and_proxy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The key and the proxy, which can hold a password, are masked when printed."""
    monkeypatch.setenv("ASDAMA_TEST_CHECK__API_KEY", "key-that-must-not-show")
    monkeypatch.setenv("ASDAMA_TEST_CHECK__PROXY", "http://user:pw-hidden@host:1")

    result = runner.invoke(app, ["settings"])

    assert result.exit_code == 0, result.output
    assert "key-that-must-not-show" not in result.stdout
    assert "pw-hidden" not in result.stdout


def test_version_flag_works_without_a_subcommand() -> None:
    """`--version` does not trip over no_args_is_help or "Missing command"."""
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert __version__ in result.output


def test_bare_invocation_shows_help() -> None:
    """No arguments prints help rather than failing."""
    result = runner.invoke(app, [])

    assert "Usage:" in result.output


def test_module_is_executable(tmp_path: Path) -> None:
    """`python -m asdama_test` is a working entry point."""
    result = subprocess.run(
        [sys.executable, "-m", "asdama_test", "--version"],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert __version__ in result.stdout


def test_settings_command_reads_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`settings` prints what the environment selects and logs in that format."""
    monkeypatch.setenv("ASDAMA_TEST_LOGGING__FORMAT", "json")
    monkeypatch.setenv("ASDAMA_TEST_LOGGING__LEVEL", "DEBUG")

    result = runner.invoke(app, ["settings"])

    assert result.exit_code == 0, result.output
    assert json.loads(result.stderr)["event"] == "showing settings"
    assert json.loads(result.stdout)["logging"] == {"format": "json", "level": "DEBUG"}


@pytest.mark.parametrize("args", [["--version"], ["settings", "--help"]])
def test_version_and_help_do_not_load_settings(
    args: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Invalid configuration cannot break `--version` or a subcommand's `--help`."""
    monkeypatch.setenv("ASDAMA_TEST_LOGGING__FORMAT", "invalid")

    result = runner.invoke(app, args)

    assert result.exit_code == 0, result.output


def test_pipeline_runs_end_to_end(
    layout: DataLayout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """split, build-index, search and evaluate work together on a tiny dataset."""
    assert runner.invoke(app, ["split", "--base-size", "6"]).exit_code == 0
    assert runner.invoke(app, ["build-index"]).exit_code == 0
    queries = Split.load(layout.split).queries
    known = next(layout.root / q.photo for q in queries if q.in_base)
    known_card = next(q.nm_id for q in queries if q.in_base)
    other = next(layout.root / q.photo for q in queries if not q.in_base)
    answers = runner.invoke(app, ["search", str(known), str(other)])
    evaluated = runner.invoke(app, ["evaluate"])
    monkeypatch.setenv("ASDAMA_TEST_MATCH__ACCEPT", "4")
    rejected = runner.invoke(app, ["search", str(known)])

    assert answers.exit_code == 0, answers.output
    assert answers.stdout.count("Артикул:") >= 2  # one answer per photo
    assert "Товар найден" in answers.stdout
    assert f"Артикул: {known_card}" in answers.stdout
    assert (
        f"https://www.wildberries.ru/catalog/{known_card}/detail.aspx" in answers.stdout
    )
    assert "Товар не найден в тестовой базе" in rejected.stdout
    assert evaluated.exit_code == 0, evaluated.output
    assert json.loads((layout.results / "evaluation.json").read_text())["test (tuned)"]
    answers = (layout.results / "evaluation.csv").read_text("utf-8").splitlines()
    assert answers[0].startswith("photo,nm_id,in_base")
    assert len(answers) == 1 + len(Split.load(layout.split).part("test"))


def test_cross_validate_reports_every_split(layout: DataLayout) -> None:
    """cross-validate prints each split and saves them with their mean and spread."""
    result = runner.invoke(app, ["cross-validate", "--seeds", "2", "--base-size", "6"])

    assert result.exit_code == 0, result.output
    assert "Тестовые части случайных разбиений" in result.stdout
    path = layout.results / "cross_validation" / "fake--color.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert [s["seed"] for s in saved["splits"]] == [0, 1]
    assert saved["test_mean"]["top1"] == 1
    assert not layout.split.exists()  # the saved split is left alone


@pytest.fixture
def served(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """Record what `serve` passes to uvicorn, instead of starting a server."""
    calls: dict[str, object] = {}

    def fake_run(application: str, **kwargs: object) -> None:
        calls.update(kwargs, application=application)

    monkeypatch.setattr(uvicorn, "run", fake_run)
    return calls


def test_serve_runs_the_app_with_logging_left_to_the_application(
    served: dict[str, object],
) -> None:
    """`serve` hands uvicorn the factory, the address, and no logging config."""
    result = runner.invoke(app, ["serve", "--port", "9000"])

    assert result.exit_code == 0, result.output
    assert served["application"] == "asdama_test.app:create_serving_app"
    assert served["factory"] is True
    assert (served["host"], served["port"]) == ("127.0.0.1", 9000)
    assert served["reload"] is False
    assert served["log_config"] is None


def test_reload_watches_only_the_package(served: dict[str, object]) -> None:
    """`--reload` watches the package, not the working directory and its `.venv`."""
    result = runner.invoke(app, ["serve", "--reload"])

    assert result.exit_code == 0, result.output
    assert served["reload"] is True
    assert served["reload_dirs"] == [str(Path(asdama_test.__file__).parent)]


def test_serve_validates_settings_before_starting(
    monkeypatch: pytest.MonkeyPatch, served: dict[str, object]
) -> None:
    """Invalid settings fail in `serve` itself, and uvicorn never starts."""
    monkeypatch.setenv("ASDAMA_TEST_LOGGING__FORMAT", "invalid")

    result = runner.invoke(app, ["serve"])

    assert result.exit_code != 0
    assert served == {}


def test_openapi_writes_the_schema_with_lf_line_endings(tmp_path: Path) -> None:
    """`--output` creates its folder and writes LF line endings on every platform."""
    output = tmp_path / "missing" / "openapi.json"

    result = runner.invoke(app, ["openapi", "--output", str(output)])

    assert result.exit_code == 0, result.output
    content = output.read_bytes()
    assert b"\r\n" not in content
    assert "/api/search" in json.loads(content)["paths"]


def test_openapi_prints_the_schema() -> None:
    """`openapi` prints valid JSON that describes every route."""
    result = runner.invoke(app, ["openapi"])

    assert result.exit_code == 0, result.output
    assert "/api/cards" in json.loads(result.stdout)["paths"]


def test_train_clarity_learns_from_labelled_ozon_photos(
    layout: DataLayout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Grey parcels and colourful toys teach a probe, named after its embedder."""
    ozon = layout.ozon
    greys = [("unusable", (118 + i, 120 + i, 122 + i)) for i in range(10)]
    toys = [("same", color) for color in palette(20)]
    rows = []
    for i, (verdict, color) in enumerate([*greys, *toys]):
        photo = f"ozon/photos/reviews/u{i}/0.webp"
        save_photo(layout.root / photo, color)
        rows.append(
            {
                "photo": photo,
                "product": i,
                "verdict": verdict,
                "packaged": False,
                "other_toys": False,
                "agreed": True,
            }
        )
    (ozon / "labels.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )
    # The probe the settings use stays as it is: it belongs to other weights.
    in_use = layout.root / "models" / "clarity-in-use.json"
    in_use.parent.mkdir(parents=True, exist_ok=True)
    in_use.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("ASDAMA_TEST_MODEL__CLARITY", str(in_use))

    result = runner.invoke(app, ["train-clarity"])

    assert result.exit_code == 0, result.output
    assert in_use.read_text(encoding="utf-8") == "{}"
    out = layout.models / "clarity-color.json"
    assert f"ASDAMA_TEST_MODEL__CLARITY={out}" in result.output.replace("\n", "")
    probe = ClarityProbe.load(out)
    assert probe.embedder == "fake/color"
    grey, red = ColorEmbedder().embed(
        [Image.new("RGB", (4, 4), (120, 121, 122)), Image.new("RGB", (4, 4), "red")]
    )
    assert probe.unclear(np.stack([grey, red])).round().tolist() == [1, 0]


def test_evaluate_with_a_checker_reports_the_search_alone_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The checked answers are scored, and so is the search without the check."""
    cards = [make_card(nm, imt_id=nm % 3) for nm in range(1, 13)]
    reviews = [
        make_review(f"r{nm}x{i}", nm, nm % 3) for nm in range(1, 13) for i in range(2)
    ]
    layout = write_dataset(
        tmp_path / "data",
        cards,
        reviews,
        dict(zip(range(1, 13), palette(12), strict=True)),
    )
    monkeypatch.setenv("ASDAMA_TEST_DATA__DIR", str(layout.root))
    monkeypatch.setenv("ASDAMA_TEST_MODEL__CLARITY", "")
    monkeypatch.setattr(
        cli, "_encoder", lambda _settings: PhotoEncoder(ColorEmbedder(), None)
    )
    monkeypatch.setattr(cli, "_checker", lambda *_args, **_kw: FirstCardChecker())
    for args in (["split", "--base-size", "6"], ["build-index"], ["evaluate"]):
        result = runner.invoke(app, args)
        assert result.exit_code == 0, result.output

    summary = json.loads((layout.results / "evaluation.json").read_text("utf-8"))
    assert summary["checker"] == "fake/first"
    assert summary["test (tuned)"]["thresholds"]["checked"] is not None
    assert "test (search only)" in summary
    assert "ASDAMA_TEST_CHECK__ACCEPT=" in result.output
    assert summary["checks"]["test"]["unchecked"] == 0
    assert (
        summary["checks"]["test"]["checked"]
        == summary["test (tuned)"]["in_base"] + (summary["test (tuned)"]["not_in_base"])
    )


def test_evaluate_reports_even_when_every_check_fails(
    layout: DataLayout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A bad key or a dead proxy costs the check, never the evaluation's report."""
    down = ChoosyChecker({}, fails=True)
    monkeypatch.setattr(cli, "_checker", lambda *_args, **_kw: down)
    for args in (["split", "--base-size", "6"], ["build-index"], ["evaluate"]):
        result = runner.invoke(app, args)
        assert result.exit_code == 0, result.output

    summary = json.loads((layout.results / "evaluation.json").read_text("utf-8"))
    assert summary["test (tuned)"]["thresholds"]["checked"] is None
    assert summary["checks"]["test"]["checked"] == 0
    assert summary["checks"]["test"]["unchecked"] > 0
    assert "Gemini не ответил" in result.output


def test_evaluate_refuses_an_index_of_another_split(layout: DataLayout) -> None:
    """An index built for an older split's base is stale: rebuild it, says the CLI."""
    assert runner.invoke(app, ["split", "--base-size", "6"]).exit_code == 0
    assert runner.invoke(app, ["build-index"]).exit_code == 0
    sampled = Split.load(layout.split)
    sampled.model_copy(update={"base": sampled.base[1:]}).save(layout.split)

    result = runner.invoke(app, ["evaluate"])

    assert result.exit_code == 1
    assert "build-index" in result.output
    assert not (layout.results / "evaluation.json").exists()


@pytest.fixture
def training_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> DataLayout:
    """Write Ozon toys and a sampled Wildberries dataset with one toy to train on.

    Card 20, a variant gone from the listing, is the toy the evaluation never uses:
    it has a gallery photo and four labelled buyer photos.
    """
    cards = [make_card(nm, imt_id=nm % 3) for nm in range(1, 13)]
    unlisted = make_card(20, imt_id=7, title="Тумка")
    reviews = [make_review(f"r{nm}", nm, nm % 3) for nm in range(1, 13)]
    reviews.append(make_review("u20", 20, 7, photos=4))
    colors = dict(zip([*range(1, 13), 20], palette(13), strict=True))
    layout = write_dataset(tmp_path / "data", cards, reviews, colors)
    write_jsonl(layout.unlisted_cards, [unlisted])
    save_photo(layout.card_photo(20, 1), colors[20])
    # Textured photos, so no two share a fingerprint as flat colours would.
    for i in range(4):
        noise = np.random.default_rng(100 + i).integers(0, 255, (40, 60, 3), np.uint8)
        Image.fromarray(noise).save(layout.review_photo("u20", i), format="WEBP")
    rows = [
        {"photo": f"wildberries/photos/reviews/u20/{i}.webp", "product": 20}
        | {"verdict": "same", "packaged": False, "agreed": True}
        for i in range(4)
    ]
    layout.labels.write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")
    write_ozon(layout.root, toys=8)
    monkeypatch.setenv("ASDAMA_TEST_DATA__DIR", str(layout.root))
    assert runner.invoke(app, ["split", "--base-size", "6"]).exit_code == 0
    return layout


def test_training_set_keeps_the_evaluation_out(training_data: DataLayout) -> None:
    """Only toys and photos the evaluation never uses train; Ozon validates too."""
    result = runner.invoke(app, ["training-set"])

    assert result.exit_code == 0, result.output
    chosen = TrainingSet.load(training_data.splits / "training.json")
    wildberries = [p for p in chosen.photos if p.source == "wildberries"]
    reference = Split.load(training_data.split).reference
    # The evaluation keeps two photos of each unlisted variant for reference.
    assert [p.product for p in wildberries] == [20, 20]
    assert not {p.photo for p in wildberries} & set(reference)
    assert wildberries[0].toy not in chosen.evaluated_toys
    ozon = [p for p in chosen.photos if p.source == "ozon"]
    assert {p.part for p in ozon} == {"train", "val"}


def test_finetune_trains_on_the_training_set(
    training_data: DataLayout, tiny_model: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fine-tuning takes its products from the training set, Wildberries included."""
    monkeypatch.setenv("ASDAMA_TEST_MODEL__EMBEDDER", str(tiny_model))
    monkeypatch.setenv("ASDAMA_TEST_MODEL__DEVICE", "cpu")
    monkeypatch.setenv("ASDAMA_TEST_MODEL__DETECTOR", "")
    assert runner.invoke(app, ["training-set"]).exit_code == 0

    result = runner.invoke(app, ["finetune", "--epochs", "1", "--blocks", "1"])

    assert result.exit_code == 0, result.output
    # Each run gets its own name, so no probe or index of older weights fits it.
    (out,) = training_data.models.glob(f"{tiny_model.name}-ozon-wb-b1-*.safetensors")
    meta = json.loads(out.with_suffix(".json").read_text("utf-8"))
    chosen = TrainingSet.load(training_data.splits / "training.json")
    products = {(p.part, p.source, p.product) for p in chosen.photos}
    expected = Counter(f"{part}_{source}" for part, source, _ in products)
    assert meta["products"] == dict(expected) | {"negatives": 0, "crowded_boxed": 0}


def test_finetune_needs_the_training_set(training_data: DataLayout) -> None:
    """Without a training set there is nothing safe to train on, so it stops."""
    result = runner.invoke(app, ["finetune"])

    assert result.exit_code == 1
    assert "training-set" in result.output
