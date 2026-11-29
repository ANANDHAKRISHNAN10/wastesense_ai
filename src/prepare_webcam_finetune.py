import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
import yaml
from PIL import Image, ImageDraw
from ultralytics import YOLOE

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


def _extract_fg_cutout(
    img_bgr: np.ndarray,
    ye_model: YOLOE,
    crop_box: Optional[Tuple[int, int, int, int]] = None,
) -> Optional[Tuple[np.ndarray, np.ndarray]]:
    """Extracts a clean foreground (BGR crop, float32 alpha mask [0,1]) without border halo."""
    if crop_box is not None:
        h0, w0 = img_bgr.shape[:2]
        x1, y1, x2, y2 = crop_box
        pad = 6
        img_bgr = img_bgr[max(0, y1 - pad):min(h0, y2 + pad), max(0, x1 - pad):min(w0, x2 + pad)]

    fh, fw = img_bgr.shape[:2]
    if fh < 48 or fw < 48:
        return None

    res = ye_model.predict(img_bgr, conf=0.18, imgsz=640, verbose=False)[0]
    best_mask = None
    best_score = -1.0
    if res.masks is not None:
        for m_t in res.masks.data:
            m_np = cv2.resize(m_t.cpu().numpy(), (fw, fh), interpolation=cv2.INTER_LINEAR)
            bin_m = (m_np > 0.5).astype(np.uint8)
            ar = float(bin_m.mean())
            if ar < 0.05 or ar > 0.80:
                continue
            border = np.concatenate([bin_m[0, :], bin_m[-1, :], bin_m[:, 0], bin_m[:, -1]])
            border_touch = float(border.mean())
            if border_touch > 0.25:
                continue
            ch, cw = max(1, fh // 8), max(1, fw // 8)
            corners = np.concatenate([
                bin_m[:ch, :cw].ravel(), bin_m[:ch, -cw:].ravel(),
                bin_m[-ch:, :cw].ravel(), bin_m[-ch:, -cw:].ravel(),
            ])
            corner_fg = float(corners.mean())
            center_fg = float(bin_m[fh // 4: (3 * fh) // 4, fw // 4: (3 * fw) // 4].mean())
            if corner_fg > 0.22 or center_fg < 0.25 or center_fg <= corner_fg + 0.12:
                continue
            score = ar * (1.0 - border_touch) * center_fg
            if score > best_score:
                best_score = score
                best_mask = bin_m * 255

    if best_mask is None and crop_box is None:
        # Uniform studio border fallback
        m = max(3, min(fh, fw) // 16)
        border = np.concatenate([
            img_bgr[:m, :, :].reshape(-1, 3),
            img_bgr[-m:, :, :].reshape(-1, 3),
            img_bgr[:, :m, :].reshape(-1, 3),
            img_bgr[:, -m:, :].reshape(-1, 3),
        ], axis=0)
        med = np.median(border, axis=0).astype(np.float32)
        if float(np.percentile(np.linalg.norm(border.astype(np.float32) - med, axis=1), 85)) <= 20.0:
            diff = np.linalg.norm(img_bgr.astype(np.float32) - med, axis=2)
            cand = (diff > 28.0).astype(np.uint8) * 255
            k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
            cand = cv2.morphologyEx(cand, cv2.MORPH_OPEN, k)
            b_touch = float(np.concatenate([cand[0, :], cand[-1, :], cand[:, 0], cand[:, -1]]).mean() / 255.0)
            ar = float((cand > 127).mean())
            if 0.05 <= ar <= 0.78 and b_touch <= 0.25:
                best_mask = cand

    if best_mask is None:
        return None

    k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    m_er = cv2.erode(best_mask, k3, iterations=1)
    ys, xs = np.where(m_er > 127)
    if len(xs) < 120:
        return None
    rx1, ry1, rx2, ry2 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    if (rx2 - rx1) < 20 or (ry2 - ry1) < 20:
        return None
    crop = img_bgr[ry1:ry2, rx1:rx2]
    alpha = cv2.GaussianBlur(m_er[ry1:ry2, rx1:rx2], (5, 5), 0).astype(np.float32) / 255.0
    return crop, alpha


def _collect_indoor_coco_backgrounds() -> List[Path]:
    """Selects pure indoor COCO scenes with people or furniture (no animals/sports/vehicles)."""
    coco_lbl = ROOT / "data" / "external" / "coco" / "coco" / "labels" / "val2017"
    coco_img = ROOT / "data" / "external" / "coco" / "coco" / "images" / "val2017"
    indoor_furniture = {56, 57, 59, 60, 62}
    waste_like = {39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 63, 64, 65, 66, 67, 73, 76, 79}
    outdoor_ban = set(range(1, 39))
    bgs: List[Path] = []
    for lp in sorted(coco_lbl.glob("*.txt")):
        cids = {int(ln.split()[0]) for ln in lp.read_text().splitlines() if ln.strip()}
        if (cids & ({0} | indoor_furniture)) and not (cids & waste_like) and not (cids & outdoor_ban):
            ip = coco_img / f"{lp.stem}.jpg"
            if ip.exists():
                bgs.append(ip)
    return bgs


def _build_cutout_bank(ye_model: YOLOE) -> Dict[int, List[Tuple[np.ndarray, np.ndarray]]]:
    """Collects crisp per-class foreground cutouts from TrashNet, MRS, Keremberke, and TrashBox."""
    rng = random.Random(42)
    bank: Dict[int, List[Tuple[np.ndarray, np.ndarray]]] = defaultdict(list)

    # 1. TrashNet (clean plastic, paper, cardboard, metal, glass)
    tn_root = ROOT / "data" / "external" / "trashnet" / "dataset-resized"
    tn_map = {"paper": 1, "cardboard": 1, "plastic": 2, "metal": 3, "glass": 4}
    for folder_name, cid in tn_map.items():
        imgs = sorted((tn_root / folder_name).glob("*.jpg"))
        rng.shuffle(imgs)
        for ip in imgs[:90]:
            bgr = cv2.imread(str(ip))
            if bgr is not None:
                cut = _extract_fg_cutout(bgr, ye_model)
                if cut is not None:
                    bank[cid].append(cut)

    # 2. MRS / Unified_v2 train items for biodegradable(0), e_waste(5), hazardous(6), sanitary(7), cloth(8)
    u2_lbl = ROOT / "data" / "unified_v2" / "train" / "labels"
    u2_img = ROOT / "data" / "unified_v2" / "train" / "images"
    pools: Dict[int, List[Tuple[Path, Tuple[int, int, int, int]]]] = defaultdict(list)
    for lp in sorted(u2_lbl.glob("*.txt")):
        lines = [ln.split() for ln in lp.read_text().splitlines() if len(ln.split()) >= 5]
        if len(lines) != 1:
            continue
        cid = int(lines[0][0])
        if cid not in (0, 5, 6, 7, 8):
            continue
        ip = u2_img / f"{lp.stem}.jpg"
        if not ip.exists():
            continue
        im = cv2.imread(str(ip))
        if im is None:
            continue
        h, w = im.shape[:2]
        xc, yc, bw, bh = map(float, lines[0][1:5])
        box = (int((xc - bw / 2) * w), int((yc - bh / 2) * h), int((xc + bw / 2) * w), int((yc + bh / 2) * h))
        pools[cid].append((ip, box))

    for cid, items in pools.items():
        rng.shuffle(items)
        for ip, box in items[:120]:
            if len(bank[cid]) >= 65:
                break
            bgr = cv2.imread(str(ip))
            if bgr is not None:
                cut = _extract_fg_cutout(bgr, ye_model, crop_box=box)
                if cut is not None:
                    bank[cid].append(cut)

    print("Cutout bank counts:", {UNIFIED_CLASSES[k]: len(v) for k, v in sorted(bank.items())})
    return bank


def build_stage2_webcam_dataset():
    rng = random.Random(42)
    u2 = ROOT / "data" / "unified_v2"
    u3 = ROOT / "data" / "unified_v3"
    if u3.exists():
        shutil.rmtree(u3)
    for sp in ("train", "val", "test"):
        (u3 / sp / "images").mkdir(parents=True, exist_ok=True)
        (u3 / sp / "labels").mkdir(parents=True, exist_ok=True)

    # 1. Start from existing unified_v2 train/val/test, trimming excess empty coco_neg in train (keep 450 instead of 1188)
    kept_train_lines: List[str] = []
    u2_train_lines = (u2 / "train.txt").read_text(encoding="utf-8").splitlines()
    neg_lines = [ln for ln in u2_train_lines if ln.strip() and "coco_neg_" in Path(ln).name]
    pos_lines = [ln for ln in u2_train_lines if ln.strip() and "coco_neg_" not in Path(ln).name]
    rng.shuffle(neg_lines)
    kept_train_lines.extend(pos_lines)
    kept_train_lines.extend(neg_lines[:450])

    # 2. Synthesize indoor handheld/person-scene composites across ALL 9 classes + clean TrashNet studio samples
    ye_model = YOLOE(str(ROOT / "yoloe-11s-seg-pf.pt"))
    indoor_bgs = _collect_indoor_coco_backgrounds()
    print("Pure indoor COCO person+furniture backgrounds:", len(indoor_bgs))
    cutouts = _build_cutout_bank(ye_model)

    preview_dir = ROOT / "data" / "external" / "samples" / "v3_comp_grid"
    preview_dir.mkdir(parents=True, exist_ok=True)
    saved_preview = set()

    comp_train_lines: List[str] = []
    comp_val_lines: List[str] = []

    comp_idx = 0
    for cid in range(len(UNIFIED_CLASSES)):
        pool = cutouts.get(cid, [])
        if not pool:
            continue
        # Generate ~180 train + ~20 val indoor composited scenes per class (~1800 total!)
        for j in range(200):
            fg_bgr, alpha = pool[j % len(pool)]
            bg_path = indoor_bgs[(cid * 211 + j) % len(indoor_bgs)]
            bg = cv2.imread(str(bg_path))
            if bg is None:
                continue
            bh, bw = bg.shape[:2]

            # Realistic webcam scale (0.22..0.52 of frame height)
            fh, fw = fg_bgr.shape[:2]
            scale_h = rng.uniform(0.22, 0.52) * bh
            sc = scale_h / max(1, fh)
            nw = min(int(bw * 0.62), max(36, int(fw * sc)))
            nh = min(int(bh * 0.65), max(36, int(fh * sc)))
            fg_r = cv2.resize(fg_bgr, (nw, nh), interpolation=cv2.INTER_AREA).astype(np.float32)
            # Lighting/exposure jitter to match indoor & backlit webcams
            fg_r = np.clip(fg_r * rng.uniform(0.78, 1.25) + rng.uniform(-12, 18), 0, 255)
            al_r = cv2.resize(alpha, (nw, nh), interpolation=cv2.INTER_AREA)[:, :, None]

            max_x = max(0, bw - nw)
            max_y = max(0, bh - nh)
            # Bias placement toward center/upper-center webcam scanning zone
            px = int(rng.uniform(0.12, 0.88) * max_x) if max_x > 0 else 0
            py = int(rng.uniform(0.05, 0.78) * max_y) if max_y > 0 else 0

            roi = bg[py:py + nh, px:px + nw].astype(np.float32)
            bg[py:py + nh, px:px + nw] = (al_r * fg_r + (1.0 - al_r) * roi).astype(np.uint8)

            sp = "val" if j >= 180 else "train"
            out_img = u3 / sp / "images" / f"comp_{UNIFIED_CLASSES[cid]}_{comp_idx:05d}.jpg"
            out_lbl = u3 / sp / "labels" / f"comp_{UNIFIED_CLASSES[cid]}_{comp_idx:05d}.txt"
            comp_idx += 1

            cv2.imwrite(str(out_img), bg, [cv2.IMWRITE_JPEG_QUALITY, 92])
            xc = (px + nw / 2.0) / bw
            yc = (py + nh / 2.0) / bh
            wn = nw / bw
            hn = nh / bh
            out_lbl.write_text(f"{cid} {xc:.6f} {yc:.6f} {wn:.6f} {hn:.6f}\n", encoding="utf-8")

            p_str = out_img.resolve().as_posix()
            if sp == "val":
                comp_val_lines.append(p_str)
            else:
                comp_train_lines.append(p_str)

            if cid not in saved_preview:
                saved_preview.add(cid)
                vis = Image.fromarray(cv2.cvtColor(bg, cv2.COLOR_BGR2RGB))
                draw = ImageDraw.Draw(vis)
                draw.rectangle([px, py, px + nw, py + nh], outline="lime", width=3)
                draw.text((px + 4, max(0, py + 4)), UNIFIED_CLASSES[cid], fill="yellow")
                vis.save(preview_dir / f"{cid}_{UNIFIED_CLASSES[cid]}.jpg")

    train_manifest = kept_train_lines + comp_train_lines
    rng.shuffle(train_manifest)
    val_manifest = (u2 / "val.txt").read_text(encoding="utf-8").splitlines() + comp_val_lines
    test_manifest = (u2 / "test.txt").read_text(encoding="utf-8").splitlines()

    (u3 / "train.txt").write_text("\n".join(train_manifest) + "\n", encoding="utf-8")
    (u3 / "val.txt").write_text("\n".join(val_manifest) + "\n", encoding="utf-8")
    (u3 / "test.txt").write_text("\n".join(test_manifest) + "\n", encoding="utf-8")

    data_yaml = {
        "path": u3.resolve().as_posix(),
        "train": "train.txt",
        "val": "val.txt",
        "test": "test.txt",
        "nc": len(UNIFIED_CLASSES),
        "names": UNIFIED_CLASSES,
    }
    (u3 / "data.yaml").write_text(yaml.safe_dump(data_yaml, sort_keys=False), encoding="utf-8")
    print(f"Stage 2 dataset ready -> train={len(train_manifest)} (composites={len(comp_train_lines)}), val={len(val_manifest)}, test={len(test_manifest)}")


if __name__ == "__main__":
    build_stage2_webcam_dataset()
