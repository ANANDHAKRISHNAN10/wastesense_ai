from ultralytics import YOLO

def evaluate_model(
    weights_path: str = "models/wastesense_best.pt",
    data_yaml: str = "config/dataset.yaml",
    split: str = "test",
):
    model = YOLO(weights_path)
    metrics = model.val(data=data_yaml, split=split, imgsz=640, plots=True)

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