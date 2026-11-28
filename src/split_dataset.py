import random
import shutil
from pathlib import Path

def split_dataset(
    raw_dir: str = "data/raw",
    out_dir: str = "data/processed",
    train_ratio: float = 0.70,
    val_ratio: float = 0.20,
    seed: int = 42,
):
    raw_img_dir = Path(raw_dir) / "images"
    raw_lbl_dir = Path(raw_dir) / "labels"
    image_exts = {".jpg", ".jpeg", ".png", ".webp"}

    images = [p for p in raw_img_dir.iterdir() if p.suffix.lower() in image_exts]
    random.Random(seed).shuffle(images)

    n_total = len(images)
    n_train = int(n_total * train_ratio)
    n_val = int(n_total * val_ratio)

    splits = {
        "train": images[:n_train],
        "val": images[n_train : n_train + n_val],
        "test": images[n_train + n_val :],
    }

    for split_name, files in splits.items():
        img_dest = Path(out_dir) / "images" / split_name
        lbl_dest = Path(out_dir) / "labels" / split_name
        img_dest.mkdir(parents=True, exist_ok=True)
        lbl_dest.mkdir(parents=True, exist_ok=True)

        for img_path in files:
            lbl_path = raw_lbl_dir / f"{img_path.stem}.txt"
            shutil.copy2(img_path, img_dest / img_path.name)
            if lbl_path.exists():
                shutil.copy2(lbl_path, lbl_dest / lbl_path.name)

    print(f"Dataset split complete: train={len(splits['train'])}, val={len(splits['val'])}, test={len(splits['test'])}")

if __name__ == "__main__":
    split_dataset()
    