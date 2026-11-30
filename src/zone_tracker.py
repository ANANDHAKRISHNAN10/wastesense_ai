import json
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Tuple
import cv2
import numpy as np

from config.waste_taxonomy import resolve_decision

PRIMARY_CATEGORIES = ("Biodegradable", "Plastic", "Paper", "Metal", "Glass")


@dataclass
class TrackState:
    track_id: int
    in_zone: bool = False
    event_emitted: bool = False
    frames_in_zone: int = 0
    best_conf: float = 0.0
    best_raw_name: str = "unknown"
    best_decision: Dict = field(default_factory=dict)
    best_bbox: Tuple[int, int, int, int] = (0, 0, 0, 0)
    class_scores: Dict[str, float] = field(default_factory=lambda: defaultdict(float))
    class_best_conf: Dict[str, float] = field(default_factory=dict)
    class_counts: Dict[str, int] = field(default_factory=lambda: defaultdict(int))
    last_seen_ts: float = field(default_factory=time.time)


class ScanningZoneManager:
    """Manages ROI entry/exit, temporal class voting, single-item counting, and uncertain sample capture."""

    def __init__(
        self,
        zone_norm: Tuple[float, float, float, float] = (0.20, 0.15, 0.80, 0.85),
        min_stable_frames: int = 8,
        min_exit_frames: int = 4,
        track_ttl_sec: float = 2.0,
        uncertain_dir: str = "data/uncertain_samples",
        save_uncertain: bool = True,
    ):
        self.zone_norm = zone_norm  # (x1_frac, y1_frac, x2_frac, y2_frac)
        self.min_stable_frames = min_stable_frames
        self.min_exit_frames = min_exit_frames
        self.track_ttl_sec = track_ttl_sec
        self.save_uncertain = save_uncertain
        self.uncertain_dir = Path(uncertain_dir)
        if self.save_uncertain:
            self.uncertain_dir.mkdir(parents=True, exist_ok=True)

        self.tracks: Dict[int, TrackState] = {}
        self.counts: Dict[str, int] = {
            "Total": 0,
            "Biodegradable": 0,
            "Plastic": 0,
            "Paper": 0,
            "Metal": 0,
            "Glass": 0,
            "Other": 0,
        }
        self.recent_events: List[Dict] = []

    def get_zone_pixels(self, frame_shape: Tuple[int, int, int]) -> Tuple[int, int, int, int]:
        h, w = frame_shape[:2]
        return (
            int(self.zone_norm[0] * w),
            int(self.zone_norm[1] * h),
            int(self.zone_norm[2] * w),
            int(self.zone_norm[3] * h),
        )

    def _is_inside_zone(self, bbox: Tuple[int, int, int, int], zone_px: Tuple[int, int, int, int]) -> bool:
        cx = (bbox[0] + bbox[2]) // 2
        cy = (bbox[1] + bbox[3]) // 2
        return zone_px[0] <= cx <= zone_px[2] and zone_px[1] <= cy <= zone_px[3]

    def update(
        self,
        frame: np.ndarray,
        detections: List[Dict],
    ) -> List[Dict]:
        """Updates track states and returns newly generated single-item classification events."""
        now = time.time()
        zone_px = self.get_zone_pixels(frame.shape)
        new_events: List[Dict] = []
        active_ids = set()

        for det in detections:
            tid = det["track_id"]
            active_ids.add(tid)
            inside = self._is_inside_zone(det["bbox"], zone_px)

            if tid not in self.tracks:
                self.tracks[tid] = TrackState(track_id=tid)

            state = self.tracks[tid]
            was_in_zone = state.in_zone
            state.in_zone = inside
            state.last_seen_ts = now

            if inside:
                state.frames_in_zone += 1
                raw_name = det["raw_name"]
                conf = float(det["conf"])
                state.class_scores[raw_name] += conf
                state.class_counts[raw_name] += 1
                if conf >= state.class_best_conf.get(raw_name, 0.0):
                    state.class_best_conf[raw_name] = conf

                if conf >= state.best_conf:
                    state.best_conf = conf
                    state.best_raw_name = raw_name
                    state.best_decision = det["decision"]
                    state.best_bbox = det["bbox"]

                if not state.event_emitted and state.frames_in_zone >= self.min_stable_frames:
                    event = self._finalize_event(state, frame, trigger="ZONE_STABLE")
                    new_events.append(event)

            elif was_in_zone and not state.event_emitted and state.frames_in_zone >= self.min_exit_frames:
                event = self._finalize_event(state, frame, trigger="ZONE_EXIT")
                new_events.append(event)

        expired = [
            tid for tid, st in self.tracks.items()
            if tid not in active_ids and (now - st.last_seen_ts) > self.track_ttl_sec
        ]
        for tid in expired:
            st = self.tracks.pop(tid)
            if not st.event_emitted and st.frames_in_zone >= self.min_exit_frames:
                event = self._finalize_event(st, frame, trigger="TRACK_EXIT")
                new_events.append(event)

        return new_events

    def _resolve_voted_decision(self, state: TrackState) -> Tuple[str, float, Dict]:
        """Selects the winning class via confidence-weighted temporal voting."""
        if not state.class_scores:
            return state.best_raw_name, state.best_conf, state.best_decision

        winning_raw = max(state.class_scores.items(), key=lambda kv: kv[1])[0]
        peak_conf = state.class_best_conf.get(winning_raw, state.best_conf)
        mean_conf = state.class_scores[winning_raw] / max(1, state.class_counts[winning_raw])
        voted_conf = max(peak_conf, mean_conf)
        return winning_raw, voted_conf, resolve_decision(winning_raw, voted_conf)

    def _finalize_event(self, state: TrackState, frame: np.ndarray, trigger: str) -> Dict:
        state.event_emitted = True
        winning_raw, voted_conf, decision = self._resolve_voted_decision(state)
        category = decision.get("category", "Other/Unknown")

        self.counts["Total"] += 1
        if category in PRIMARY_CATEGORIES:
            self.counts[category] += 1
        else:
            self.counts["Other"] += 1

        event = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "track_id": state.track_id,
            "object_name": decision.get("object_name", "Unknown Object"),
            "raw_class": winning_raw,
            "category": category,
            "confidence": round(voted_conf, 4),
            "bin_id": decision.get("bin_id", 9),
            "status": decision.get("status", "UNKNOWN"),
            "allow_auto_sort": decision.get("allow_auto_sort", False),
            "trigger": trigger,
        }

        if self.save_uncertain and event["status"] in ("REINSPECT", "UNKNOWN"):
            saved_path = self._save_uncertain_sample(frame, state.best_bbox, event)
            event["uncertain_saved_to"] = str(saved_path)

        self.recent_events.insert(0, event)
        self.recent_events = self.recent_events[:6]
        print(f"[EVENT] {json.dumps(event)}")
        return event

    def _save_uncertain_sample(
        self,
        frame: np.ndarray,
        bbox: Tuple[int, int, int, int],
        event: Dict,
    ) -> Path:
        ts_id = f"{int(time.time() * 1000)}_id{event['track_id']}"
        img_path = self.uncertain_dir / f"{ts_id}_full.jpg"
        crop_path = self.uncertain_dir / f"{ts_id}_crop.jpg"
        meta_path = self.uncertain_dir / f"{ts_id}.json"

        cv2.imwrite(str(img_path), frame)
        x1, y1, x2, y2 = bbox
        h, w = frame.shape[:2]
        crop = frame[max(0, y1):min(h, y2), max(0, x1):min(w, x2)]
        if crop.size > 0:
            cv2.imwrite(str(crop_path), crop)

        meta = {**event, "bbox_xyxy": list(bbox)}
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return img_path
