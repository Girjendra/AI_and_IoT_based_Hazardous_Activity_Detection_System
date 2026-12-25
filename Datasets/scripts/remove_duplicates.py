from pathlib import Path
import hashlib


# ============================================================
# CONFIGURATION
# ============================================================

DATASET = Path(".")

SPLITS = {
    "train": DATASET / "train" / "images",
    "valid": DATASET / "valid" / "images",
    "test": DATASET / "test" / "images",
}

IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".bmp", ".webp"
}


# ============================================================
# CREATE IMAGE HASH
# ============================================================

def get_hash(path):
    h = hashlib.md5()

    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)

    return h.hexdigest()


# ============================================================
# GET ALL IMAGES
# ============================================================

images = {}

for split, folder in SPLITS.items():

    images[split] = {}

    for file in folder.iterdir():

        if file.is_file() and file.suffix.lower() in IMAGE_EXTENSIONS:

            file_hash = get_hash(file)

            images[split][file_hash] = file


# ============================================================
# FIND DUPLICATES
# ============================================================

train_hashes = set(images["train"])
valid_hashes = set(images["valid"])
test_hashes = set(images["test"])

train_valid = train_hashes & valid_hashes
train_test = train_hashes & test_hashes
valid_test = valid_hashes & test_hashes


# ============================================================
# DELETE DUPLICATES
# ============================================================

deleted_images = 0
deleted_labels = 0


def delete_image_and_label(image_path):

    global deleted_images, deleted_labels

    # Delete image
    image_path.unlink()
    deleted_images += 1

    # Find corresponding label
    label_path = (
        image_path.parent.parent
        / "labels"
        / f"{image_path.stem}.txt"
    )

    if label_path.exists():

        label_path.unlink()
        deleted_labels += 1


# ------------------------------------------------------------
# Train ↔ Valid
# Keep TRAIN, delete VALID
# ------------------------------------------------------------

for file_hash in train_valid:

    duplicate = images["valid"][file_hash]

    delete_image_and_label(duplicate)


# ------------------------------------------------------------
# Train ↔ Test
# Keep TRAIN, delete TEST
# ------------------------------------------------------------

for file_hash in train_test:

    duplicate = images["test"][file_hash]

    delete_image_and_label(duplicate)


# ------------------------------------------------------------
# Valid ↔ Test
# Keep VALID, delete TEST
# ------------------------------------------------------------

for file_hash in valid_test:

    duplicate = images["test"][file_hash]

    # It may already have been deleted
    if duplicate.exists():

        delete_image_and_label(duplicate)


# ============================================================
# SUMMARY
# ============================================================

print("=" * 70)
print("DUPLICATE REMOVAL COMPLETE")
print("=" * 70)

print(f"Train ↔ Valid duplicates : {len(train_valid)}")
print(f"Train ↔ Test duplicates  : {len(train_test)}")
print(f"Valid ↔ Test duplicates  : {len(valid_test)}")

print("-" * 70)

print(f"Images deleted           : {deleted_images}")
print(f"Labels deleted           : {deleted_labels}")

print("=" * 70)