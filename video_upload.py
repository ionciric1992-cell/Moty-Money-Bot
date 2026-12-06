
import os
import re
import uuid
from pathlib import Path

from werkzeug.utils import secure_filename


# ==================================================
# UPLOAD CONFIGURATION
# ==================================================

UPLOAD_DIR = Path("/data/uploads")

MAX_FILE_SIZE = 200 * 1024 * 1024  # 200 MB
MAX_FILES_PER_BATCH = 5
MAX_STORAGE_SIZE = 400 * 1024 * 1024  # 400 MB

ALLOWED_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".webp",
    ".mp4", ".mov", ".webm"
}

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm"}


# ==================================================
# DIRECTORY
# ==================================================

def initialize_upload_directory():
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


# ==================================================
# FILE SIGNATURE VALIDATION
# ==================================================

def detect_file_type(file):
    file.stream.seek(0)
    header = file.stream.read(32)
    file.stream.seek(0)

    if header.startswith(b"\xff\xd8\xff"):
        return ".jpg"

    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"

    if (
        len(header) >= 12
        and header[:4] == b"RIFF"
        and header[8:12] == b"WEBP"
    ):
        return ".webp"

    if len(header) >= 12 and header[4:8] == b"ftyp":
        return ".mp4"

    if header.startswith(b"\x1a\x45\xdf\xa3"):
        return ".webm"

    return None


# ==================================================
# VALIDATE UPLOAD
# ==================================================

def validate_upload(file):
    if not file or not file.filename:
        return False, "No file selected."

    original_name = secure_filename(file.filename)

    if not original_name:
        return False, "Invalid filename."

    extension = Path(original_name).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        return False, "Unsupported file format."

    file.stream.seek(0, os.SEEK_END)
    size = file.stream.tell()
    file.stream.seek(0)

    if size <= 0:
        return False, "The file is empty."

    if size > MAX_FILE_SIZE:
        return False, "File is larger than 200 MB."

    detected_type = detect_file_type(file)

    if not detected_type:
        return False, "File content could not be verified."

    if extension in IMAGE_EXTENSIONS:
        if detected_type not in IMAGE_EXTENSIONS:
            return False, "Image content does not match extension."

    elif extension in VIDEO_EXTENSIONS:
        if detected_type not in VIDEO_EXTENSIONS:
            return False, "Video content does not match extension."

    return True, extension


# ==================================================
# STORAGE CHECK
# ==================================================

def get_storage_size():
    initialize_upload_directory()

    total = 0

    for path in UPLOAD_DIR.iterdir():
        if path.is_file():
            total += path.stat().st_size

    return total


# ==================================================
# SAVE ONE FILE
# ==================================================

def save_upload(file):
    valid, result = validate_upload(file)

    if not valid:
        raise ValueError(result)

    initialize_upload_directory()

    size = file.stream.seek(0, os.SEEK_END)
    file.stream.seek(0)

    if get_storage_size() + size > MAX_STORAGE_SIZE:
        raise ValueError("Upload storage limit reached.")

    extension = result
    filename = f"{uuid.uuid4().hex}{extension}"

    destination = UPLOAD_DIR / filename
    temporary = UPLOAD_DIR / f".{filename}.tmp"

    try:
        file.save(temporary)
        os.replace(temporary, destination)

    except OSError:
        if temporary.exists():
            temporary.unlink()
        raise

    return {
        "filename": filename,
        "path": str(destination),
        "size": destination.stat().st_size,
        "extension": extension,
    }


# ==================================================
# SAVE MULTIPLE FILES
# ==================================================

def save_uploads(files):
    selected = [
        file for file in files
        if file and file.filename
    ]

    if not selected:
        raise ValueError("No files selected.")

    if len(selected) > MAX_FILES_PER_BATCH:
        raise ValueError("Maximum 5 files per upload.")

    total_size = 0

    for file in selected:
        valid, result = validate_upload(file)

        if not valid:
            raise ValueError(result)

        file.stream.seek(0, os.SEEK_END)
        total_size += file.stream.tell()
        file.stream.seek(0)

    if get_storage_size() + total_size > MAX_STORAGE_SIZE:
        raise ValueError("Upload storage limit reached.")

    saved = []

    try:
        for file in selected:
            saved.append(save_upload(file))

    except (ValueError, OSError):
        for item in saved:
            delete_upload(item["filename"])
        raise

    return saved


# ==================================================
# LIST UPLOADED FILES
# ==================================================

def list_uploads():
    initialize_upload_directory()

    files = []

    for path in sorted(UPLOAD_DIR.iterdir()):
        if not path.is_file():
            continue

        if not re.fullmatch(
            r"[0-9a-f]{32}\.(jpg|jpeg|png|webp|mp4|mov|webm)",
            path.name
        ):
            continue

        files.append({
            "filename": path.name,
            "size": path.stat().st_size,
            "extension": path.suffix.lower(),
        })

    return files


# ==================================================
# DELETE UPLOADED FILE
# ==================================================

def delete_upload(filename):
    if not isinstance(filename, str):
        return False

    safe_name = secure_filename(filename)

    if not safe_name or safe_name != filename:
        return False

    if not re.fullmatch(
        r"[0-9a-f]{32}\.(jpg|jpeg|png|webp|mp4|mov|webm)",
        safe_name
    ):
        return False

    path = UPLOAD_DIR / safe_name

    if not path.is_file():
        return False

    path.unlink()
    return True
