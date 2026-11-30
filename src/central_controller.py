import argparse
import logging
import sys
import threading
import time
from pathlib import Path
import cv2
import requests
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT))

from config.waste_taxonomy import resolve_decision
from hardware.hardware_controller import HardwareController
from src.camera_stream import CameraStream
from src.preprocessing import enhance_frame_for_lighting
from src.scene_guard import SceneGuard, is_false_scene_detection
from src.zone_tracker import ScanningZoneManager

LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.FileHandler(LOG_DIR / "wastesense.log"), logging.StreamHandler()],
)
logger = logging.getLogger("WasteSense.Central")


def _resolve_repo_path(raw_path: str) -> Path:
    path = Path(raw_path)
    if path.exists() or path.is_absolute():
        return path
    candidate = ROOT / path
    return candidate if candidate.exists() else path


class CentralController:
    def __init__(
        self,
        weights: str,
        api_url: str,
        source: str,
        cam_index: int,
        com_port: str,
        simulate: bool,
        headless: bool = False,
        conf: float = 0.42,
        use_scene_guard: bool = True,
        save_uncertain: bool = True,
    ):
        resolved_weights = _resolve_repo_path(weights)
        if not resolved_weights.exists():
            raise FileNotFoundError(
                f"Model weights not found at '{weights}' (resolved: '{resolved_weights}')."
            )

        self.api_url = api_url.rstrip("/")
        self.conf = conf
        self.model = YOLO(str(resolved_weights))

        coco_weights = _resolve_repo_path("yolo26n.pt")
        self.scene_guard = SceneGuard(coco_weights, enabled=use_scene_guard)
        if self.scene_guard.model is not None:
            logger.info("COCO non-waste scene guard enabled (%s).", coco_weights.name)

        self.stream = CameraStream(source_type=source, camera_index=cam_index)
        self.zone_mgr = ScanningZoneManager(
            uncertain_dir=str(ROOT / "data" / "uncertain_samples"),
            save_uncertain=save_uncertain,
        )
        self.hw = HardwareController(port=com_port, simulate=simulate)
        self.headless = headless
        self.running = False
        self._stop_event = threading.Event()
        self._thread_local = threading.local()
        self._last_sent_fills: dict[int, float] = {}
        self._frame_lock = threading.Lock()
        self._pending_frame_jpg: bytes | None = None
        self._frame_event = threading.Event()

    def _get_session(self) -> requests.Session:
        session = getattr(self._thread_local, "session", None)
        if session is None:
            session = requests.Session()
            self._thread_local.session = session
        return session

    def _post_json(self, path: str, payload: dict, timeout: float = 5.0):
        try:
            return self._get_session().post(f"{self.api_url}{path}", json=payload, timeout=timeout)
        except Exception as exc:
            logger.warning("Backend POST %s failed: %s", path, exc)
            return None

    def _frame_upload_loop(self):
        """Uploads the latest annotated JPEG frame asynchronously without blocking detection."""
        session = self._get_session()
        while self.running:
            if not self._frame_event.wait(timeout=0.5):
                continue
            self._frame_event.clear()
            with self._frame_lock:
                payload = self._pending_frame_jpg
                self._pending_frame_jpg = None
            if payload:
                try:
                    session.post(f"{self.api_url}/api/stream/frame", data=payload, timeout=2.5)
                except Exception:
                    pass

    def _background_monitor(self):
        """Monitors hardware heartbeat, bin fill sensors, E-Stop, and manual overrides."""
        session = self._get_session()
        while self.running:
            try:
                hw_ok = self.hw.ping()
                mode = "simulated" if self.hw.simulate else self.hw.port
                session.post(
                    f"{self.api_url}/api/control/heartbeat",
                    params={"connected": hw_ok, "mode": mode},
                    timeout=4.0,
                )

                resp = session.get(f"{self.api_url}/api/control/state", timeout=4.0)
                if resp.ok:
                    state = resp.json()
                    if state.get("estop") and not self.hw.estop_active:
                        self.hw.emergency_stop()
                    elif not state.get("estop") and self.hw.estop_active:
                        self.hw.resume()

                    emptied_bins = state.get("emptied_bins") or []
                    if emptied_bins:
                        for bin_id in emptied_bins:
                            self.hw.reset_bin_fill(int(bin_id))
                            self._last_sent_fills[int(bin_id)] = 0.0
                        session.post(f"{self.api_url}/api/control/emptied-bins/clear", timeout=4.0)

                    manual_bin = state.get("manual_sort_bin")
                    if manual_bin is not None:
                        logger.info("Executing MANUAL OVERRIDE -> Bin %d", manual_bin)
                        self.hw.sort_item(int(manual_bin), travel_delay_ms=0)
                        clear_resp = session.post(f"{self.api_url}/api/control/manual-sort/clear", timeout=4.0)
                        if not clear_resp.ok:
                            logger.warning("Failed to clear manual sort state: %s", clear_resp.status_code)

                for bin_id, fill_pct in self.hw.read_bin_sensors().items():
                    rounded = round(fill_pct, 1)
                    if self._last_sent_fills.get(bin_id) != rounded:
                        res = self._post_json(f"/api/bins/{bin_id}/sensor", {"fill_level_pct": rounded})
                        if res is not None and res.ok:
                            self._last_sent_fills[bin_id] = rounded
            except Exception as exc:
                logger.debug("Monitor loop warning: %s", exc)
            if self._stop_event.wait(timeout=3.0):
                break

    def _handle_classification_event(self, event: dict):
        """Steps 7-11: Actuate hardware, confirm sorting, log to DB, upload uncertain image."""
        allow_auto = event["allow_auto_sort"]
        bin_id = event["bin_id"]

        if not allow_auto:
            sorting_success = False
            failure_reason = f"Auto-sort blocked ({event['status']})"
            logger.warning("Blocked auto-sort for %s (conf=%.2f)", event["object_name"], event["confidence"])
        else:
            sorting_success, failure_reason = self.hw.sort_item(bin_id)

        payload = {
            "object_name": event["object_name"],
            "category": event["category"],
            "confidence_score": event["confidence"],
            "destination_bin_id": bin_id,
            "sorting_success": sorting_success,
            "failure_reason": failure_reason,
            "is_uncertain": event["status"] in ("REINSPECT", "UNKNOWN"),
        }

        resp = self._post_json("/api/detections", payload)
        if resp is not None and resp.ok and "uncertain_saved_to" in event:
            event_id = resp.json().get("id")
            img_path = Path(event["uncertain_saved_to"])
            if event_id and img_path.exists():
                try:
                    with img_path.open("rb") as f:
                        self._get_session().post(
                            f"{self.api_url}/api/detections/{event_id}/image",
                            files={"file": (img_path.name, f, "image/jpeg")},
                            timeout=10.0,
                        )
                except Exception as exc:
                    logger.warning("Uncertain image upload failed: %s", exc)

    def _shutdown(self, session: requests.Session):
        """Releases local devices immediately and best-effort notifies the API."""
        self.running = False
        self._stop_event.set()
        self._frame_event.set()

        cleanup_steps = [self.stream.stop, self.hw.disconnect]
        if not self.headless:
            cleanup_steps.append(cv2.destroyAllWindows)
        for step in cleanup_steps:
            try:
                step()
            except (Exception, KeyboardInterrupt):
                pass

        try:
            session.post(
                f"{self.api_url}/api/control/heartbeat",
                params={"connected": False, "mode": "offline"},
                timeout=(1.0, 1.5),
            )
        except (Exception, KeyboardInterrupt):
            pass
        finally:
            try:
                session.close()
            except Exception:
                pass

    def run(self):
        session = self._get_session()
        last_push = 0.0
        try:
            self.hw.connect()
            self.stream.start()
            self.running = True
            threading.Thread(target=self._background_monitor, daemon=True).start()
            threading.Thread(target=self._frame_upload_loop, daemon=True).start()
            logger.info("AI WasteSense Central Controller running. Press 'q' in window or Ctrl+C to stop.")
            while self.running:
                ok, frame = self.stream.read()
                if not ok or frame is None:
                    time.sleep(0.01)
                    continue

                processed = enhance_frame_for_lighting(frame)
                results = self.model.track(
                    source=processed,
                    persist=True,
                    tracker="bytetrack.yaml",
                    conf=self.conf,
                    iou=0.50,
                    agnostic_nms=True,
                    imgsz=640,
                    verbose=False,
                )
                scene_boxes, fallback_items = self.scene_guard.analyze_frame(processed)

                annotated = processed.copy()
                zx1, zy1, zx2, zy2 = self.zone_mgr.get_zone_pixels(annotated.shape)
                zone_color = (0, 0, 255) if self.hw.estop_active else (0, 255, 200)
                cv2.rectangle(annotated, (zx1, zy1), (zx2, zy2), zone_color, 2)
                cv2.putText(
                    annotated,
                    "E-STOP ACTIVE" if self.hw.estop_active else "SCANNING ZONE",
                    (zx1 + 8, zy1 + 24), cv2.FONT_HERSHEY_SIMPLEX, 0.65, zone_color, 2,
                )

                detections = []
                primary_boxes = []
                boxes = results[0].boxes
                if boxes is not None and boxes.id is not None:
                    for bbox, conf, cls_id, tid in zip(
                        boxes.xyxy.cpu().numpy().astype(int),
                        boxes.conf.cpu().numpy(),
                        boxes.cls.cpu().numpy().astype(int),
                        boxes.id.cpu().numpy().astype(int),
                    ):
                        x1, y1, x2, y2 = map(int, bbox)
                        raw_name = self.model.names[cls_id]
                        if is_false_scene_detection((x1, y1, x2, y2), raw_name, float(conf), annotated.shape, scene_boxes):
                            continue

                        primary_boxes.append((x1, y1, x2, y2))
                        decision = resolve_decision(raw_name, float(conf))
                        detections.append({
                            "track_id": int(tid), "raw_name": raw_name, "conf": float(conf),
                            "bbox": (x1, y1, x2, y2), "decision": decision,
                        })
                        cv2.rectangle(annotated, (x1, y1), (x2, y2), decision["color_bgr"], 2)
                        label = f"#{tid} {decision['object_name']} ({conf*100:.0f}%)"
                        cv2.putText(annotated, label, (x1, max(18, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.52, decision["color_bgr"], 2)

                for idx, (fb_name, fb_conf, fb_box) in enumerate(
                    self.scene_guard.filter_non_overlapping_fallbacks(fallback_items, primary_boxes)
                ):
                    x1, y1, x2, y2 = fb_box
                    fb_tid = 90000 + idx
                    decision = resolve_decision(fb_name, fb_conf)
                    detections.append({
                        "track_id": fb_tid, "raw_name": fb_name, "conf": fb_conf,
                        "bbox": fb_box, "decision": decision,
                    })
                    cv2.rectangle(annotated, (x1, y1), (x2, y2), decision["color_bgr"], 2)
                    label = f"#{fb_tid} {decision['object_name']} ({fb_conf*100:.0f}%)"
                    cv2.putText(annotated, label, (x1, max(18, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.52, decision["color_bgr"], 2)

                for ev in self.zone_mgr.update(processed, detections):
                    threading.Thread(target=self._handle_classification_event, args=(ev,), daemon=True).start()

                now = time.time()
                if now - last_push >= 0.066:
                    ok_enc, buf = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 75])
                    if ok_enc:
                        with self._frame_lock:
                            self._pending_frame_jpg = buf.tobytes()
                        self._frame_event.set()
                    last_push = now

                if not self.headless:
                    cv2.imshow("AI WasteSense - Central Controller", annotated)
                    if (cv2.waitKey(1) & 0xFF) in (ord("q"), 27):
                        break
                    try:
                        if cv2.getWindowProperty("AI WasteSense - Central Controller", cv2.WND_PROP_VISIBLE) < 1:
                            break
                    except cv2.error:
                        break
                else:
                    time.sleep(0.01)
        except KeyboardInterrupt:
            logger.info("Interrupted by user. Shutting down...")
        finally:
            self._shutdown(session)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI WasteSense Central Controller")
    parser.add_argument("--weights", default="models/wastesense_best.pt")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--source", choices=["usb", "picam"], default="usb")
    parser.add_argument("--cam-index", type=int, default=0)
    parser.add_argument("--port", default="COM3")
    parser.add_argument("--conf", type=float, default=0.42, help="Minimum raw detection confidence")
    parser.add_argument("--no-scene-guard", action="store_true", help="Disable COCO person/furniture guard")
    parser.add_argument("--no-save-uncertain", action="store_true", help="Do not save or upload uncertain webcam images")
    parser.add_argument("--simulate", action="store_true", help="Run without physical Arduino")
    parser.add_argument("--headless", action="store_true", help="Disable OpenCV preview window")
    args = parser.parse_args()

    CentralController(
        args.weights,
        args.api_url,
        args.source,
        args.cam_index,
        args.port,
        args.simulate,
        args.headless,
        args.conf,
        not args.no_scene_guard,
        not args.no_save_uncertain,
    ).run()
