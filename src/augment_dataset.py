from pathlib import Path
import cv2
import albumentations as A

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def build_augmenter() -> A.Compose:
    return A.Compose(
        [
            A.RandomBrightnessContrast(brightness_limit=0.3, contrast_limit=0.3, p=0.7),
            A.Rotate(limit=35, border_mode=cv2.BORDER_CONSTANT, p=0.6),
            A.Perspective(scale=(0.03, 0.08), p=0.4),
            A.CoarseDropout(num_holes_range=(1, 4), hole_height_range=(16, 48), hole_width_range=(16, 48), p=0.4),
            A.MotionBlur(blur_limit=5, p=0.25),
        ],
        bbox_params=A.BboxParams(format="yolo", label_fields=["class_labels"], min_visibility=0.3),
    )


def _resolve_train_dirs(processed_dir: str) -> tuple[Path, Path]:
    base = Path(processed_dir)
    if (base / "train" / "images").exists():
        return base / "train" / "images", base / "train" / "labels"
    return base / "images" / "train", base / "labels" / "train"


def augment_training_split(processed_dir: str = "data/processed", copies_per_image: int = 2):
    img_dir, lbl_dir = _resolve_train_dirs(processed_dir)
    if not img_dir.exists() or not lbl_dir.exists():
        raise FileNotFoundError(f"Training split not found under '{processed_dir}'")

    transform = build_augmenter()
    original_images = [
        p for p in img_dir.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS and "_aug" not in p.stem
    ]

    for img_path in original_images:
        lbl_path = lbl_dir / f"{img_path.stem}.txt"
        if not lbl_path.exists():
            continue

        image = cv2.imread(str(img_path))
        if image is None:
            continue

        bboxes, class_labels = [], []
        for line in lbl_path.read_text(encoding="utf-8").strip().splitlines():
            parts = line.split()
            if len(parts) < 5:
                continue
            class_labels.append(int(parts[0]))
            bboxes.append([float(x) for x in parts[1:5]])

        if not bboxes:
            continue

        for i in range(copies_per_image):
            augmented = transform(image=image, bboxes=bboxes, class_labels=class_labels)
            if not augmented["bboxes"]:
                continue

            out_stem = f"{img_path.stem}_aug{i}"
            cv2.imwrite(str(img_dir / f"{out_stem}.jpg"), augmented["image"])
            lines = [
                f"{cls} {b[0]:.6f} {b[1]:.6f} {b[2]:.6f} {b[3]:.6f}"
                for cls, b in zip(augmented["class_labels"], augmented["bboxes"])
            ]
            (lbl_dir / f"{out_stem}.txt").write_text("\n".join(lines), encoding="utf-8")

    print("Offline training augmentation complete.")


if __name__ == "__main__":
    augment_training_split()
