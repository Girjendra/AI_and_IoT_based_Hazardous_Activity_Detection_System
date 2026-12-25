from pathlib import Path
import random
from PIL import Image, ImageDraw, ImageFont
import yaml


# ============================================================
# CONFIGURATION
# ============================================================

DATASET = Path(".")

SAMPLES_PER_SPLIT = {
    "train": 100,
    "valid": 50,
    "test": 50
}

OUTPUT_DIR = Path("visual_check")

IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".bmp", ".webp"
}


# ============================================================
# LOAD CLASS NAMES
# ============================================================

with open(DATASET / "data.yaml", "r", encoding="utf-8") as f:
    data = yaml.safe_load(f)

names = data["names"]

if isinstance(names, list):
    class_names = {
        i: name for i, name in enumerate(names)
    }
else:
    class_names = {
        int(k): v for k, v in names.items()
    }


# ============================================================
# CREATE OUTPUT FOLDERS
# ============================================================

for split in SAMPLES_PER_SPLIT:
    (OUTPUT_DIR / split).mkdir(
        parents=True,
        exist_ok=True
    )


# ============================================================
# GET IMAGE FILES
# ============================================================

def get_images(folder):

    return [
        p for p in folder.iterdir()
        if p.is_file()
        and p.suffix.lower() in IMAGE_EXTENSIONS
    ]


# ============================================================
# DRAW YOLO BOXES
# ============================================================

def draw_annotations(image_path, label_path):

    image = Image.open(image_path).convert("RGB")

    draw = ImageDraw.Draw(image)

    img_width, img_height = image.size

    if not label_path.exists():
        return image

    with open(label_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    for line in lines:

        values = line.strip().split()

        if len(values) != 5:
            continue

        class_id = int(values[0])

        x_center = float(values[1])
        y_center = float(values[2])
        width = float(values[3])
        height = float(values[4])

        # Convert YOLO normalized coordinates
        # to pixel coordinates

        x_center *= img_width
        y_center *= img_height

        width *= img_width
        height *= img_height

        x1 = int(x_center - width / 2)
        y1 = int(y_center - height / 2)

        x2 = int(x_center + width / 2)
        y2 = int(y_center + height / 2)

        # Keep coordinates inside image
        x1 = max(0, x1)
        y1 = max(0, y1)
        x2 = min(img_width - 1, x2)
        y2 = min(img_height - 1, y2)

        class_name = class_names.get(
            class_id,
            f"Unknown_{class_id}"
        )

        # Draw bounding box
        draw.rectangle(
            [x1, y1, x2, y2],
            outline="red",
            width=3
        )

        # Draw label
        text = f"{class_id}: {class_name}"

        draw.rectangle(
            [
                x1,
                max(0, y1 - 22),
                x1 + max(100, len(text) * 8),
                y1
            ],
            fill="red"
        )

        draw.text(
            (x1 + 3, max(0, y1 - 20)),
            text,
            fill="white"
        )

    return image


# ============================================================
# PROCESS DATASET
# ============================================================

for split, sample_count in SAMPLES_PER_SPLIT.items():

    print("\n" + "=" * 60)
    print(f"PROCESSING {split.upper()}")
    print("=" * 60)

    image_dir = DATASET / split / "images"
    label_dir = DATASET / split / "labels"

    images = get_images(image_dir)

    if not images:
        print("No images found.")
        continue

    sample_count = min(
        sample_count,
        len(images)
    )

    selected_images = random.sample(
        images,
        sample_count
    )

    print(f"Total images : {len(images)}")
    print(f"Selected     : {sample_count}")

    for index, image_path in enumerate(
        selected_images,
        start=1
    ):

        label_path = (
            label_dir /
            f"{image_path.stem}.txt"
        )

        annotated = draw_annotations(
            image_path,
            label_path
        )

        output_path = (
            OUTPUT_DIR /
            split /
            f"{index:04d}_{image_path.name}"
        )

        annotated.save(output_path)

    print(
        f"Saved to: {OUTPUT_DIR / split}"
    )


# ============================================================
# COMPLETE
# ============================================================

print("\n" + "=" * 60)
print("VISUAL CHECK DATA GENERATED")
print("=" * 60)

print("""
Open the visual_check folder and inspect the images.

Check:
1. Does every box surround the correct object?
2. Is the class name correct?
3. Does the box fit the object?
4. Are important objects missing boxes?
5. Are there boxes on the wrong objects?
""")