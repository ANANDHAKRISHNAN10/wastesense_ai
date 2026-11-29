import json
import random
import re
import shutil
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
import yaml
from ultralytics import YOLOE, YOLOWorld

ROOT = Path(__file__).resolve().parent.parent

UNIFIED_CLASSES = [
    "biodegradable",     # 0 -> Bin 1 (Biodegradable)
    "paper_cardboard",   # 1 -> Bin 2 (Paper)
    "plastic",           # 2 -> Bin 3 (Plastic)
    "metal",             # 3 -> Bin 4 (Metal)
    "glass",             # 4 -> Bin 5 (Glass)
    "e_waste",           # 5 -> Bin 6 (E-waste)
    "hazardous",         # 6 -> Bin 7 (Hazardous)
    "sanitary",          # 7 -> Bin 8 (Sanitary)
    "cloth",             # 8 -> Bin 9 (Other/Unknown - manual check)
]

BoxTuple = Tuple[int, float, float, float, float]  # (cls_id, x1n, y1n, x2n, y2n)


def _xywh_to_xyxy_norm(xc: float, yc: float, bw: float, bh: float) -> Tuple[float, float, float, float]:
    return (
        max(0.0, xc - bw / 2.0),
        max(0.0, yc - bh / 2.0),
        min(1.0, xc + bw / 2.0),
        min(1.0, yc + bh / 2.0),
    )


def _xyxy_to_yolo_line(box: BoxTuple) -> str:
    cid, x1, y1, x2, y2 = box
    xc = max(0.0, min(1.0, (x1 + x2) / 2.0))
    yc = max(0.0, min(1.0, (y1 + y2) / 2.0))
    bw = max(0.001, min(1.0, x2 - x1))
    bh = max(0.001, min(1.0, y2 - y1))
    return f"{cid} {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}"


def _box_area(b: BoxTuple) -> float:
    return max(0.0, b[3] - b[1]) * max(0.0, b[4] - b[2])


def _merge_same_class_boxes(
    boxes: List[BoxTuple], iou_thr: float = 0.35, contain_thr: float = 0.70
) -> List[BoxTuple]:
    """Coalesces overlapping or nested fragments of the same material class."""
    merged = list(boxes)
    changed = True
    while changed and len(merged) > 1:
        changed = False
        next_boxes: List[BoxTuple] = []
        used = [False] * len(merged)
        for i in range(len(merged)):
            if used[i]:
                continue
            cid_i, x1, y1, x2, y2 = merged[i]
            for j in range(i + 1, len(merged)):
                if used[j] or merged[j][0] != cid_i:
                    continue
                _, ax1, ay1, ax2, ay2 = merged[j]
                ix1, iy1 = max(x1, ax1), max(y1, ay1)
                ix2, iy2 = min(x2, ax2), min(y2, ay2)
                if ix2 <= ix1 or iy2 <= iy1:
                    continue
                inter = (ix2 - ix1) * (iy2 - iy1)
                a1 = max(1e-6, (x2 - x1) * (y2 - y1))
                a2 = max(1e-6, (ax2 - ax1) * (ay2 - ay1))
                iou = inter / (a1 + a2 - inter)
                contain = inter / min(a1, a2)
                if iou >= iou_thr or contain >= contain_thr:
                    x1, y1 = min(x1, ax1), min(y1, ay1)
                    x2, y2 = max(x2, ax2), max(y2, ay2)
                    used[j] = True
                    changed = True
            used[i] = True
            next_boxes.append((cid_i, x1, y1, x2, y2))
        merged = next_boxes
    return merged


def _studio_foreground_box(img_bgr: np.ndarray) -> Optional[Tuple[float, float, float, float]]:
    """Extracts a tight foreground box on clean solid-background images, ignoring watermarks."""
    h, w = img_bgr.shape[:2]
    if h < 64 or w < 64:
        return None
    m = max(4, min(h, w) // 20)
    border = np.concatenate(
        [
            img_bgr[:m, :, :].reshape(-1, 3),
            img_bgr[-m:, :, :].reshape(-1, 3),
            img_bgr[:, :m, :].reshape(-1, 3),
            img_bgr[:, -m:, :].reshape(-1, 3),
        ],
        axis=0,
    )
    med = np.median(border, axis=0).astype(np.float32)
    bdist = np.linalg.norm(border.astype(np.float32) - med, axis=1)
    if float(np.percentile(bdist, 90)) > 22.0:
        return None

    diff = np.linalg.norm(img_bgr.astype(np.float32) - med, axis=2)
    mask = (diff > 26.0).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

    num_labels, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    if num_labels <= 1:
        return None
    areas = stats[1:, cv2.CC_STAT_AREA]
    max_area = int(areas.max())
    if max_area < 250:
        return None

    x1s, y1s, x2s, y2s = [], [], [], []
    for comp_idx in range(1, num_labels):
        cx = int(stats[comp_idx, cv2.CC_STAT_LEFT])
        cy = int(stats[comp_idx, cv2.CC_STAT_TOP])
        cw = int(stats[comp_idx, cv2.CC_STAT_WIDTH])
        ch = int(stats[comp_idx, cv2.CC_STAT_HEIGHT])
        carea = int(stats[comp_idx, cv2.CC_STAT_AREA])
        # Skip thin horizontal watermark strips near image top/bottom edges
        if (cy >= int(0.88 * h) or cy + ch <= int(0.10 * h)) and ch <= int(0.09 * h):
            continue
        if carea < max(150, int(0.08 * max_area)):
            continue
        x1s.append(cx)
        y1s.append(cy)
        x2s.append(cx + cw)
        y2s.append(cy + ch)

    if not x1s:
        return None
    x1, y1, x2, y2 = min(x1s), min(y1s), max(x2s), max(y2s)
    area_ratio = ((x2 - x1) * (y2 - y1)) / float(h * w)
    if area_ratio < 0.05 or area_ratio > 0.88:
        return None
    return (x1 / w, y1 / h, x2 / w, y2 / h)


def _deterministic_split(group_key: str) -> str:
    h = sum(ord(ch) * (i + 1) for i, ch in enumerate(group_key)) % 10
    if h < 8:
        return "train"
    if h == 8:
        return "val"
    return "test"


def collect_mrs() -> List[dict]:
    mrs_dir = ROOT / "data" / "external" / "mrs_trash"
    mrs_map = {1: 0, 9: 1, 7: 2, 4: 3, 2: 4, 3: 8}
    records = []
    for sp in ("train", "val", "test"):
        for lp in sorted((mrs_dir / "labels" / sp).glob("*.txt")):
            ip = mrs_dir / "images" / sp / f"{lp.stem}.jpg"
            if not ip.exists():
                continue
            lines = [ln.split() for ln in lp.read_text(encoding="utf-8", errors="ignore").splitlines() if len(ln.split()) >= 5]
            if not lines:
                continue
            raw_cids = [int(p[0]) for p in lines]
            if not all(c in mrs_map for c in raw_cids):
                continue  # Skip images with unmapped Ceramic/Wooden/Leather/Not Recyclable objects
            boxes: List[BoxTuple] = []
            for p in lines:
                cid = mrs_map[int(p[0])]
                x1, y1, x2, y2 = _xywh_to_xyxy_norm(float(p[1]), float(p[2]), float(p[3]), float(p[4]))
                b = (cid, x1, y1, x2, y2)
                if 0.01 <= _box_area(b) <= 0.96:
                    boxes.append(b)
            if boxes:
                records.append({"src": "mrs", "img": ip, "split": sp, "boxes": _merge_same_class_boxes(boxes)})
    return records


def collect_keremberke() -> List[dict]:
    kb_root = ROOT / "data" / "external" / "keremberke_garbage"
    kb_map = {"biodegradable": 0, "cardboard": 1, "paper": 1, "plastic": 2, "metal": 3, "glass": 4}
    records = []
    for orig_sp in ("train", "valid", "test"):
        ann_path = kb_root / orig_sp / "_annotations.coco.json"
        data = json.loads(ann_path.read_text(encoding="utf-8"))
        cats = {c["id"]: c["name"] for c in data["categories"]}
        img_map = {img["id"]: img for img in data["images"]}
        by_img: Dict[int, List[dict]] = defaultdict(list)
        for a in data["annotations"]:
            by_img[a["image_id"]].append(a)
        for img_id, anns in by_img.items():
            if len(anns) > 12:
                continue  # Drop noisy fragmented/mosaic grids
            info = img_map[img_id]
            ip = kb_root / orig_sp / info["file_name"]
            if not ip.exists():
                continue
            w = max(1, int(info["width"]))
            h = max(1, int(info["height"]))
            boxes: List[BoxTuple] = []
            for a in anns:
                cname = cats[a["category_id"]]
                if cname not in kb_map:
                    continue
                bx, by, bw, bh = a["bbox"]
                b = (kb_map[cname], max(0.0, bx / w), max(0.0, by / h), min(1.0, (bx + bw) / w), min(1.0, (by + bh) / h))
                if 0.015 <= _box_area(b) <= 0.92:
                    boxes.append(b)
            if not boxes:
                continue
            boxes = _merge_same_class_boxes(boxes)
            stem_key = re.sub(r"(_(jpg|jpeg|png))?\.rf\.[0-9a-f]+\.jpg$", "", info["file_name"])
            records.append({"src": "kb", "img": ip, "split": _deterministic_split(f"kb_{stem_key}"), "boxes": boxes})
    return records


def collect_coco() -> List[dict]:
    img_dir = ROOT / "data" / "external" / "coco" / "coco" / "images" / "val2017"
    lbl_dir = ROOT / "data" / "external" / "coco" / "coco" / "labels" / "val2017"
    coco_pos_map = {
        46: 0, 47: 0, 49: 0, 50: 0, 51: 0,  # banana, apple, orange, broccoli, carrot -> biodegradable
        40: 4,                              # wine glass -> glass
        63: 5, 64: 5, 65: 5, 66: 5, 67: 5,  # laptop, mouse, remote, keyboard, phone -> e_waste
    }
    scene_neg_ids = {0, 56, 57, 59, 60, 62}
    waste_like_ids = {39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 63, 64, 65, 66, 67, 73, 76, 79}
    records = []
    for lp in sorted(lbl_dir.glob("*.txt")):
        ip = img_dir / f"{lp.stem}.jpg"
        if not ip.exists():
            continue
        lines = [ln.split() for ln in lp.read_text(encoding="utf-8", errors="ignore").splitlines() if len(ln.split()) >= 5]
        cids = [int(p[0]) for p in lines]
        cid_set = set(cids)
        sp = _deterministic_split(f"coco_{lp.stem}")
        if (cid_set & scene_neg_ids) and not (cid_set & waste_like_ids):
            records.append({"src": "coco_neg", "img": ip, "split": sp, "boxes": []})
            continue
        pos_lines = [p for p in lines if int(p[0]) in coco_pos_map]
        if not pos_lines or len(pos_lines) > 8:
            continue
        boxes: List[BoxTuple] = []
        for p in pos_lines:
            cid = coco_pos_map[int(p[0])]
            x1, y1, x2, y2 = _xywh_to_xyxy_norm(float(p[1]), float(p[2]), float(p[3]), float(p[4]))
            b = (cid, x1, y1, x2, y2)
            if 0.015 <= _box_area(b) <= 0.90:
                boxes.append(b)
        if boxes:
            records.append({"src": "coco_pos", "img": ip, "split": sp, "boxes": _merge_same_class_boxes(boxes)})
    return records


def collect_trashbox() -> List[dict]:
    tb_root = ROOT / "data" / "external" / "trashbox" / "TrashBox_train_dataset_subfolders"
    sub_cfg = [
        ("medical/masks", 7, ["surgical mask", "face mask", "mask"], 0.16, 0.08, 450),
        ("medical/gloves", 7, ["rubber glove", "latex glove", "medical glove"], 0.16, 0.08, 450),
        ("medical/medicines", 6, ["pill bottle", "medicine box", "blister pack", "pills"], 0.16, 0.08, 450),
        ("medical/syringe", 6, ["syringe", "medical syringe", "injection needle"], 0.16, 0.06, 450),
        ("e-waste/smartphones", 5, ["smartphone", "mobile phone"], 0.28, 0.12, 300),
        ("e-waste/laptops", 5, ["laptop"], 0.28, 0.12, 350),
        ("e-waste/electrical cables", 5, ["cable", "power cord", "charger cable"], 0.20, 0.10, 400),
        ("e-waste/electronic chips", 5, ["circuit board", "motherboard", "pcb", "microchip"], 0.18, 0.10, 400),
        ("e-waste/small appliances", 5, ["toaster", "kettle", "microwave", "iron", "router"], 0.26, 0.12, 400),
        ("cardboard", 1, ["cardboard box", "cardboard", "carton"], 0.30, 0.14, 400),
    ]
    yw = YOLOWorld(str(ROOT / "yolov8s-worldv2.pt"))
    ye = YOLOE(str(ROOT / "yoloe-11s-seg.pt"))
    records = []
    for sub, target_cid, prompts, cthr, min_total_area, limit in sub_cfg:
        folder = tb_root / sub
        if not folder.exists():
            continue
        yw.set_classes(prompts)
        use_ye_fallback = sub.startswith("medical/") or sub == "e-waste/electronic chips"
        if use_ye_fallback:
            ye.set_classes(prompts, ye.get_text_pe(prompts))
        imgs = sorted([p for p in folder.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png")])
        kept = 0
        for ip in imgs:
            if kept >= limit:
                break
            im_bgr = cv2.imread(str(ip))
            if im_bgr is None:
                continue
            h, w = im_bgr.shape[:2]
            boxes: List[BoxTuple] = []
            sb = _studio_foreground_box(im_bgr)
            if sb is not None:
                boxes.append((target_cid, sb[0], sb[1], sb[2], sb[3]))
            else:
                for detector, d_conf in ((yw, cthr), (ye, 0.18)) if use_ye_fallback else ((yw, cthr),):
                    res = detector.predict(im_bgr, conf=d_conf, imgsz=640, verbose=False)[0]
                    if res.boxes is None:
                        continue
                    cand: List[BoxTuple] = []
                    for b in res.boxes.xyxy.cpu().numpy():
                        x1n = max(0.0, float(b[0]) / w)
                        y1n = max(0.0, float(b[1]) / h)
                        x2n = min(1.0, float(b[2]) / w)
                        y2n = min(1.0, float(b[3]) / h)
                        bt = (target_cid, x1n, y1n, x2n, y2n)
                        if 0.03 <= _box_area(bt) <= 0.90:
                            cand.append(bt)
                    cand = _merge_same_class_boxes(cand)
                    if 1 <= len(cand) <= 4 and sum(_box_area(x) for x in cand) >= min_total_area:
                        boxes = cand
                        break
            if boxes:
                kept += 1
                records.append({"src": f"tb_{sub}", "img": ip, "split": _deterministic_split(f"tb_{sub}_{ip.stem}"), "boxes": boxes})
        print(f"TrashBox {sub:28s}: kept {kept}/{len(imgs)}")
    return records


def collect_jadavpur_clean() -> List[dict]:
    jad_names = [
        "Match_Box", "aluminium_foil", "cigarette_packet", "cloth", "cotton", "glass",
        "glass_bottle", "medicine_wrapper", "metal", "newspaper", "nylon", "paper",
        "paper_cardboard", "paper_cup", "plastic", "plastic carry", "plastic_bottle",
        "plastic_container", "plastic_sack", "rubber", "thermocol",
    ]
    jad_map = {
        "Match_Box": 1, "cigarette_packet": 1, "newspaper": 1, "paper": 1, "paper_cardboard": 1, "paper_cup": 1,
        "plastic": 2, "plastic_bottle": 2, "plastic_container": 2, "thermocol": 2,
        "aluminium_foil": 3, "metal": 3,
        "glass": 4, "glass_bottle": 4,
        "medicine_wrapper": 6,
    }
    sp_map = {"train": "train", "valid": "val", "test": "test"}
    candidates = []
    for sp_in, sp_out in sp_map.items():
        lbl_dir = ROOT / "data" / "processed" / sp_in / "labels"
        img_dir = ROOT / "data" / "processed" / sp_in / "images"
        for lp in sorted(lbl_dir.glob("*.txt")):
            ip = img_dir / f"{lp.stem}.jpg"
            if not ip.exists():
                continue
            lines = [ln.split() for ln in lp.read_text(encoding="utf-8", errors="ignore").splitlines() if len(ln.split()) >= 5]
            names = [jad_names[int(p[0])] for p in lines]
            if not names or not all(n in jad_map for n in names):
                continue
            boxes: List[BoxTuple] = []
            for p, nm in zip(lines, names):
                x1, y1, x2, y2 = _xywh_to_xyxy_norm(float(p[1]), float(p[2]), float(p[3]), float(p[4]))
                b = (jad_map[nm], x1, y1, x2, y2)
                if 0.015 <= _box_area(b) <= 0.92:
                    boxes.append(b)
            if boxes:
                # Prioritize rare/high-value items (medicine_wrapper, glass_bottle, plastic_bottle)
                has_priority = any(n in ("medicine_wrapper", "glass_bottle", "plastic_bottle", "aluminium_foil") for n in names)
                candidates.append((has_priority, {"src": "jadav_clean", "img": ip, "split": sp_out, "boxes": _merge_same_class_boxes(boxes)}))

    rng = random.Random(42)
    prio = [r for p, r in candidates if p]
    other = [r for p, r in candidates if not p]
    rng.shuffle(other)
    return prio + other[:350]


def balance_train_records(records: List[dict]) -> List[dict]:
    """Balances positive classes (capping dominant classes and lightly oversampling rare ones) + keeps COCO negatives."""
    rng = random.Random(42)
    pos = [r for r in records if r["boxes"]]
    neg = [r for r in records if not r["boxes"]]
    rng.shuffle(pos)

    cap_per_cls = {0: 1500, 1: 1500, 2: 1600, 3: 1500, 4: 1500, 5: 1500, 6: 1200, 7: 1200, 8: 1200}
    cls_counts = Counter()
    kept_pos: List[dict] = []

    # Prioritize MRS + COCO + TrashBox before Jadavpur/Keremberke overflow by sorting source priority
    src_rank = {"coco_pos": 0, "mrs": 1, "jadav_clean": 2, "kb": 3}
    pos.sort(key=lambda r: src_rank.get(r["src"], 2))
    # Shuffle within each rank cleanly
    by_rank = defaultdict(list)
    for r in pos:
        by_rank[src_rank.get(r["src"], 2)].append(r)
    ordered_pos: List[dict] = []
    for k in sorted(by_rank.keys()):
        rng.shuffle(by_rank[k])
        ordered_pos.extend(by_rank[k])

    for r in ordered_pos:
        cids = {b[0] for b in r["boxes"]}
        if all(cls_counts[c] >= cap_per_cls[c] for c in cids):
            continue
        kept_pos.append(r)
        for c in cids:
            cls_counts[c] += 1

    # Oversample rare classes (< 700 train images) up to 3x in train manifest only
    extras: List[dict] = []
    for cid in range(len(UNIFIED_CLASSES)):
        if cls_counts[cid] < 700:
            pool = [r for r in kept_pos if any(b[0] == cid for b in r["boxes"])]
            if pool:
                need = min(len(pool) * 2, 700 - cls_counts[cid])
                for k in range(need):
                    extras.append(pool[k % len(pool)])
                cls_counts[cid] += need

    rng.shuffle(neg)
    kept_neg = neg[: min(len(neg), int(0.12 * (len(kept_pos) + len(extras))))]
    return kept_pos + extras + kept_neg


def _export_one(args: Tuple[int, dict, Path]) -> Tuple[str, Path, bool]:
    idx, rec, out_root = args
    sp = rec["split"]
    img_out = out_root / sp / "images" / f"{rec['src'].replace('/', '_')}_{idx:06d}.jpg"
    lbl_out = out_root / sp / "labels" / f"{rec['src'].replace('/', '_')}_{idx:06d}.txt"

    im = cv2.imread(str(rec["img"]))
    if im is None:
        return sp, img_out, False
    h, w = im.shape[:2]
    max_side = max(h, w)
    if max_side > 800:
        scale = 800.0 / max_side
        im = cv2.resize(im, (max(1, int(round(w * scale))), max(1, int(round(h * scale)))), interpolation=cv2.INTER_AREA)

    cv2.imwrite(str(img_out), im, [cv2.IMWRITE_JPEG_QUALITY, 92])
    lbl_lines = [_xyxy_to_yolo_line(b) for b in rec["boxes"]]
    lbl_out.write_text("\n".join(lbl_lines) + ("\n" if lbl_lines else ""), encoding="utf-8")
    return sp, img_out, True


def build_unified_dataset():
    out_root = ROOT / "data" / "unified_v2"
    if out_root.exists():
        shutil.rmtree(out_root)
    for sp in ("train", "val", "test"):
        (out_root / sp / "images").mkdir(parents=True, exist_ok=True)
        (out_root / sp / "labels").mkdir(parents=True, exist_ok=True)

    print("Collecting MRS...")
    mrs_recs = collect_mrs()
    print("Collecting Keremberke...")
    kb_recs = collect_keremberke()
    print("Collecting COCO...")
    coco_recs = collect_coco()
    print("Collecting TrashBox...")
    tb_recs = collect_trashbox()
    print("Collecting Jadavpur clean subset...")
    jad_recs = collect_jadavpur_clean()

    all_recs = mrs_recs + kb_recs + coco_recs + tb_recs + jad_recs
    by_split = defaultdict(list)
    for r in all_recs:
        by_split[r["split"]].append(r)

    train_recs = balance_train_records(by_split["train"])
    val_recs = by_split["val"]
    test_recs = by_split["test"]

    # Deduplicate oversampled train manifest paths cleanly on export while preserving train manifest repeats
    unique_recs: List[dict] = []
    seen_ids = set()
    rec_to_idx: Dict[int, int] = {}
    for r in val_recs + test_recs + train_recs:
        key = id(r)
        if key not in seen_ids:
            seen_ids.add(key)
            rec_to_idx[key] = len(unique_recs)
            unique_recs.append(r)

    tasks = [(rec_to_idx[id(r)], r, out_root) for r in unique_recs]
    exported_paths: Dict[int, Path] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for idx, (sp, img_out, ok) in zip([t[0] for t in tasks], pool.map(_export_one, tasks)):
            if ok:
                exported_paths[idx] = img_out

    # Write train_list.txt (including oversampled lines) + val/test manifests
    for sp, subset in (("train", train_recs), ("val", val_recs), ("test", test_recs)):
        lines = []
        cls_img_cnt = Counter()
        neg_cnt = 0
        for r in subset:
            p = exported_paths.get(rec_to_idx[id(r)])
            if p is None:
                continue
            lines.append(p.resolve().as_posix())
            if not r["boxes"]:
                neg_cnt += 1
            else:
                for c in {b[0] for b in r["boxes"]}:
                    cls_img_cnt[UNIFIED_CLASSES[c]] += 1
        random.Random(42).shuffle(lines)
        (out_root / f"{sp}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Split {sp:5s}: total_entries={len(lines)}, negs={neg_cnt}, per_cls={dict(sorted(cls_img_cnt.items()))}")

    data_yaml = {
        "path": out_root.resolve().as_posix(),
        "train": "train.txt",
        "val": "val.txt",
        "test": "test.txt",
        "nc": len(UNIFIED_CLASSES),
        "names": UNIFIED_CLASSES,
    }
    (out_root / "data.yaml").write_text(yaml.safe_dump(data_yaml, sort_keys=False), encoding="utf-8")
    print("Unified dataset ready at:", out_root / "data.yaml")


if __name__ == "__main__":
    build_unified_dataset()
