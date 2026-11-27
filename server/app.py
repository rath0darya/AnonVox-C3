from io import BytesIO
import re
import warnings

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from PIL import Image, UnidentifiedImageError, ImageOps

app = FastAPI(title="AnonVox-C3 API", version="0.4.0")
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 12_000_000
PHONE_SIZE = (320, 240)
PHONE_RATIO = PHONE_SIZE[0] / PHONE_SIZE[1]
SUPPORTED_INPUTS = {"JPEG", "PNG", "GIF", "BMP", "WEBP"}


@app.get("/")
def home():
    return {"name": "AnonVox-C3", "status": "online", "api": "/health"}


@app.get("/health")
def health():
    return {"ok": True, "service": "anonvox-c3", "version": "0.4.0"}


@app.get("/formats")
def formats():
    return {
        "image": {
            "input": sorted(SUPPORTED_INPUTS),
            "output": ["JPEG", "PNG"],
            "max_upload_bytes": MAX_UPLOAD_BYTES,
            "max_pixels": MAX_IMAGE_PIXELS,
            "target_size": "320x240",
            "fit_modes": {
                "contain": "Preserve the complete image and its aspect ratio; no padding or upscaling.",
                "crop": "Center-crop to 4:3, then fit within 320x240; no upscaling."
            },
            "raw_upload": "/convert/image/raw",
            "large_jpeg": "Reduced-resolution JPEG decoding is attempted before the pixel safety check."
        },
        "note": "GIF conversion uses its first frame. Other conversion types are not implemented yet."
    }


def _safe_filename(filename: str, width: int, height: int, suffix: str) -> str:
    original_name = (filename or "image").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    stem = original_name.rsplit(".", 1)[0][:60] or "image"
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", stem)[:60] or "image"
    return f'{stem}-{width}x{height}.{suffix}'


def _crop_to_phone_ratio(image: Image.Image) -> Image.Image:
    width, height = image.size
    ratio = width / height
    if ratio > PHONE_RATIO:
        new_width = max(1, round(height * PHONE_RATIO))
        left = (width - new_width) // 2
        return image.crop((left, 0, left + new_width, height))
    if ratio < PHONE_RATIO:
        new_height = max(1, round(width / PHONE_RATIO))
        top = (height - new_height) // 2
        return image.crop((0, top, width, top + new_height))
    return image


def _convert_image_bytes(raw: bytes, output: str, fit: str, filename: str) -> Response:
    if output.lower() not in {"jpeg", "jpg", "png"}:
        raise HTTPException(status_code=400, detail="Output must be jpeg or png")
    if fit.lower() not in {"contain", "crop"}:
        raise HTTPException(status_code=400, detail="Fit must be contain or crop")
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw)) as source:
                source_format = source.format
                if source_format not in SUPPORTED_INPUTS:
                    raise HTTPException(status_code=415, detail="Unsupported image format")

                # JPEG draft() asks the decoder to downsample before full pixel
                # allocation. This is important for large camera images.
                if source_format == "JPEG":
                    source.draft("RGB", PHONE_SIZE)

                width, height = source.size
                if width * height > MAX_IMAGE_PIXELS:
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            f"Image is too large to decode safely ({width}x{height} pixels "
                            f"after decoder optimization); maximum is {MAX_IMAGE_PIXELS} pixels."
                        )
                    )

                image = ImageOps.exif_transpose(source)
                if fit.lower() == "crop":
                    image = _crop_to_phone_ratio(image)
                image.thumbnail(PHONE_SIZE, Image.Resampling.LANCZOS)

                fmt = "PNG" if output.lower() == "png" else "JPEG"
                image = image.convert("RGB" if fmt == "JPEG" else "RGBA")
                result = BytesIO()
                if fmt == "JPEG":
                    image.save(
                        result,
                        format=fmt,
                        quality=82,
                        optimize=False,
                        progressive=False
                    )
                else:
                    image.save(result, format=fmt, optimize=False)

                width, height = image.size

    except HTTPException:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning
    ):
        raise HTTPException(status_code=415, detail="Unsupported, unsafe, or invalid image")

    suffix = "png" if fmt == "PNG" else "jpg"
    media = "image/png" if fmt == "PNG" else "image/jpeg"
    headers = {
        "Content-Disposition": (
            f'attachment; filename="{_safe_filename(filename, width, height, suffix)}"'
        ),
        "X-Image-Width": str(width),
        "X-Image-Height": str(height),
    }
    return Response(content=result.getvalue(), media_type=media, headers=headers)


@app.post("/convert/image")
async def convert_image(
    file: UploadFile = File(...),
    output: str = "jpeg",
    fit: str = "contain"
):
    # FastAPI/Starlette may spool multipart uploads while parsing. Read at most
    # the configured limit and close the upload immediately so its spool is
    # deleted before image decoding and response generation.
    try:
        raw = await file.read(MAX_UPLOAD_BYTES + 1)
    finally:
        await file.close()

    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File too large; maximum is 8 MiB")
    return _convert_image_bytes(raw, output, fit, file.filename or "image")


@app.post("/convert/image/raw")
async def convert_image_raw(
    request: Request,
    output: str = "jpeg",
    fit: str = "contain",
    filename: str = "image"
):
    # Raw streaming upload avoids multipart parser spooling entirely.
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="File too large; maximum is 8 MiB")
        body.extend(chunk)
    return _convert_image_bytes(bytes(body), output, fit, filename)
