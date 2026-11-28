from pathlib import Path
import shutil
from ultralytics import YOLO

def train_model(
    base_weights: str = "yolo26n.pt",  # Use yolo26s.pt for higher accuracy on laptop GPU
    data_yaml: str = "data/processed/data.yaml",
    epochs: int = 80,
    imgsz: int = 640,
    batch: int = 16,
):
    model = YOLO(base_weights)
    results = model.train(
        data=data_yaml,
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        project="runs/wastesense",
        name="yolo26_waste",
        # Robustness augmentations for overlapping, partial, and poorly lit waste
        hsv_h=0.015,
        hsv_s=0.6,
        hsv_v=0.45,
        degrees=20.0,
        mosaic=1.0,
        mixup=0.15,
        erasing=0.2,
        patience=20,
        save=True,
    )

    best_pt = Path(results.save_dir) / "weights" / "best.pt"
    models_dir = Path("models")
    models_dir.mkdir(exist_ok=True)
    target_pt = models_dir / "wastesense_best.pt"
    shutil.copy2(best_pt, target_pt)

    # Export ONNX for fast Raspberry Pi / CPU deployment
    best_model = YOLO(str(target_pt))
    best_model.export(format="onnx", imgsz=imgsz)
    print(f"Saved best model to {target_pt} and exported ONNX.")

if __name__ == "__main__":
    train_model()