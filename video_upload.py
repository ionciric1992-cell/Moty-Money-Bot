
import os
import uuid
from pathlib import Path

from werkzeug.utils import secure_filename


UPLOAD_DIR = Path("/data/uploads")

ALLOWED_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".webp",
    ".mp4", ".mov", ".webm"
}

MAX_FILE_SIZE = 100 * 1024 * 1024  # 100 MB


def initialize_upload_directory():
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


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
        return False, "File is larger than 100 MB."

    return True, extension


def save_upload(file):
    valid, result = validate_upload(file)

    if not valid:
        raise ValueError(result)

    initialize_upload_directory()

    extension = result
    filename = f"{uuid.uuid4().hex}{extension}"
    destination = UPLOAD_DIR / filename

    file.save(destination)

    return {
        "filename": filename,
        "path": str(destination),
        "size": destination.stat().st_size,
        "extension": extension,
    }


def list_uploads():
    initialize_upload_directory()

    files = []

    for path in sorted(UPLOAD_DIR.iterdir()):
        if path.is_file() and path.suffix.lower() in ALLOWED_EXTENSIONS:
            files.append({
                "filename": path.name,
                "size": path.stat().st_size,
                "extension": path.suffix.lower(),
            })

    return files


def delete_upload(filename):
    safe_name = secure_filename(filename)

    if not safe_name or safe_name != filename:
        return False

    path = UPLOAD_DIR / safe_name

    if not path.is_file():
        return False

    path.unlink()
    return True
