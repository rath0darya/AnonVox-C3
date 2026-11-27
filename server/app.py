from io import BytesIO
import json
import os
import tempfile
import struct
import wave
import re
import warnings
import subprocess

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from PIL import Image, UnidentifiedImageError, ImageOps

app = FastAPI(title="AnonVox-C3 API", version="0.6.0")
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 12_000_000
MAX_AUDIO_SECONDS = 300
MAX_AUDIO_FRAMES = 600_000
MAX_VIDEO_SECONDS = 15
MAX_VIDEO_PIXELS = 2_073_600
AUDIO_OUTPUT_RATE = 22050
PHONE_SIZE = (320, 240)
PHONE_RATIO = PHONE_SIZE[0] / PHONE_SIZE[1]
SUPPORTED_INPUTS = {"JPEG", "PNG", "GIF", "BMP", "WEBP"}


@app.get("/")
def home():
    return {"name": "AnonVox-C3", "status": "online", "api": "/health"}


@app.get("/health")
def health():
    return {"ok": True, "service": "anonvox-c3", "version": "0.6.0"}


@app.get("/formats")
def formats():
    return {
        "audio": {
            "input": "Common FFmpeg-supported audio containers/codecs, subject to decoder availability",
            "output": ["MP3, mono, 22050 Hz, 64 kbps"],
            "max_upload_bytes": MAX_UPLOAD_BYTES,
            "max_duration_seconds": MAX_AUDIO_SECONDS,
            "endpoint": "/convert/audio/mp3/upload",
            "legacy_pcm_wav_endpoint": "/convert/audio/wav/upload"
        },
        "video": {
            "input": "Common FFmpeg-supported video containers/codecs, subject to decoder availability",
            "output": ["3GP, MPEG-4 Simple Profile, AAC-LC, 320x240, 12 fps"],
            "max_upload_bytes": MAX_UPLOAD_BYTES,
            "max_duration_seconds": MAX_VIDEO_SECONDS,
            "max_input_dimensions": "1920x1080",
            "endpoint": "/convert/video/3gp/upload"
        },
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
        "note": "Audio/video conversion uses the FFmpeg executable provided by the Render native Python runtime. Unsupported, encrypted, damaged, or resource-excessive inputs may be rejected. Handset codec compatibility must be verified on a real Nokia C3-00."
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


def _convert_pcm_wav(raw: bytes, filename: str) -> Response:
    try:
        with wave.open(BytesIO(raw), "rb") as src:
            channels = src.getnchannels()
            width = src.getsampwidth()
            rate = src.getframerate()
            frames = src.getnframes()
            if src.getcomptype() != "NONE":
                raise HTTPException(status_code=415, detail="Only uncompressed PCM WAV is supported")
            if channels not in (1, 2) or width not in (1, 2):
                raise HTTPException(status_code=415, detail="WAV must be 8-bit or 16-bit PCM, mono or stereo")
            if rate < 8000 or rate > 96000:
                raise HTTPException(status_code=415, detail="WAV sample rate must be 8000–96000 Hz")
            duration = frames / rate
            if frames <= 0 or duration > MAX_AUDIO_SECONDS or frames > MAX_AUDIO_FRAMES:
                raise HTTPException(status_code=413, detail="Audio exceeds the 60-second or decoded-frame limit")
            pcm = src.readframes(frames)
            if len(pcm) != frames * channels * width:
                raise HTTPException(status_code=400, detail="Incomplete or damaged WAV data")
    except HTTPException:
        raise
    except (wave.Error, EOFError, OSError):
        raise HTTPException(status_code=415, detail="Invalid or unsupported WAV file")

    if width == 1:
        vals = [(v - 128) << 8 for v in pcm]
    else:
        vals = struct.unpack("<" + "h" * (len(pcm) // 2), pcm)
    if channels == 2:
        mono = [(vals[i] + vals[i + 1]) // 2 for i in range(0, len(vals), 2)]
    else:
        mono = list(vals)

    out_count = max(1, int(len(mono) * AUDIO_OUTPUT_RATE / rate))
    out = bytearray(out_count * 2)
    last = len(mono) - 1
    for i in range(out_count):
        pos = i * rate / AUDIO_OUTPUT_RATE
        left = min(int(pos), last)
        right = min(left + 1, last)
        frac = pos - left
        sample = int(mono[left] * (1 - frac) + mono[right] * frac)
        struct.pack_into("<h", out, i * 2, max(-32768, min(32767, sample)))

    result = BytesIO()
    with wave.open(result, "wb") as dst:
        dst.setnchannels(1)
        dst.setsampwidth(2)
        dst.setframerate(AUDIO_OUTPUT_RATE)
        dst.writeframes(out)

    stem = (filename or "audio").rsplit("/", 1)[-1].rsplit(chr(92), 1)[-1].rsplit(".", 1)[0]
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", stem[:60]) or "audio"
    return Response(
        content=result.getvalue(),
        media_type="audio/wav",
        headers={"Content-Disposition": f'attachment; filename="{stem}-22050hz-mono.wav"'}
    )


@app.post("/convert/audio/wav")
async def convert_audio_wav(request: Request, filename: str = "audio.wav"):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Audio file too large; maximum is 8 MiB")
        body.extend(chunk)
    if not body:
        raise HTTPException(status_code=400, detail="Empty audio file")
    return _convert_pcm_wav(bytes(body), filename)


@app.post("/convert/audio/wav/upload")
async def convert_audio_wav_upload(
    file: UploadFile = File(...),
):
    # Multipart route makes the audio upload control visible in Swagger UI.
    # Read only the configured limit and close Starlette's spooled upload
    # immediately; conversion itself remains in memory.
    try:
        raw = await file.read(MAX_UPLOAD_BYTES + 1)
        filename = file.filename or "audio.wav"
    finally:
        await file.close()

    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Audio file too large; maximum is 8 MiB")
    if not raw:
        raise HTTPException(status_code=400, detail="Empty audio file")
    return _convert_pcm_wav(raw, filename)


def _safe_media_stem(filename: str, fallback: str) -> str:
    name = (filename or fallback).rsplit("/", 1)[-1].rsplit(chr(92), 1)[-1]
    stem = name.rsplit(".", 1)[0][:60]
    return re.sub(r"[^A-Za-z0-9._-]", "_", stem) or fallback


def _probe_media(raw: bytes) -> dict:
    try:
        probe = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-protocol_whitelist", "pipe,crypto,data",
                "-show_entries",
                "format=duration:stream=codec_type,width,height,sample_rate,channels",
                "-of", "json", "pipe:0"
            ],
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=10,
            check=True
        )
        return json.loads(probe.stdout.decode("utf-8"))
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="FFmpeg tools are unavailable on this server")
    except (subprocess.SubprocessError, ValueError, UnicodeDecodeError):
        raise HTTPException(status_code=415, detail="Unsupported, damaged, or unreadable media file")


def _run_ffmpeg(raw: bytes, args: list, timeout: int) -> bytes:
    try:
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
             "-threads", "1", "-protocol_whitelist", "pipe,crypto,data",
             "-i", "pipe:0", *args, "pipe:1"],
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=True
        )
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="FFmpeg is unavailable on this server")
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="Conversion exceeded the free-server time limit; try a shorter or smaller file")
    except subprocess.CalledProcessError:
        raise HTTPException(status_code=415, detail="This file's codec or container cannot be converted by the current server")
    if not result.stdout:
        raise HTTPException(status_code=415, detail="No convertible media stream was found")
    return result.stdout


def _run_ffmpeg_to_path(raw: bytes, args: list, output_path: str, timeout: int) -> None:
    try:
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
             "-threads", "1", "-protocol_whitelist", "pipe,crypto,data",
             "-i", "pipe:0", *args, output_path],
            input=raw,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=True
        )
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="FFmpeg is unavailable on this server")
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="Conversion exceeded the free-server time limit; try a shorter or smaller file")
    except subprocess.CalledProcessError:
        raise HTTPException(status_code=415, detail="This file's codec or container cannot be converted by the current server")


def _read_media_upload(file: UploadFile) -> tuple:
    try:
        raw = file.file.read(MAX_UPLOAD_BYTES + 1)
        filename = file.filename or "media"
    finally:
        file.file.close()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File too large; maximum is 8 MiB")
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file")
    return raw, filename


@app.post("/convert/audio/mp3/upload")
def convert_audio_mp3_upload(file: UploadFile = File(...)):
    raw, filename = _read_media_upload(file)
    info = _probe_media(raw)
    streams = info.get("streams", [])
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
    if not audio_streams:
        raise HTTPException(status_code=415, detail="No audio stream found")
    try:
        duration = float(info.get("format", {}).get("duration", 0))
    except (TypeError, ValueError):
        duration = 0
    if duration <= 0 or duration > MAX_AUDIO_SECONDS:
        raise HTTPException(status_code=413, detail="Audio must be between 0 and 300 seconds (5 minutes)")
    audio = audio_streams[0]
    try:
        sample_rate = int(audio.get("sample_rate") or 0)
        channels = int(audio.get("channels") or 0)
    except (TypeError, ValueError):
        sample_rate, channels = 0, 0
    if sample_rate < 8000 or sample_rate > 96000 or channels < 1 or channels > 2:
        raise HTTPException(status_code=415, detail="Audio must be 8–96 kHz and mono or stereo")
    output = _run_ffmpeg(
        raw,
        ["-map", "0:a:0", "-vn", "-sn", "-dn", "-t", str(MAX_AUDIO_SECONDS),
         "-ac", "1", "-ar", str(AUDIO_OUTPUT_RATE), "-c:a", "libmp3lame",
         "-b:a", "64k", "-map_metadata", "-1", "-map_chapters", "-1", "-write_xing", "0", "-f", "mp3"],
        90
    )
    if len(output) > 2 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Converted audio exceeds the output-size limit")
    # FFmpeg can exit successfully even when the input container advertises an
    # audio stream but contains no decodable audio frames. Validate the actual
    # encoded MP3 before returning it to the user.
    try:
        encoded_info = _probe_media(output)
    except HTTPException:
        raise HTTPException(status_code=415, detail="The source contains no decodable audio frames; no playable MP3 could be created")
    encoded_streams = encoded_info.get("streams", [])
    encoded_audio = [s for s in encoded_streams if s.get("codec_type") == "audio"]
    try:
        encoded_duration = float(encoded_info.get("format", {}).get("duration", 0))
    except (TypeError, ValueError):
        encoded_duration = 0
    if not encoded_audio or encoded_duration <= 0 or len(output) < 128:
        raise HTTPException(status_code=415, detail="The source contains no decodable audio frames; no playable MP3 could be created")
    stem = _safe_media_stem(filename, "audio")
    return Response(
        content=output,
        media_type="audio/mpeg",
        headers={"Content-Disposition": f'attachment; filename="{stem}-nokia.mp3"'}
    )


@app.post("/convert/video/3gp/upload")
def convert_video_3gp_upload(file: UploadFile = File(...)):
    raw, filename = _read_media_upload(file)
    info = _probe_media(raw)
    streams = info.get("streams", [])
    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    if not video_streams:
        raise HTTPException(status_code=415, detail="No video stream found")
    video = video_streams[0]
    width, height = int(video.get("width") or 0), int(video.get("height") or 0)
    if width <= 0 or height <= 0 or width * height > MAX_VIDEO_PIXELS:
        raise HTTPException(status_code=413, detail="Video dimensions exceed the 1920x1080 safety limit")
    try:
        duration = float(info.get("format", {}).get("duration", 0))
    except (TypeError, ValueError):
        duration = 0
    if duration <= 0 or duration > MAX_VIDEO_SECONDS:
        raise HTTPException(status_code=413, detail="Video must be between 0 and 15 seconds on the free server")
    audio_exists = any(s.get("codec_type") == "audio" for s in streams)
    args = [
        "-map", "0:v:0",
        "-t", str(MAX_VIDEO_SECONDS),
        "-vf", "scale=320:240:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=320:240:(ow-iw)/2:(oh-ih)/2,fps=12",
        "-r", "12", "-c:v", "mpeg4", "-profile:v", "0",
        "-b:v", "180k", "-maxrate", "220k", "-bufsize", "440k",
        "-pix_fmt", "yuv420p", "-threads", "1",
        "-map_metadata", "-1", "-map_chapters", "-1"
    ]
    if audio_exists:
        args.extend([
            "-map", "0:a:0?", "-c:a", "aac", "-profile:a", "aac_low",
            "-b:a", "48k", "-ar", "22050", "-ac", "1"
        ])
    args.extend(["-movflags", "+faststart", "-f", "3gp"])
    # The 3GP muxer needs a seekable destination for a conventional,
    # handset-friendly moov atom. Use a private ephemeral directory and
    # delete it before the response is sent; no file survives the request.
    with tempfile.TemporaryDirectory(prefix="anonvox-") as temp_dir:
        output_path = os.path.join(temp_dir, "converted.3gp")
        _run_ffmpeg_to_path(raw, args, output_path, 60)
        output_size = os.path.getsize(output_path)
        if output_size <= 0:
            raise HTTPException(status_code=415, detail="No video output was produced")
        if output_size > 4 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Converted video exceeds the output-size limit")
        with open(output_path, "rb") as converted:
            output = converted.read()
    stem = _safe_media_stem(filename, "video")
    return Response(
        content=output,
        media_type="video/3gpp",
        headers={"Content-Disposition": f'attachment; filename="{stem}-nokia.3gp"'}
    )
