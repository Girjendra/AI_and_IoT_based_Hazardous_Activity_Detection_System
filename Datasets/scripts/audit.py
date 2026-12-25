from pathlib import Path

dataset = Path(__file__).parent

class_names = {
    0: "Person",
    1: "No Helmet",
    2: "No Vest",
    3: "Fire",
    4: "Smoke",
    5: "Worker Fall"
}

valid_extensions = {
    ".jpg",
    ".jpeg",
    ".png",
    ".bmp",
    ".webp"
}


def audit_split(split):

    images_dir = dataset / split / "images"
    labels_dir = dataset / split / "labels"

    print("\n" + "=" * 60)
    print(f"{split.upper()} DATASET")
    print("=" * 60)

    if not images_dir.exists():
        print(f"ERROR: Images folder not found: {images_dir}")
        return

    if not labels_dir.exists():
        print(f"ERROR: Labels folder not found: {labels_dir}")
        return

    # --------------------------------------------------------
    # Find images
    # --------------------------------------------------------

    image_files = [
        p for p in images_dir.iterdir()
        if p.is_file()
        and p.suffix.lower() in valid_extensions
    ]

    # --------------------------------------------------------
    # Find labels
    # --------------------------------------------------------

    label_files = list(labels_dir.glob("*.txt"))

    image_stems = {p.stem for p in image_files}
    label_stems = {p.stem for p in label_files}

    # --------------------------------------------------------
    # Missing files
    # --------------------------------------------------------

    missing_labels = image_stems - label_stems
    missing_images = label_stems - image_stems

    # --------------------------------------------------------
    # Annotation checks
    # --------------------------------------------------------

    total_annotations = 0
    empty_labels = 0
    invalid_annotations = 0
    unavailable_files = 0

    for label_file in label_files:

        if not label_file.exists():
            unavailable_files += 1
            continue

        has_annotation = False

        try:

            with open(
                label_file,
                "r",
                encoding="utf-8"
            ) as f:

                for line in f:

                    line = line.strip()

                    if not line:
                        continue

                    parts = line.split()

                    # YOLO format:
                    # class x_center y_center width height

                    if len(parts) != 5:
                        invalid_annotations += 1
                        continue

                    try:

                        class_id = int(parts[0])
                        x = float(parts[1])
                        y = float(parts[2])
                        w = float(parts[3])
                        h = float(parts[4])

                    except ValueError:
                        invalid_annotations += 1
                        continue

                    # Check class ID

                    if class_id not in class_names:
                        invalid_annotations += 1
                        continue

                    # Check bounding box values

                    if not (
                        0 <= x <= 1
                        and 0 <= y <= 1
                        and 0 < w <= 1
                        and 0 < h <= 1
                    ):
                        invalid_annotations += 1
                        continue

                    total_annotations += 1
                    has_annotation = True

        except FileNotFoundError:

            unavailable_files += 1
            continue

        # Empty label file

        if not has_annotation:
            empty_labels += 1

    # --------------------------------------------------------
    # Results
    # --------------------------------------------------------

    print(f"Images              : {len(image_files)}")
    print(f"Labels              : {len(label_files)}")
    print(f"Annotations         : {total_annotations}")
    print(f"Missing labels      : {len(missing_labels)}")
    print(f"Missing images      : {len(missing_images)}")
    print(f"Empty label files   : {empty_labels}")
    print(f"Invalid annotations : {invalid_annotations}")
    print(f"Unavailable files   : {unavailable_files}")


# ============================================================
# RUN AUDIT
# ============================================================

for split in ["train", "valid", "test"]:
    audit_split(split)


print("\n" + "=" * 60)
print("AUDIT COMPLETE")
print("=" * 60)