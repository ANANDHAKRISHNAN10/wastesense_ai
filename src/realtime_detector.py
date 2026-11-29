import argparse
import sys
import time
from pathlib import Path
import cv2
import numpy as np
from ultralytics import YOLO

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config.waste_taxonomy import resolve_decision
from src.camera_stream import CameraStream
from src.preprocessing import enhance_frame_for_lighting
from src.scene_guard import SceneGuard, is_false_scene_detection
from src.zone_tracker import ScanningZoneManager


def draw_info_panel(
    frame_height: int,
    counts: dict,
    recent_events: list,
    fps: float,
    panel_width: int = 360,
) -> np.ndarray:
    """Renders the dedicated side information panel."""
    panel = np.full((frame_height, panel_width, 3), (28, 28, 32), dtype=np.uint8)

    def put(text: str, y: int, scale: float = 0.58, color=(235, 235, 235), thick: int = 1):
        cv2.putText(panel, text, (18, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, thick, cv2.LINE_AA)

    put("AI WASTESENSE", 36, 0.8, (0, 220, 140), 2)
    put(f"Live FPS: {fps:.1f}", 64, 0.55, (180, 180, 180), 1)
    cv2.line(panel, (16, 78), (panel_width - 16, 78), (70, 70, 80), 1)

    put("DETECTION SUMMARY", 108, 0.6, (0, 200, 255), 2)
    rows = [
        ("Total Detected", counts["Total"], (255, 255, 255)),
        ("Biodegradable", counts["Biodegradable"], (60, 200, 80)),
        ("Plastic", counts["Plastic"], (0, 210, 255)),
        ("Paper", counts["Paper"], (255, 160, 60)),
        ("Metal", counts["Metal"], (190, 190, 190)),
        ("Glass", counts["Glass"], (200, 220, 40)),
        ("Other Categories", counts["Other"], (180, 110, 255)),
    ]

    y = 142
    for label, val, col in rows:
        put(f"{label}:", y, 0.56, (210, 210, 210), 1)
        cv2.putText(panel, str(val), (panel_width - 70, y), cv2.FONT_HERSHEY_SIMPLEX, 0.62, col, 2, cv2.LINE_AA)
        y += 32

    cv2.line(panel, (16, y + 6), (panel_width - 16, y + 6), (70, 70, 80), 1)
    y += 34
    put("RECENT EVENTS (1x / ITEM)", y, 0.55, (0, 200, 255), 2)
    y += 28

    for ev in recent_events:
        if y > frame_height - 45:
            break
        status_col = (60, 220, 100) if ev["status"] == "ACCEPT" else (0, 165, 255)
        put(f"#{ev['track_id']} {ev['object_name']} ({ev['confidence']*100:.0f}%)", y, 0.48, status_col, 1)
        y += 18
        put(f"   {ev['category']} -> Bin {ev['bin_id']} [{ev['status']}]", y, 0.44, (170, 170, 170), 1)
        y += 26

    put("Keys: [Q] Quit  [R] Reset Counts", frame_height - 18, 0.45, (140, 140, 140), 1)
    return panel


def main():
    parser = argparse.ArgumentParser(description="AI WasteSense Real-Time Detection Module")
    parser.add_argument("--weights", default="models/wastesense_best.pt", help="Path to .pt or .onnx weights")
    parser.add_argument("--source", choices=["usb", "picam"], default="usb", help="Camera type")
    parser.add_argument("--cam-index", type=int, default=0, help="USB camera index")
    parser.add_argument("--imgsz", type=int, default=640, help="YOLO inference size")
    parser.add_argument("--conf", type=float, default=0.42, help="Minimum raw detection confidence")
    args = parser.parse_args()

    weights_path = Path(args.weights)
    if not weights_path.exists() and not weights_path.is_absolute():
        weights_path = Path(__file__).resolve().parent.parent / weights_path
    if not weights_path.exists():
        raise FileNotFoundError(
            f"Model weights not found at '{args.weights}'. Train the model first or pass --weights yolo26n.pt to test."
        )

    root = Path(__file__).resolve().parent.parent
    model = YOLO(str(weights_path))
    scene_guard = SceneGuard(root / "yolo26n.pt", enabled=True)
    stream = CameraStream(source_type=args.source, camera_index=args.cam_index).start()
    zone_mgr = ScanningZoneManager(
        uncertain_dir=str(root / "data" / "uncertain_samples")
    )

    prev_time = time.time()
    fps = 0.0

    try:
        while True:
            ok, frame = stream.read()
            if not ok or frame is None:
                continue

            processed = enhance_frame_for_lighting(frame)

            # ByteTrack persistent multi-object tracking
            results = model.track(
                source=processed,
                persist=True,
                tracker="bytetrack.yaml",
                conf=args.conf,
                iou=0.50,
                agnostic_nms=True,
                imgsz=args.imgsz,
                verbose=False,
            )
            scene_boxes, fallback_items = scene_guard.analyze_frame(processed)

            annotated = processed.copy()
            zx1, zy1, zx2, zy2 = zone_mgr.get_zone_pixels(annotated.shape)
            cv2.rectangle(annotated, (zx1, zy1), (zx2, zy2), (0, 255, 200), 2)
            cv2.putText(
                annotated, "SCANNING ZONE", (zx1 + 8, zy1 + 24),
                cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 200), 2, cv2.LINE_AA
            )

            frame_detections = []
            primary_boxes = []
            boxes = results[0].boxes
            if boxes is not None and boxes.id is not None:
                xyxy_list = boxes.xyxy.cpu().numpy().astype(int)
                conf_list = boxes.conf.cpu().numpy()
                cls_list = boxes.cls.cpu().numpy().astype(int)
                id_list = boxes.id.cpu().numpy().astype(int)

                for bbox, conf, cls_id, track_id in zip(xyxy_list, conf_list, cls_list, id_list):
                    raw_name = model.names[cls_id]
                    x1, y1, x2, y2 = map(int, bbox)
                    if is_false_scene_detection((x1, y1, x2, y2), raw_name, float(conf), annotated.shape, scene_boxes):
                        continue
                    primary_boxes.append((x1, y1, x2, y2))
                    decision = resolve_decision(raw_name, float(conf))

                    frame_detections.append({
                        "track_id": int(track_id),
                        "raw_name": raw_name,
                        "conf": float(conf),
                        "bbox": (x1, y1, x2, y2),
                        "decision": decision,
                    })

                    # Draw bounding box and label
                    color = decision["color_bgr"]
                    cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
                    label = f"ID:{track_id} {decision['object_name']} | {decision['category']} ({conf*100:.1f}%)"
                    (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                    cv2.rectangle(annotated, (x1, max(0, y1 - th - 10)), (x1 + tw + 8, y1), color, -1)
                    cv2.putText(annotated, label, (x1 + 4, max(12, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)

            for idx, (fb_name, fb_conf, fb_box) in enumerate(
                scene_guard.filter_non_overlapping_fallbacks(fallback_items, primary_boxes)
            ):
                x1, y1, x2, y2 = fb_box
                fb_tid = 90000 + idx
                decision = resolve_decision(fb_name, fb_conf)
                frame_detections.append({
                    "track_id": fb_tid,
                    "raw_name": fb_name,
                    "conf": fb_conf,
                    "bbox": fb_box,
                    "decision": decision,
                })
                color = decision["color_bgr"]
                cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
                label = f"ID:{fb_tid} {decision['object_name']} | {decision['category']} ({fb_conf*100:.1f}%)"
                (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                cv2.rectangle(annotated, (x1, max(0, y1 - th - 10)), (x1 + tw + 8, y1), color, -1)
                cv2.putText(annotated, label, (x1 + 4, max(12, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)

            # Process zone entry/exit and generate single-item events
            zone_mgr.update(processed, frame_detections)

            # FPS calculation
            now = time.time()
            fps = 0.9 * fps + 0.1 * (1.0 / max(1e-6, now - prev_time))
            prev_time = now

            panel = draw_info_panel(annotated.shape[0], zone_mgr.counts, zone_mgr.recent_events, fps)
            combined = np.hstack((annotated, panel))

            cv2.imshow("AI WasteSense - Real-Time Detection & Tracking", combined)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
            elif key == ord("r"):
                for k in zone_mgr.counts:
                    zone_mgr.counts[k] = 0
                zone_mgr.recent_events.clear()
            try:
                if cv2.getWindowProperty("AI WasteSense - Real-Time Detection & Tracking", cv2.WND_PROP_VISIBLE) < 1:
                    break
            except cv2.error:
                break

    except KeyboardInterrupt:
        print("\n[INFO] Interrupted by user. Shutting down...")
    finally:
        for cleanup in (stream.stop, cv2.destroyAllWindows):
            try:
                cleanup()
            except (Exception, KeyboardInterrupt):
                pass


if __name__ == "__main__":
    main()