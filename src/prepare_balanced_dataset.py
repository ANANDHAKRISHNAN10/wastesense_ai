from collections import Counter
from pathlib import Path
import random
import shutil
import yaml

ROOT = Path(__file__).resolve().parent.parent
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
COCO_WASTE_LIKE_IDS = {
    24, 26, 28,  # backpack, handbag, suitcase
    39, 40, 41, 42, 43, 44, 45,  # bottle, wine glass, cup, cutlery, bowl
    46, 47, 48, 49, 50, 51, 52, 53, 54, 55,  # food items
    67, 73, 79,  # cell phone, book, toothbrush
}


def extract_coco128_negatives(
    coco_dir: str | Path = "datasets/coco128",
    neg_dir: str | Path = "data/negatives",
) -> list[Path]:
    """Extracts clean non-waste images from coco128 as empty-label negative samples."""
    coco_path = Path(coco_dir)
    if not coco_path.is_absolute():
        coco_path = ROOT / coco_path
    neg_path = Path(neg_dir)
    if not neg_path.is_absolute():
        neg_path = ROOT / neg_path

    img_out = neg_path / "images"
    lbl_out = neg_path / "labels"
    img_out.mkdir(parents=True, exist_ok=True)
    lbl_out.mkdir(parents=True, exist_ok=True)

    coco_imgs = coco_path / "images" / "train2017"
    coco_lbls = coco_path / "labels" / "train2017"
    if coco_imgs.exists() and coco_lbls.exists():
        for lbl_file in coco_lbls.glob("*.txt"):
            cls_ids = {
                int(line.split()[0])
                for line in lbl_file.read_text(encoding="utf-8").splitlines()
                if line.strip()
            }
            if cls_ids & COCO_WASTE_LIKE_IDS:
                continue
            for ext in IMAGE_EXTS:
                src_img = coco_imgs / f"{lbl_file.stem}{ext}"
                if src_img.exists():
                    shutil.copy2(src_img, img_out / src_img.name)
                    (lbl_out / f"{src_img.stem}.txt").write_text("", encoding="utf-8")
                    break

    return sorted(p for p in img_out.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS)


def build_balanced_train_manifest(
    processed_dir: str | Path = "data/processed",
    target_per_class: int = 280,
    max_repeat: int = 5,
    max_only_plastic_carry: int = 600,
    neg_repeat: int = 5,
    seed: int = 42,
) -> Path:
    """Generates a class-balanced training manifest with negative samples without duplicating source images."""
    base = Path(processed_dir)
    if not base.is_absolute():
        base = ROOT / base

    data_yaml_path = base / "data.yaml"
    data_cfg = yaml.safe_load(data_yaml_path.read_text(encoding="utf-8"))
    names = data_cfg["names"]
    if isinstance(names, dict):
        names_list = [names[i] for i in sorted(names.keys())]
    else:
        names_list = list(names)

    img_dir = base / "train" / "images"
    lbl_dir = base / "train" / "labels"
    images = sorted(p for p in img_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS)

    pc_id = names_list.index("plastic carry") if "plastic carry" in names_list else -1
    cls_img_cnt: Counter[int] = Counter()
    records: list[tuple[Path, set[int]]] = []

    for img_path in images:
        lbl_path = lbl_dir / f"{img_path.stem}.txt"
        classes: set[int] = set()
        if lbl_path.exists():
            for line in lbl_path.read_text(encoding="utf-8").splitlines():
                parts = line.split()
                if len(parts) >= 5:
                    classes.add(int(parts[0]))
        for c in classes:
            cls_img_cnt[c] += 1
        records.append((img_path, classes))

    rng = random.Random(seed)
    only_pc_records = [rec for rec in records if rec[1] == {pc_id}]
    other_records = [rec for rec in records if rec[1] != {pc_id}]
    if len(only_pc_records) > max_only_plastic_carry:
        only_pc_records = rng.sample(only_pc_records, max_only_plastic_carry)

    manifest_lines: list[str] = []
    for img_path, classes in other_records + only_pc_records:
        if not classes:
            repeat = 2
        elif classes == {pc_id}:
            repeat = 1
        else:
            repeat = max(
                1,
                min(
                    max_repeat,
                    max(round(target_per_class / max(1, cls_img_cnt[c])) for c in classes),
                ),
            )
        rel_path = f"./train/images/{img_path.name}"
        manifest_lines.extend([rel_path] * repeat)

    neg_imgs = extract_coco128_negatives()
    for neg_img in neg_imgs:
        rel_neg = f"../negatives/images/{neg_img.name}"
        manifest_lines.extend([rel_neg] * neg_repeat)

    rng.shuffle(manifest_lines)
    manifest_path = base / "train_balanced.txt"
    manifest_path.write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")

    balanced_yaml = {
        "path": str(base.resolve()),
        "train": "train_balanced.txt",
        "val": "valid/images",
        "test": "test/images",
        "nc": len(names_list),
        "names": names_list,
    }
    balanced_yaml_path = base / "data_balanced.yaml"
    balanced_yaml_path.write_text(yaml.safe_dump(balanced_yaml, sort_keys=False), encoding="utf-8")
    print(
        f"Balanced train manifest written: {len(manifest_lines)} entries "
        f"(including {len(neg_imgs) * neg_repeat} negative entries) -> {balanced_yaml_path}"
    )
    return balanced_yaml_path


if __name__ == "__main__":
    build_balanced_train_manifest()
