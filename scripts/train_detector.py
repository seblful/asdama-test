"""Fine-tune YOLOE-26 small to find toys, by linear probing on checked Ozon boxes.

Run it on a GPU machine from the repository root; Ultralytics is needed only here:

    YOLO_AUTOINSTALL=false uv run --no-sync --with ultralytics==8.4.246 \\
        --with torch==2.15.0 --with git+https://github.com/ultralytics/CLIP.git \\
        python scripts/train_detector.py

It reads the checked toy boxes, data/ozon/boxes.jsonl and data/wildberries/boxes.jsonl,
and the crowd photos where only some toys have a checked box (partial_boxes.jsonl
beside them), with the other candidates painted grey,
holds out the toys data/splits/training.json holds out, writes a YOLO dataset under
data/cache/, and exports the trained detector to data/models/yoloe-26s-toy.torchscript,
which the search loads with plain PyTorch. Only Wildberries photos of the training set
may train it, so the evaluation's photos never do.
"""

import argparse
import json
import os
import shutil
from pathlib import Path

from PIL import Image, ImageDraw
from ultralytics import YOLOE  # ty: ignore[import-not-found]
from ultralytics.models.yolo.yoloe import (  # ty: ignore[import-not-found]
    YOLOEPETrainer,
)

from asdama_test.training_set import boxed_rows, detector_parts

# The detection head is built from its config and takes the released weights, which
# exist only with the segmentation head.
CONFIG = "yoloe-26s.yaml"
WEIGHTS = "yoloe-26s-seg.pt"


def build_dataset(data: Path, out: Path) -> Path:
    """Write the YOLO dataset of the checked boxes and return its YAML file.

    Args:
        data: The data folder, holding the boxes, the photos and the training set.
        out: Where the dataset goes; rebuilt from scratch.
    """
    shutil.rmtree(out, ignore_errors=True)
    sides = detector_parts(data)
    for row in boxed_rows(data):
        split = sides.get(row.photo)
        if split is None:
            continue
        source = data / row.photo
        name = row.photo.replace("/", "_")
        image = out / "images" / split / name
        image.parent.mkdir(parents=True, exist_ok=True)
        hidden = row.ignored()
        if hidden:
            # The letterbox grey: to the detector an area of it is nothing at all.
            with Image.open(source) as opened:
                painted = opened.convert("RGB")
            draw = ImageDraw.Draw(painted)
            for box in hidden:
                draw.rectangle(box, fill=(114, 114, 114))
            painted.save(image, format="WEBP", quality=95)
        else:
            os.link(source, image)
        width, height = row.size
        lines = [
            f"0 {(x0 + x1) / 2 / width:.6f} {(y0 + y1) / 2 / height:.6f} "
            f"{(x1 - x0) / width:.6f} {(y1 - y0) / height:.6f}"
            for x0, y0, x1, y1 in row.boxes
        ]
        label = (out / "labels" / split / name).with_suffix(".txt")
        label.parent.mkdir(parents=True, exist_ok=True)
        label.write_text("\n".join(lines), encoding="utf-8")
    yaml = out / "data.yaml"
    yaml.write_text(
        f"path: {out.resolve()}\ntrain: images/train\nval: images/val\n"
        "names:\n  0: toy\n",
        encoding="utf-8",
    )
    return yaml


def frozen_layers(model: YOLOE) -> list[str]:
    """Return every layer to freeze: all but the last class convolution per scale.

    That convolution meets the fused text embedding of "toy"; training it alone is
    linear probing, which a few hundred photos can teach without forgetting.
    """
    head = len(model.model.model) - 1
    frozen = [str(i) for i in range(head)]
    for name, _ in model.model.model[-1].named_children():
        if name in ("cv3", "one2one_cv3"):
            frozen += [f"{head}.{name}.{i}.{j}" for i in range(3) for j in (0, 1)]
        else:
            frozen.append(f"{head}.{name}")
    return frozen


def main() -> None:
    """Train on the training toys, keep the epoch best on held-out toys, and export."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--batch", type=int, default=16)
    args = parser.parse_args()
    dataset = args.data / "cache" / "detector-dataset"
    yaml = build_dataset(args.data, dataset)
    runs = (dataset / "runs").resolve()

    model = YOLOE(CONFIG).load(WEIGHTS)
    model.train(
        data=str(yaml),
        task="detect",
        trainer=YOLOEPETrainer,
        freeze=frozen_layers(model),
        epochs=args.epochs,
        imgsz=640,
        batch=args.batch,
        optimizer="AdamW",
        lr0=1e-3,
        warmup_bias_lr=0.0,
        weight_decay=0.025,
        momentum=0.9,
        close_mosaic=10,
        seed=0,
        project=str(runs),
        name="yoloe-26s-toy",
        exist_ok=True,
        plots=False,
    )
    best = runs / "yoloe-26s-toy" / "weights" / "best.pt"
    trained = YOLOE(str(best))
    held_out = trained.val(data=str(yaml), imgsz=640, batch=args.batch, plots=False)
    # nms=False keeps YOLOE-26's NMS-free head: rows of x0, y0, x1, y1, score, class.
    exported = Path(trained.export(format="torchscript", imgsz=640, nms=False))
    target = args.data / "models" / "yoloe-26s-toy.torchscript"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(exported, target)
    summary = {
        "weights": WEIGHTS,
        "imgsz": 640,
        "epochs": args.epochs,
        "val_map50": held_out.box.map50,
        "val_map50_95": held_out.box.map,
    }
    target.with_suffix(".json").write_text(json.dumps(summary, indent=2), "utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
