from pathlib import Path
from collections import Counter
import hashlib
import yaml
from PIL import Image


# ============================================================
# CONFIGURATION
# ============================================================

DATASET = Path(".")
SPLITS = ["train", "valid", "test"]

IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".bmp", ".webp"
}


# ============================================================
# FUNCTIONS
# ============================================================

def get_images(folder):
    if not folder.exists():
        return []

    return [
        p for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    ]


def get_labels(folder):
    if not folder.exists():
        return []

    return [
        p for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() == ".txt"
    ]


def image_hash(path):
    """Create hash of image file for duplicate detection."""
    h = hashlib.md5()

    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)

    return h.hexdigest()


# ============================================================
# LOAD DATA.YAML
# ============================================================

print("=" * 75)
print("AI IoT INDUSTRIAL SAFETY SYSTEM")
print("FINAL DATASET VERIFICATION")
print("=" * 75)

yaml_file = DATASET / "data.yaml"

if yaml_file.exists():

    with open(yaml_file, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    class_names = data.get("names", {})

    if isinstance(class_names, list):
        class_names = {
            i: name for i, name in enumerate(class_names)
        }

    print("\nCLASSES FROM data.yaml")
    print("-" * 75)

    for class_id, class_name in class_names.items():
        print(f"{class_id}: {class_name}")

    NUM_CLASSES = len(class_names)

else:

    print("\nWARNING: data.yaml not found.")
    class_names = {}
    NUM_CLASSES = None


# ============================================================
# STORAGE
# ============================================================

total_images = 0
total_annotations = 0

all_class_counts = Counter()
split_class_counts = {}

missing_labels = []
empty_labels = []
invalid_labels = []
missing_images = []
corrupt_images = []

hashes = {
    "train": {},
    "valid": {},
    "test": {}
}


# ============================================================
# CHECK EACH SPLIT
# ============================================================

for split in SPLITS:

    print("\n" + "=" * 75)
    print(f"{split.upper()} DATASET")
    print("=" * 75)

    image_dir = DATASET / split / "images"
    label_dir = DATASET / split / "labels"

    if not image_dir.exists():
        print(f"ERROR: {image_dir} does not exist.")
        continue

    if not label_dir.exists():
        print(f"ERROR: {label_dir} does not exist.")
        continue

    images = get_images(image_dir)
    labels = get_labels(label_dir)

    print(f"Images : {len(images)}")
    print(f"Labels : {len(labels)}")

    total_images += len(images)

    split_class_counts[split] = Counter()

    # --------------------------------------------------------
    # Check every image
    # --------------------------------------------------------

    for image in images:

        # Check whether image can be opened
        try:
            with Image.open(image) as img:
                img.verify()

        except Exception as e:

            corrupt_images.append(
                f"{split}: {image.name} -> {e}"
            )

        # Corresponding label
        label = label_dir / f"{image.stem}.txt"

        if not label.exists():

            missing_labels.append(
                f"{split}: {image.name}"
            )

            continue

        # Empty label
        if label.stat().st_size == 0:

            empty_labels.append(
                f"{split}: {label.name}"
            )

            continue

        # ----------------------------------------------------
        # Read annotation
        # ----------------------------------------------------

        try:

            with open(label, "r", encoding="utf-8") as f:
                lines = f.readlines()

            for line_number, line in enumerate(lines, start=1):

                line = line.strip()

                if not line:
                    continue

                values = line.split()

                # YOLO format:
                # class_id x_center y_center width height

                if len(values) != 5:

                    invalid_labels.append(
                        f"{split}/{label.name} "
                        f"(line {line_number}): "
                        f"Expected 5 values, got {len(values)}"
                    )

                    continue

                try:

                    class_id = int(values[0])
                    x = float(values[1])
                    y = float(values[2])
                    width = float(values[3])
                    height = float(values[4])

                except ValueError:

                    invalid_labels.append(
                        f"{split}/{label.name} "
                        f"(line {line_number}): "
                        f"Non-numeric value"
                    )

                    continue

                # ------------------------------------------------
                # Check class ID
                # ------------------------------------------------

                if NUM_CLASSES is not None:

                    if class_id not in class_names:

                        invalid_labels.append(
                            f"{split}/{label.name} "
                            f"(line {line_number}): "
                            f"Invalid class ID {class_id}"
                        )

                elif class_id < 0:

                    invalid_labels.append(
                        f"{split}/{label.name} "
                        f"(line {line_number}): "
                        f"Negative class ID"
                    )

                # ------------------------------------------------
                # Check normalized coordinates
                # ------------------------------------------------

                if not (0 <= x <= 1):
                    invalid_labels.append(
                        f"{split}/{label.name} "
                        f"(line {line_number}): "
                        f"x_center={x}"
                    )

                if not (0 <= y <= 1):
                    invalid_labels.append(
                        f"{split}/{label.name} "
                        f"(line {line_number}): "
                        f"y_center={y}"
                    )

                if not (0 < width <= 1):
                    invalid_labels.append(
                        f"{split}/{label.name} "
                        f"(line {line_number}): "
                        f"width={width}"
                    )

                if not (0 < height <= 1):
                    invalid_labels.append(
                        f"{split}/{label.name} "
                        f"(line {line_number}): "
                        f"height={height}"
                    )

                # ------------------------------------------------
                # Check that bounding box stays inside image
                # ------------------------------------------------

                left = x - width / 2
                right = x + width / 2
                top = y - height / 2
                bottom = y + height / 2

                if left < 0 or right > 1 or top < 0 or bottom > 1:

                    invalid_labels.append(
                        f"{split}/{label.name} "
                        f"(line {line_number}): "
                        f"Bounding box extends outside image"
                    )

                # ------------------------------------------------
                # Count classes
                # ------------------------------------------------

                split_class_counts[split][class_id] += 1
                all_class_counts[class_id] += 1

                total_annotations += 1

        except Exception as e:

            invalid_labels.append(
                f"{split}/{label.name}: Could not read -> {e}"
            )

        # --------------------------------------------------------
        # Calculate image hash
        # --------------------------------------------------------

        try:

            file_hash = image_hash(image)
            hashes[split][file_hash] = image.name

        except Exception:
            pass

    # ------------------------------------------------------------
    # Find labels without corresponding images
    # ------------------------------------------------------------

    image_stems = {
        image.stem
        for image in images
    }

    for label in labels:

        if label.stem not in image_stems:

            missing_images.append(
                f"{split}: {label.name}"
            )


# ============================================================
# CLASS DISTRIBUTION
# ============================================================

print("\n" + "=" * 75)
print("CLASS DISTRIBUTION")
print("=" * 75)

if all_class_counts:

    for class_id in sorted(all_class_counts):

        class_name = class_names.get(
            class_id,
            "UNKNOWN"
        )

        print(
            f"Class {class_id:<3} "
            f"{str(class_name):<25} "
            f"{all_class_counts[class_id]:>8} annotations"
        )

else:

    print("No annotations found.")


# ============================================================
# SPLIT CLASS DISTRIBUTION
# ============================================================

print("\n" + "=" * 75)
print("CLASS DISTRIBUTION BY SPLIT")
print("=" * 75)

for split in SPLITS:

    print(f"\n{split.upper()}")

    counts = split_class_counts.get(
        split,
        Counter()
    )

    for class_id in sorted(all_class_counts):

        class_name = class_names.get(
            class_id,
            "UNKNOWN"
        )

        print(
            f"  {class_id:<3} "
            f"{str(class_name):<25} "
            f"{counts[class_id]:>8}"
        )


# ============================================================
# DUPLICATE / DATA LEAKAGE CHECK
# ============================================================

print("\n" + "=" * 75)
print("DUPLICATE / DATA LEAKAGE CHECK")
print("=" * 75)

train_hashes = set(hashes["train"])
valid_hashes = set(hashes["valid"])
test_hashes = set(hashes["test"])

train_valid = train_hashes & valid_hashes
train_test = train_hashes & test_hashes
valid_test = valid_hashes & test_hashes

print(f"Train ↔ Valid : {len(train_valid)} duplicates")
print(f"Train ↔ Test  : {len(train_test)} duplicates")
print(f"Valid ↔ Test  : {len(valid_test)} duplicates")


# ============================================================
# FINAL SUMMARY
# ============================================================

print("\n" + "=" * 75)
print("FINAL SUMMARY")
print("=" * 75)

print(f"Total images              : {total_images}")
print(f"Total annotations         : {total_annotations}")

print(f"Missing labels            : {len(missing_labels)}")
print(f"Empty labels              : {len(empty_labels)}")
print(f"Labels without images     : {len(missing_images)}")
print(f"Invalid annotations       : {len(invalid_labels)}")
print(f"Corrupt images            : {len(corrupt_images)}")

print(f"Train-Valid duplicates    : {len(train_valid)}")
print(f"Train-Test duplicates     : {len(train_test)}")
print(f"Valid-Test duplicates     : {len(valid_test)}")


# ============================================================
# SHOW EXAMPLES OF PROBLEMS
# ============================================================

def show_examples(title, items):

    if not items:
        return

    print("\n" + title)
    print("-" * 75)

    for item in items[:20]:
        print(item)

    if len(items) > 20:
        print(f"... and {len(items) - 20} more")


show_examples(
    "MISSING LABEL EXAMPLES",
    missing_labels
)

show_examples(
    "EMPTY LABEL EXAMPLES",
    empty_labels
)

show_examples(
    "LABELS WITHOUT IMAGES",
    missing_images
)

show_examples(
    "INVALID ANNOTATION EXAMPLES",
    invalid_labels
)

show_examples(
    "CORRUPT IMAGE EXAMPLES",
    corrupt_images
)


# ============================================================
# FINAL VERDICT
# ============================================================

print("\n" + "=" * 75)
print("VERIFICATION COMPLETE")
print("=" * 75)

if (
    len(missing_labels) == 0
    and len(empty_labels) == 0
    and len(missing_images) == 0
    and len(invalid_labels) == 0
    and len(corrupt_images) == 0
    and len(train_valid) == 0
    and len(train_test) == 0
    and len(valid_test) == 0
):

    print("RESULT: No structural problems detected. ✓")

else:

    print("RESULT: Potential dataset problems detected. ⚠")
    print("Review the details above before training.")