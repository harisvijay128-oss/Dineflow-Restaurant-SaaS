"""Image storage abstraction supporting local disk (dev) and Cloudinary (prod)."""
import secrets
from pathlib import Path

from flask import current_app
from werkzeug.datastructures import FileStorage


class StorageError(Exception):
    pass


def allowed_file(filename: str) -> bool:
    if not filename or "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in current_app.config.get("ALLOWED_IMAGE_EXTENSIONS", {"jpg", "jpeg", "png", "webp"})


def save_image(file_storage: FileStorage, subfolder: str = "general") -> tuple[str, str | None]:
    """Validate and store an uploaded image. Returns (public_url, provider_public_id)."""
    if not file_storage or not file_storage.filename:
        raise StorageError("No image file selected.")
    if not allowed_file(file_storage.filename):
        raise StorageError("Only JPG, PNG, and WEBP images are allowed.")

    backend = current_app.config.get("STORAGE_BACKEND", "local")
    if backend == "cloudinary" and current_app.config.get("CLOUDINARY_URL"):
        import cloudinary.uploader

        res = cloudinary.uploader.upload(file_storage, folder=f"dineflow/{subfolder}")
        return res["secure_url"], res["public_id"]

    # Local filesystem adapter
    ext = file_storage.filename.rsplit(".", 1)[1].lower()
    filename = f"{secrets.token_hex(12)}.{ext}"
    target_dir = Path(current_app.config["UPLOAD_FOLDER"]) / subfolder
    target_dir.mkdir(parents=True, exist_ok=True)
    file_storage.save(str(target_dir / filename))
    return f"/static/uploads/{subfolder}/{filename}", None
