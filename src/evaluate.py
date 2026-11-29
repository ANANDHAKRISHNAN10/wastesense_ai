from pathlib import Path
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent


def _resolve_path(raw_path: str) -> str:
    p = Path(raw_path)
    if p.exists() or p.is_absolute():
        return str(p)
    candidate = ROOT / p
    return str(candidate if candidate.exists() else p)


def evaluate_model(
    weights_path: str = "models/wastesense_best.pt",
    data_yaml: str = "data/unified_v3/data.yaml",
    split: str = "test",
):
    resolved_weights = _resolve_path(weights_path)
    resolved_data = _resolve_path(data_yaml)

    model = YOLO(resolved_weights)
    metrics = model.val(data=resolved_data, split=split, imgsz=640, plots=True)

    precision = float(metrics.box.mp)
    recall = float(metrics.box.mr)
    f1_score = (2 * precision * recall) / (precision + recall + 1e-9)
    map50 = float(metrics.box.map50)
    map50_95 = float(metrics.box.map)

    print("\n=== AI WasteSense Evaluation Report ===")
    print(f"Split     : {split}")
    print(f"Precision : {precision:.4f}")
    print(f"Recall    : {recall:.4f}")
    print(f"F1-Score  : {f1_score:.4f}")
    print(f"mAP@50    : {map50:.4f}")
    print(f"mAP@50-95 : {map50_95:.4f}")


if __name__ == "__main__":
    evaluate_model()
