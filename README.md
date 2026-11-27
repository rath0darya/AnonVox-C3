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

## Conversion roadmap

1. Image conversion and resizing, including large-JPEG handling within strict resource limits.
2. Text and document extraction/conversion to plain text or page images.
3. Audio conversion to tested phone-compatible formats.
4. Video conversion to tested phone-compatible containers, codecs, dimensions, and bitrates.
5. Archive listing/extraction with safe path handling.
6. General file inspection and download support.

A format is only advertised as supported after its actual conversion path and output have been tested. All file types means best-effort detection and a useful fallback where conversion is technically possible; it does not mean every format can be faithfully converted.

## Safety and privacy

Uploads may contain sensitive information. The service should process only what is needed for the requested conversion, stream the result, and discard application-owned buffers and temporary artifacts immediately afterward. Users should not upload confidential material unless they trust the hosting provider. Never commit API keys or secrets.
