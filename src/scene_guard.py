from pathlib import Path
from typing import Dict, List, Tuple
from ultralytics import YOLO

# COCO classes representing non-waste background/scene structures:
# 0: person, 56: chair, 57: couch, 59: bed, 60: dining table, 62: tv
NON_WASTE_COCO_CLASSES = [0, 56, 57, 59, 60, 62]

# Unambiguous everyday COCO classes mapped to waste taxonomy names when primary model misses them
COCO_FALLBACK_MAP: Dict[int, str] = {
    39: "plastic_bottle",  # bottle
    46: "banana",          # banana
    47: "apple",           # apple
    49: "orange",          # orange
    64: "mouse",           # computer mouse
    66: "keyboard",        # keyboard
    67: "cell_phone",      # cell phone
}
GUARD_AND_FALLBACK_CLASSES = sorted(set(NON_WASTE_COCO_CLASSES) | set(COCO_FALLBACK_MAP.keys()))


def _intersection_area(a: Tuple[int, int, int, int], b: Tuple[int, int, int, int]) -> int:
    ix1 = max(a[0], b[0])
    iy1 = max(a[1], b[1])
    ix2 = min(a[2], b[2])
    iy2 = min(a[3], b[3])
    if ix2 <= ix1 or iy2 <= iy1:
        return 0
    return (ix2 - ix1) * (iy2 - iy1)


def _iou(a: Tuple[int, int, int, int], b: Tuple[int, int, int, int]) -> float:
    inter = _intersection_area(a, b)
    if inter == 0:
        return 0.0
    area_a = max(1, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / float(area_a + area_b - inter)


def is_false_scene_detection(
    bbox: Tuple[int, int, int, int],
    raw_name: str,
    conf: float,
    frame_shape: Tuple[int, ...],
    scene_boxes: List[Tuple[int, Tuple[int, int, int, int]]],
) -> bool:
    """Rejects tiny noise, full-frame boxes, and false positives on people/furniture."""
    h, w = frame_shape[:2]
    frame_area = float(max(1, h * w))
    box_area = max(1, (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]))
    area_ratio = box_area / frame_area
    if area_ratio < 0.01 or area_ratio > 0.85:
        return True

    for cls_id, s_box in scene_boxes:
        overlap_ratio = _intersection_area(bbox, s_box) / box_area
        if cls_id in (56, 57, 59, 60, 62) and overlap_ratio >= 0.55:
            return True
        if cls_id == 0 and overlap_ratio >= 0.80:
            if raw_name in ("plastic carry", "cloth", "cotton") or conf < 0.75:
                return True
    return False


class SceneGuard:
    """Lightweight COCO detector to suppress scene false positives and catch everyday items."""

    def __init__(self, weights_path: Path | None = None, enabled: bool = True):
        self.model = None
        if enabled and weights_path is not None and weights_path.exists():
            self.model = YOLO(str(weights_path))

    def analyze_frame(
        self, frame
    ) -> Tuple[List[Tuple[int, Tuple[int, int, int, int]]], List[Tuple[str, float, Tuple[int, int, int, int]]]]:
        """Returns (scene_boxes, fallback_items) from a single fast COCO pass."""
        if self.model is None:
            return [], []
        res = self.model.predict(
            source=frame, conf=0.45, classes=GUARD_AND_FALLBACK_CLASSES, imgsz=416, verbose=False
        )[0]
        scene_boxes: List[Tuple[int, Tuple[int, int, int, int]]] = []
        fallback_items: List[Tuple[str, float, Tuple[int, int, int, int]]] = []
        if res.boxes is not None:
            for b, c, ci in zip(
                res.boxes.xyxy.cpu().numpy().astype(int),
                res.boxes.conf.cpu().numpy(),
                res.boxes.cls.cpu().numpy().astype(int),
            ):
                cls_id = int(ci)
                box = (int(b[0]), int(b[1]), int(b[2]), int(b[3]))
                if cls_id in NON_WASTE_COCO_CLASSES:
                    scene_boxes.append((cls_id, box))
                elif cls_id in COCO_FALLBACK_MAP and float(c) >= 0.55:
                    fallback_items.append((COCO_FALLBACK_MAP[cls_id], float(c), box))
        return scene_boxes, fallback_items

    def detect_scene_boxes(self, frame) -> List[Tuple[int, Tuple[int, int, int, int]]]:
        scene_boxes, _ = self.analyze_frame(frame)
        return scene_boxes

    @staticmethod
    def filter_non_overlapping_fallbacks(
        fallback_items: List[Tuple[str, float, Tuple[int, int, int, int]]],
        primary_boxes: List[Tuple[int, int, int, int]],
    ) -> List[Tuple[str, float, Tuple[int, int, int, int]]]:
        """Keeps COCO fallback items only when no primary waste box already covers them."""
        return [
            item
            for item in fallback_items
            if all(_iou(item[2], pbox) < 0.30 for pbox in primary_boxes)
        ]
