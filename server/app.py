from io import BytesIO
import warnings

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import Response
from PIL import Image, UnidentifiedImageError, ImageOps

app = FastAPI(title="AnonVox-C3 API", version="0.2.0")
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 12_000_000
PHONE_SIZE = (320, 240)


@app.get("/")
def home():
    return {"name": "AnonVox-C3", "status": "online", "api": "/health"}


@app.get("/health")
def health():
    return {"ok": True, "service": "anonvox-c3", "version": "0.2.0"}


@app.get("/formats")
def formats():
    return {
        "image": {
            "input": ["JPEG", "PNG", "GIF", "BMP", "WEBP"],
            "output": ["JPEG", "PNG"],
            "max_upload_bytes": MAX_UPLOAD_BYTES,
            "max_pixels": MAX_IMAGE_PIXELS,
            "target_size": "320x240"
        },
        "note": "Images are resized for the Nokia C3-00 display. Other conversion types are not implemented yet."
    }


@app.post("/convert/image")
async def convert_image(file: UploadFile = File(...), output: str = "jpeg"):
    if output.lower() not in {"jpeg", "jpg", "png"}:
        raise HTTPException(status_code=400, detail="Output must be jpeg or png")

    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File too large; maximum is 8 MiB")
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw)) as source:
                width, height = source.size
                if width * height > MAX_IMAGE_PIXELS:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Image has {width * height} pixels; maximum is {MAX_IMAGE_PIXELS}"
                    )

                # Apply phone orientation, decode once, then shrink before encoding.
                image = ImageOps.exif_transpose(source)
                image.thumbnail(PHONE_SIZE, Image.Resampling.LANCZOS)

                fmt = "PNG" if output.lower() == "png" else "JPEG"
                image = image.convert("RGB" if fmt == "JPEG" else "RGBA")
                result = BytesIO()
                if fmt == "JPEG":
                    image.save(result, format=fmt, quality=82, optimize=False, progressive=False)
                else:
                    image.save(result, format=fmt, optimize=False)

    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(status_code=415, detail="Unsupported, unsafe, or invalid image")

    suffix = "png" if fmt == "PNG" else "jpg"
    media = "image/png" if fmt == "PNG" else "image/jpeg"
    safe_name = (file.filename or "image").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    stem = safe_name.rsplit(".", 1)[0][:60] or "image"
    headers = {"Content-Disposition": f'attachment; filename="{stem}-320x240.{suffix}"'}
    return Response(content=result.getvalue(), media_type=media, headers=headers)
