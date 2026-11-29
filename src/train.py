import argparse
from pathlib import Path
import shutil
import sys
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

from src.prepare_balanced_dataset import build_balanced_train_manifest


def _resolve_repo_path(raw_path: str) -> Path:
    p = Path(raw_path)
    if p.exists() or p.is_absolute():
        return p
    candidate = ROOT / p
    return candidate if candidate.exists() else p


def train_model(
    base_weights: str = "yolo26s.pt",
    data_yaml: str = "data/processed/data_balanced.yaml",
    epochs: int = 50,
    imgsz: int = 640,
    batch: int = 16,
    workers: int = 4,
    run_name: str = "yolo26s_waste_balanced",
    lr0: float = 0.01,
    optimizer: str = "auto",
    cls_gain: float = 1.2,
    close_mosaic: int = 10,
    patience: int = 15,
    export_onnx: bool = False,
):
    resolved_data = _resolve_repo_path(data_yaml)
    if data_yaml.endswith("data_balanced.yaml"):
        resolved_data = build_balanced_train_manifest(ROOT / "data" / "processed")

    resolved_weights = _resolve_repo_path(base_weights)
    model = YOLO(str(resolved_weights))
    results = model.train(
        data=str(resolved_data),
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        workers=workers,
        project=str(ROOT / "runs" / "wastesense"),
        name=run_name,
        exist_ok=True,
        optimizer=optimizer,
        lr0=lr0,
        cos_lr=True,
        cls=cls_gain,
        box=7.5,
        hsv_h=0.015,
        hsv_s=0.6,
        hsv_v=0.45,
        degrees=20.0,
        scale=0.5,
        fliplr=0.5,
        flipud=0.1,
        mosaic=1.0,
        mixup=0.10,
        copy_paste=0.15,
        erasing=0.2,
        close_mosaic=close_mosaic,
        patience=patience,
        save=True,
    )

    best_pt = Path(results.save_dir) / "weights" / "best.pt"
    models_dir = ROOT / "models"
    models_dir.mkdir(exist_ok=True)
    target_pt = models_dir / "wastesense_best.pt"
    shutil.copy2(best_pt, target_pt)
    print(f"Saved best model to {target_pt}")

    if export_onnx:
        best_model = YOLO(str(target_pt))
        best_model.export(format="onnx", imgsz=imgsz)
        print(f"Exported ONNX model alongside {target_pt}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train or fine-tune AI WasteSense YOLO model")
    parser.add_argument("--weights", default="yolo26s.pt")
    parser.add_argument("--data", default="data/processed/data_balanced.yaml")
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--name", default="yolo26s_waste_balanced")
    parser.add_argument("--optimizer", default="auto")
    parser.add_argument("--lr0", type=float, default=0.01)
    parser.add_argument("--cls", type=float, default=1.2)
    parser.add_argument("--close-mosaic", type=int, default=10)
    parser.add_argument("--patience", type=int, default=15)
    args = parser.parse_args()

    train_model(
        base_weights=args.weights,
        data_yaml=args.data,
        epochs=args.epochs,
        batch=args.batch,
        run_name=args.name,
        lr0=args.lr0,
        optimizer=args.optimizer,
        cls_gain=args.cls,
        close_mosaic=args.close_mosaic,
        patience=args.patience,
    )
