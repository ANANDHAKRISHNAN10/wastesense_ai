import sys
from pathlib import Path
import cv2
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT))
from config.waste_taxonomy import resolve_decision
from src.preprocessing import enhance_frame_for_lighting


def run_realtime_detection(
    weights_path: str = "models/wastesense_best.pt",
    camera_index: int = 0,
    min_detect_conf: float = 0.25,
):
    resolved_weights = Path(weights_path)
    if not resolved_weights.exists() and not resolved_weights.is_absolute():
        resolved_weights = ROOT / resolved_weights
    if not resolved_weights.exists():
        raise FileNotFoundError(f"Model weights not found at '{weights_path}'.")

    model = YOLO(str(resolved_weights))
    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open camera index {camera_index}")

    print("AI WasteSense Live Detection running. Press 'q' to quit.")
    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            processed_frame = enhance_frame_for_lighting(frame)
            results = model.predict(
                source=processed_frame,
                conf=min_detect_conf,
                iou=0.50,
                imgsz=640,
                verbose=False,
            )

            annotated = processed_frame.copy()
            boxes = results[0].boxes
            if boxes is not None:
                for box in boxes:
                    x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                    conf = float(box.conf[0])
                    cls_id = int(box.cls[0])
                    raw_name = model.names[cls_id]

                    decision = resolve_decision(raw_name, conf)
                    color = decision["color_bgr"]

                    cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)

                    lines = [
                        f"{decision['object_name']} ({conf * 100:.1f}%)",
                        f"Cat: {decision['category']} | {decision['bin_name']}",
                        f"Status: {decision['action_note']}",
                    ]

                    y_cursor = max(20, y1 - 10)
                    for line in reversed(lines):
                        (w, h), _ = cv2.getTextSize(line, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                        cv2.rectangle(annotated, (x1, y_cursor - h - 4), (x1 + w + 6, y_cursor + 2), color, -1)
                        cv2.putText(annotated, line, (x1 + 3, y_cursor - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
                        y_cursor -= h + 8

            cv2.imshow("AI WasteSense - Live Identification", annotated)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    run_realtime_detection()
