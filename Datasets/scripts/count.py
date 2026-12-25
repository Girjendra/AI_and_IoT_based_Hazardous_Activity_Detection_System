from pathlib import Path
from collections import Counter

# Final dataset = folder where this script is located
dataset = Path(__file__).parent

class_names = {
    0: "Person",
    1: "No Helmet",
    2: "No Vest",
    3: "Fire",
    4: "Smoke",
    5: "Worker Fall"
}

for split in ["train", "valid", "test"]:

    labels_dir = dataset / split / "labels"

    counter = Counter()
    images_with_class = Counter()
    total_annotations = 0

    if not labels_dir.exists():
        print(f"\nWARNING: {labels_dir} not found!")
        continue

    label_files = list(labels_dir.glob("*.txt"))

    for label_file in label_files:

        if not label_file.exists():
            continue

        classes_in_image = set()

        try:
            with open(label_file, "r", encoding="utf-8") as f:

                for line in f:

                    line = line.strip()

                    if not line:
                        continue

                    parts = line.split()

                    if len(parts) != 5:
                        continue

                    try:
                        class_id = int(parts[0])
                    except ValueError:
                        continue

                    if class_id not in class_names:
                        continue

                    counter[class_id] += 1
                    total_annotations += 1
                    classes_in_image.add(class_id)

        except FileNotFoundError:
            continue

        # Count image once for each class
        for class_id in classes_in_image:
            images_with_class[class_id] += 1

    print("\n" + "=" * 60)
    print(f"{split.upper()} DATASET")
    print("=" * 60)

    print(f"Total label files: {len(label_files)}")
    print()

    print(
        f"{'Class':<20} "
        f"{'Annotations':<15} "
        f"{'Images':<15}"
    )

    print("-" * 55)

    for class_id, name in class_names.items():

        print(
            f"{name:<20} "
            f"{counter[class_id]:<15} "
            f"{images_with_class[class_id]:<15}"
        )

    print("-" * 55)
    print(f"Total annotations: {total_annotations}")