# AnonVox-C3

A lightweight file browser and conversion companion for the Nokia C3-00 (Series 40, 320x240, keypad-first).

## Project status

Initial project scaffold. The phone-side application is planned as a Java ME MIDlet (MIDP 2.1 / CLDC 1.1). Heavy conversions will run on a hosted service; the MIDlet will use HTTP requests, small transfers, and JSR-75 FileConnection where supported to save results to the microSD card.

## Compatibility principles

- Design for a 320x240 landscape display and physical keypad navigation.
- Keep screens small, text-first, and usable without touch.
- Do not assume modern browser JavaScript or TLS compatibility on the handset.
- Treat codec support as device/firmware-specific; file extensions alone do not guarantee playback.
- Save downloads to removable storage when the device grants FileConnection access; never assume a drive letter or folder path without detecting/testing it.
- Keep conversion work on the server; do not attempt CPU-heavy media conversion on the phone.

## Planned components

- `midlet/`: Java ME client source and build configuration.
- `server/`: hosted conversion API and deployment configuration.
- `docs/`: protocol, compatibility, deployment, and phone installation notes.

## Initial milestones

1. Create a small keypad-driven MIDlet shell and HTTP connectivity test.
2. Add server health check and supported-format discovery.
3. Add safe upload/download with chunking and size limits.
4. Add server-side image/document/audio/video conversion as compatible tools are selected.
5. Test on a real Nokia C3-00 and verify microSD save permissions and paths.

## Safety and privacy

Do not upload private files unless you trust the selected hosting provider. Use expiring job IDs, size limits, and automatic cleanup. Never commit API keys or secrets to this repository.
