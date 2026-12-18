"""Move data/ to one folder per marketplace, with splits and caches apart.

    uv run python scripts/migrate_data.py [--data data] [--dry-run]

It moves the files of the old layout and rewrites the photo paths stored in labels,
the split, box labels, caches and evaluation results; every stored path stays
relative to the data folder. Running it twice is safe: what has moved is skipped.
Nothing is deleted: what the project no longer uses goes to data/unused/.
"""

import argparse
import json
import shutil
from pathlib import Path

# Old path -> new path, both relative to the data folder, applied in this order.
MOVES = [
    ("raw/listing.json", "wildberries/export.json"),
    ("raw/cards.jsonl", "wildberries/cards.jsonl"),
    ("raw/unlisted_cards.jsonl", "wildberries/unlisted_cards.jsonl"),
    ("raw/reviews.jsonl", "wildberries/reviews.jsonl"),
    ("raw/media/cards", "wildberries/photos/cards"),
    ("raw/media/review_photos", "wildberries/photos/reviews"),
    ("raw/media/reviews", "wildberries/downloads/reviews"),
    ("labels/wildberries.jsonl", "wildberries/labels.jsonl"),
    ("split.json", "splits/evaluation.json"),
    ("ozon/media/products", "ozon/photos/products"),
    ("ozon/media/review_photos", "ozon/photos/reviews"),
    ("ozon/sheets", "cache/label-sheets"),
    ("results/checks.jsonl", "cache/gemini-checks.jsonl"),
    ("models/ozon-boxes.json", "cache/ozon-boxes-grounding-dino-tiny.json"),
    ("detector", "cache/detector-dataset"),
    ("index-3crops", "unused/index-3crops"),
    ("index-gdino-base", "unused/index-gdino-base"),
    ("index-tiny", "unused/index-tiny"),
    ("labels/wildberries.before-audit.jsonl", "unused/wildberries.before-audit.jsonl"),
    (
        "results/cross_validation/so400m-old-protocol.json",
        "unused/so400m-old-protocol.json",
    ),
]

# Old path prefix -> new one, inside the files that name photos.
WILDBERRIES_PATHS = [
    ("raw/media/review_photos/", "wildberries/photos/reviews/"),
    ("raw/media/cards/", "wildberries/photos/cards/"),
]
OZON_PATHS = [
    ("media/review_photos/", "ozon/photos/reviews/"),
    ("media/products/", "ozon/photos/products/"),
]


def move(data: Path, old: str, new: str, *, dry_run: bool) -> None:
    """Move one file or folder unless it has moved already."""
    source, target = data / old, data / new
    if not source.exists():
        return
    if target.exists():
        raise SystemExit(f"both {source} and {target} exist: merge them by hand")
    print(f"move {old} -> {new}")
    if not dry_run:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(source, target)


def move_card_json(data: Path, *, dry_run: bool) -> None:
    """Take each card.json out of the photo folders, into the downloads."""
    cards = data / "wildberries" / "photos" / "cards"
    found = sorted(cards.glob("*/card.json")) if cards.exists() else []
    if found:
        print(f"move {len(found)} card.json files -> wildberries/downloads/cards/")
    for path in [] if dry_run else found:
        target = (
            data / "wildberries" / "downloads" / "cards" / f"{path.parent.name}.json"
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(path, target)


def rewrite(path: Path, prefixes: list[tuple[str, str]], *, dry_run: bool) -> None:
    """Replace old photo path prefixes in one text file."""
    if not path.exists():
        return
    text = path.read_text(encoding="utf-8")
    new = text
    for old, replacement in prefixes:
        new = new.replace(old, replacement)
    if new != text:
        print(f"rewrite photo paths in {path}")
        if not dry_run:
            path.write_text(new, encoding="utf-8", newline="")


def remove_empty(data: Path, *, dry_run: bool) -> None:
    """Remove the folders of the old layout that the moves left empty."""
    for folder in ("raw/media/cards", "raw/media", "raw", "labels", "ozon/media"):
        path = data / folder
        if path.is_dir() and not any(path.iterdir()):
            print(f"remove empty {folder}")
            if not dry_run:
                path.rmdir()


def main() -> None:
    """Migrate, then check that every labelled photo is where its path says."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    data, dry_run = args.data, args.dry_run
    for old, new in MOVES:
        move(data, old, new, dry_run=dry_run)
    move_card_json(data, dry_run=dry_run)
    for path in sorted((data / "models").glob("ozon-boxes-*.json")):
        move(data, f"models/{path.name}", f"cache/{path.name}", dry_run=dry_run)
    results = data / "results"
    for name in ("evaluation-", "evaluation_"):
        for path in sorted(results.glob(f"{name}*")):
            move(
                data,
                f"results/{path.name}",
                f"results/experiments/{path.name}",
                dry_run=dry_run,
            )
    wildberries = [
        data / "wildberries" / "labels.jsonl",
        data / "splits" / "evaluation.json",
        *sorted(results.rglob("*.json")),
        *sorted(results.rglob("*.csv")),
        data / "unused" / "wildberries.before-audit.jsonl",
    ]
    ozon = [
        data / "ozon" / "labels.jsonl",
        data / "ozon" / "boxes.jsonl",
        *sorted((data / "cache").glob("ozon-boxes-*.json")),
        data / "cache" / "label-sheets" / "tiles.jsonl",
    ]
    for path in wildberries:
        rewrite(path, WILDBERRIES_PATHS, dry_run=dry_run)
    for path in ozon:
        rewrite(path, OZON_PATHS, dry_run=dry_run)
    remove_empty(data, dry_run=dry_run)
    if not dry_run:
        check(data)


def check(data: Path) -> None:
    """Fail when a photo named by the labels, the split or the boxes is missing."""
    named: list[Path] = []
    for name in ("wildberries/labels.jsonl", "ozon/labels.jsonl", "ozon/boxes.jsonl"):
        path = data / name
        if path.exists():
            rows = path.read_text(encoding="utf-8").splitlines()
            named += [data / json.loads(row)["photo"] for row in rows if row]
    split = data / "splits" / "evaluation.json"
    if split.exists():
        saved = json.loads(split.read_text(encoding="utf-8"))
        photos = [query["photo"] for query in saved["queries"]] + saved["reference"]
        named += [data / photo for photo in photos]
    missing = [path for path in named if not path.exists()]
    if missing:
        raise SystemExit(f"{len(missing)} photos missing, e.g. {missing[0]}")
    print(f"all {len(named)} labelled photos are in place")


if __name__ == "__main__":
    main()
