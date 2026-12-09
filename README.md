# AnonVox-C3

A lightweight file browser and conversion companion for the Nokia C3-00 (Series 40, 320x240, keypad-first).

## Project status

Early prototype. The phone-side application is planned as a Java ME MIDlet (MIDP 2.1 / CLDC 1.1). The phone should handle browsing, simple previews, and saving downloads to microSD; conversion work belongs on a remote service.

## Non-negotiable project requirements

- Free hosting and free software only. Never silently select a paid plan, paid API, or paid storage.
- No permanent storage of user files or file contents.
- Do not put uploads, converted outputs, or file metadata in a database, object store, or persistent disk.
- Prefer bounded-memory streaming from upload through conversion to response.
- Avoid disk-backed temporary files. If a library forces temporary files, use a private temporary directory, restrictive permissions, and guaranteed cleanup on success, failure, timeout, and disconnect.
- Do not claim provider infrastructure logs or crash diagnostics are erased; the application can control its own retention, not provider internal telemetry.
- Enforce upload, decoded-pixel, duration, output-size, CPU-time, and concurrency limits to protect free-tier resources.
- Return results directly in the same request where practical. Do not create long-lived downloadable job files.
- Do not log filenames, file contents, URLs containing private tokens, or personal file metadata.
- The phone saves completed downloads to microSD when JSR-75 FileConnection and handset permissions allow it. Do not assume a drive letter or path.
- Design for 320x240 landscape and physical-key navigation. Test codec/profile/bitrate compatibility on a real Nokia C3-00.

## Compatibility principles

- Do not assume modern browser JavaScript or current TLS support on the handset.
- File extensions alone do not guarantee codec or firmware support.
- Preserve aspect ratio by default; offer crop-to-fill as an explicit option.
- Keep phone-side memory and internal storage use minimal.

## Java ME browser (new)

- `midlet/`: Nokia C3-00 browser MIDlet source, manifest, and JAD template.
- `scripts/build-midlet.sh`: compile, CLDC-preverify, and package the MIDlet using a compatible Java ME SDK.
- `.github/workflows/browser-release.yml`: build artifacts on pushes/PRs and publish JAR/JAD assets for `browser-v*` tags.
- `docs/BROWSER_RELEASE_PIPELINE.md`: one-time GitHub Actions SDK secret setup.

The release workflow requires a repository Actions secret named `J2ME_SDK_URL` pointing to a trusted, licence-compatible Linux Java ME SDK archive. It intentionally fails closed if the SDK is not configured; it will not publish an un-preverified or placeholder JAR. See `midlet/README.md` before building.

## Planned components

- server/: hosted conversion API and deployment configuration.
- docs/: protocol, compatibility, privacy, deployment, and installation notes.

## Image conversion API (v0.4.0)

- `POST /convert/image?output=jpeg&fit=contain` accepts multipart form data for compatibility.
- `POST /convert/image/raw?output=jpeg&fit=contain&filename=photo.jpg` accepts the image bytes as the request body. This is the preferred route: it streams the request into a bounded in-memory buffer and does not use multipart temporary-file spooling.
- `fit=contain` preserves the full image and its aspect ratio, without padding or upscaling. A portrait image can therefore become 160x240.
- `fit=crop` center-crops to 4:3 and fits within 320x240, without upscaling. Large images generally become exactly 320x240.
- Output responses include `X-Image-Width` and `X-Image-Height` headers. The filename also contains the actual output dimensions.
- Upload limit: 8 MiB. Decoded pixel limit: 12 million after reduced-resolution JPEG decoding where supported.
- JPEG output is baseline (non-progressive), quality 82. GIF conversion uses the first frame.
- The multipart route closes its upload immediately after reading. The raw route avoids multipart spooling entirely. Both return the result directly and create no persistent file or job.

Example raw upload:

```bash
curl -X POST 'https://anonvox-c3.onrender.com/convert/image/raw?output=jpeg&fit=crop&filename=photo.jpg' \
  -H 'Content-Type: application/octet-stream' \
  --data-binary '@photo.jpg' \
  --output photo-320x240.jpg
```

## Audio and video conversion API (v0.6.0)

The Render native Python runtime includes FFmpeg and FFprobe, so the service uses the system tools rather than downloading a large FFmpeg binary through pip.

- `POST /convert/audio/mp3/upload` accepts a multipart `file` upload and converts supported audio streams to MP3, mono, 22050 Hz, 64 kbps.
- `POST /convert/video/3gp/upload` accepts a multipart `file` upload and converts supported video streams to standard 3GP: MPEG-4 Simple Profile, 320x240 maximum, 12 fps, AAC-LC mono audio where present.
- Audio upload limit: 8 MiB and 300 seconds (5 minutes).
- Video upload limit: 8 MiB, 15 seconds, and 1920x1080 input dimensions.
- FFmpeg is limited to one thread and each conversion has a strict timeout. Unsupported, encrypted, damaged, or resource-excessive inputs may be rejected.
- Audio conversion uses stdin/stdout pipes and does not create a user file on disk.
- Standard 3GP output requires a seekable muxer destination. It is created inside a private request-scoped temporary directory, read into memory, and the directory is deleted before the HTTP response is sent, including on errors.
- The existing `/convert/audio/wav/upload` and raw WAV endpoint remain available for PCM WAV input.

Example audio conversion:

```bash
curl -X POST 'https://anonvox-c3.onrender.com/convert/audio/mp3/upload' \
  -F 'file=@song.m4a' \
  --output song-nokia.mp3
```

Example video conversion:

```bash
curl -X POST 'https://anonvox-c3.onrender.com/convert/video/3gp/upload' \
  -F 'file=@clip.mp4' \
  --output clip-nokia.3gp
```

## Conversion roadmap

1. Image conversion and resizing, including large-JPEG handling within strict resource limits.
2. Broaden real-device compatibility tests for MP3 and 3GP profiles and tune defaults based on Nokia C3-00 playback.
3. Expand accepted input formats only when decoder support, resource limits, and output validation are confirmed.
4. Archive listing/extraction with safe path handling.
5. General file inspection and download support.

## Safety and privacy

Uploads may contain sensitive information. The service should process only what is needed for the requested conversion, stream the result, and discard application-owned buffers and temporary artifacts immediately afterward. Users should not upload confidential material unless they trust the hosting provider. Never commit API keys or secrets.

## Nokia C3-00 web gateway (v1.0)

The new `server/browser_gateway.py` extends the existing FastAPI application with:

- `GET /gateway`: compact legacy landing page.
- `GET /browse?url=https%3A%2F%2Fexample.com`: server-side HTTP/HTTPS fetch and simplified HTML response.
- Modern TLS is handled by the cloud server, not by the Nokia handset.
- Outbound requests are GET-only, public-IP validated, DNS-pinned, redirect-revalidated, and limited by response size, timeout, and redirect count.
- Scripts, styles, forms, frames, and embedded active content are removed. Links are rewritten through the gateway.
- Existing image/audio/video conversion routes remain available.

Deploy with the updated `render.yaml` and see [docs/WEB_GATEWAY.md](docs/WEB_GATEWAY.md). This is a text-first compatibility gateway, not a full JavaScript browser. Test the actual HTTP transport and rendering on the Nokia C3-00 before treating it as device-compatible.
