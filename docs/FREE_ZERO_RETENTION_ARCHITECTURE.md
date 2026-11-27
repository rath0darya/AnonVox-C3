# Free-only, zero-retention architecture

## Goal

AnonVox-C3 is a best-effort file access and conversion gateway for a Nokia C3-00. The phone has very limited memory, storage, display area, codecs, and legacy network support. The server performs expensive work; the handset receives a small compatible result.

## Hard constraints

1. Free tier only. No paid Render instance, paid conversion API, paid storage, or unapproved spend.
2. No persistent user-file storage. Do not use Render disks, databases, object storage, or queues to hold user uploads or outputs.
3. Process synchronously and return the result in the same request where possible.
4. Bound memory and CPU. Reject work safely before it can exhaust the 512 MB free instance.
5. Cleanup in all code paths. Close upload streams, decoder objects, encoder buffers, and response resources on success, exceptions, cancellation, and disconnect.
6. Minimize logs. Never log file contents, filenames, private URLs, or extracted document text.
7. Do not promise provider-level zero retention. Render infrastructure may have operational logs and diagnostics outside application control.

## Request lifecycle

1. Client asks for supported formats and conversion limits.
2. Client sends one upload with an explicit output profile.
3. API validates actual byte count, file signature, dimensions/duration, and requested output.
4. API processes in bounded memory; use streaming decoders/encoders when available.
5. API returns the converted output directly in the HTTP response.
6. API closes resources and releases application-owned buffers after the response.
7. No job record or reusable download URL is created.

A client disconnect should cancel processing as soon as practical. Set request timeouts and cap concurrent conversions (initially one at a time on the free instance).

## Temporary files and upload cleanup

The preferred raw-image route, `POST /convert/image/raw`, consumes `Request.stream()` into a byte buffer capped at 8 MiB. It does not invoke multipart parsing and does not write user uploads to disk. The converted image is encoded in memory and returned directly.

The compatibility route, `POST /convert/image`, uses FastAPI multipart parsing. Starlette may spool larger multipart parts to a temporary file while parsing; the handler closes the `UploadFile` immediately after reading it, before decoding or encoding. This is cleanup, not a zero-disk-write guarantee during multipart parsing. Prefer the raw route where avoiding temporary upload spooling is important.

No uploaded or converted user file is written to a persistent disk, database, object store, or long-lived job directory. Application-owned temporary upload handles are closed on normal and exceptional paths. Abrupt process termination can still prevent application cleanup; Render's filesystem is ephemeral and is lost on restart, spin-down, or redeploy.

Do not use persistent disks, Postgres, Key Value, external buckets, or third-party upload services for user files.

## Free Render considerations

Render free web services sleep after 15 minutes without inbound traffic, may restart, have an ephemeral filesystem, and have monthly included usage/bandwidth constraints. The service must tolerate cold starts and restarts. Free hosting is appropriate for a prototype/hobby project, not a guaranteed production SLA. Check current workspace usage and billing controls; never assume that free instance means unlimited bandwidth or all usage is unbillable.

## Conversion design

### Images

- Default: preserve aspect ratio and fit inside 320x240 (`fit=contain`).
- Optional: center-crop to the 4:3 display ratio and fit within 320x240 (`fit=crop`).
- Neither mode upscales small images.
- Validate actual decoded pixel count, not compressed upload size alone.
- For very large JPEGs, use decoder draft/reduced-resolution decode before the pixel safety check where supported. If unsupported, reject with a clear limit rather than risking OOM.
- Produce conservative baseline JPEG; test quality on the actual handset.
- GIF conversion currently uses the first frame.

### Documents

- Extract text where possible; offer page-by-page low-resolution JPEG previews for formats that can be safely rendered.
- Keep page count and output dimensions bounded.
- Unsupported or encrypted documents should return a clear unsupported response.

### Audio

- Probe codecs first. Transcode only to output codecs confirmed on the C3-00 firmware.
- Limit duration, channels, sample rate, bitrate, and output size.
- Avoid loading whole audio files into memory.

### Video

- Probe input, enforce duration and resolution limits, and transcode to a tested 3GP/MP4 profile supported by the handset.
- CPU-heavy video transcoding may exceed free Render limits. It may need to be restricted to short, low-resolution clips or deferred until a genuinely free compute option is verified.
- Do not promise arbitrary video conversion on a 0.1 CPU instance.

### Archives and other files

- Inspect archive entries without extracting by default.
- Block path traversal, symlinks, decompression bombs, nested archive bombs, and excessive entry counts.
- Offer individual files or text previews when possible.

## Nokia client requirements

- Java ME MIDlet, keypad-first, 320x240 landscape.
- HTTP request sizes and transfer chunk sizes kept conservative.
- Resume support only if it does not require server-side persistent files; otherwise restart a failed download.
- Save directly to microSD through JSR-75 FileConnection where the handset and permissions support it.
- Never stage downloads in internal phone storage unnecessarily.
- Provide clear file size, estimated output size where available, and insufficient-card-space warnings.

## Acceptance tests

- No user file is written to persistent storage.
- Raw image route performs no upload-file disk spooling.
- Multipart upload handles are closed before image processing.
- Application logs contain no filenames or file content.
- Every request has size/time/concurrency limits.
- Success, failure, timeout, and client-disconnect paths close resources.
- Contain mode preserves aspect ratio; crop mode produces 4:3 output when source resolution permits.
- Health and format endpoints remain lightweight.
- Actual output is tested on a physical Nokia C3-00 before being advertised as compatible.
