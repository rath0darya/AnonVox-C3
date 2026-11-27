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

## Planned components

- midlet/: Java ME client source and build configuration.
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

## Audio conversion API (v0.5.0)

- `POST /convert/audio/wav/upload` accepts a multipart `file` upload and is visible as a file-picker control in `/docs`.
- `POST /convert/audio/wav?filename=recording.wav` remains available for raw WAV bytes as `application/octet-stream`.
- Supports uncompressed PCM WAV only: 8-bit or 16-bit, mono or stereo, 8–96 kHz, up to 8 MiB, 60 seconds, and 600,000 decoded frames.
- Output is uncompressed PCM WAV, 16-bit mono at 22050 Hz.
- Processing is in memory; the endpoint returns the result directly and does not create a user-file on disk.
- No FFmpeg binary or paid service is required. MP3/AAC/AMR decoding and encoding are not implemented yet.

Example:

```bash
curl -X POST 'https://anonvox-c3.onrender.com/convert/audio/wav?filename=voice.wav' \\
  -H 'Content-Type: application/octet-stream' \\
  --data-binary '@input.wav' \\
  --output voice-22050hz-mono.wav
```

## Conversion roadmap

1. Image conversion and resizing, including large-JPEG handling within strict resource limits.
2. Audio conversion, expanding to more codecs only after compatibility and free-tier resource testing.
3. Video conversion to tested phone-compatible containers, codecs, dimensions, and bitrates.
4. Archive listing/extraction with safe path handling.
5. General file inspection and download support.

A format is only advertised as supported after its actual conversion path and output have been tested. All file types means best-effort detection and a useful fallback where conversion is technically possible; it does not mean every format can be faithfully converted.

## Safety and privacy

Uploads may contain sensitive information. The service should process only what is needed for the requested conversion, stream the result, and discard application-owned buffers and temporary artifacts immediately afterward. Users should not upload confidential material unless they trust the hosting provider. Never commit API keys or secrets.
