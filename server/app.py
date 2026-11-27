from io import BytesIO

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import Response
from PIL import Image, UnidentifiedImageError

app = FastAPI(title="AnonVox-C3 API", version="0.1.0")
MAX_UPLOAD_BYTES = 8 * 1024 * 1024


@app.get("/")
def home():
    return {"name": "AnonVox-C3", "status": "online", "api": "/health"}


@app.get("/health")
def health():
    return {"ok": True, "service": "anonvox-c3", "version": "0.1.0"}


@app.get("/formats")
def formats():
    return {
        "image": {"input": ["JPEG", "PNG", "GIF", "BMP", "WEBP"], "output": ["JPEG", "PNG"]},
        "note": "Initial release supports image conversion only. More formats will be added after compatibility testing on a real Nokia C3-00.",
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
        with Image.open(BytesIO(raw)) as source:
            source.load()
            fmt = "PNG" if output.lower() == "png" else "JPEG"
            image = source.convert("RGB") if fmt == "JPEG" else source.convert("RGBA")
            result = BytesIO()
            image.save(result, format=fmt, quality=88, optimize=True)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(status_code=415, detail="Unsupported or invalid image")

    suffix = "png" if fmt == "PNG" else "jpg"
    media = "image/png" if fmt == "PNG" else "image/jpeg"
    safe_name = (file.filename or "image").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    stem = safe_name.rsplit(".", 1)[0][:60] or "image"
    headers = {"Content-Disposition": f'attachment; filename="{stem}.{suffix}"'}
    return Response(content=result.getvalue(), media_type=media, headers=headers)
