# Deploying the AnonVox-C3 API on Render

1. Sign in to Render with the GitHub account that owns `rath0darya/AnonVox-C3`.
2. Choose **New** -> **Blueprint** (or **New Web Service** and select this repository).
3. Select `rath0darya/AnonVox-C3` and the `main` branch.
4. If using Blueprint, Render should detect `render.yaml`. Review the service and choose the free plan if offered.
5. Deploy. The first build installs the Python packages in `server/requirements.txt`.
6. When the service is live, open its URL followed by `/health`. A successful response looks like `{"ok":true,"service":"anonvox-c3","version":"0.1.0"}`.
7. Open `/docs` to inspect and try the API from a modern browser.

## Current API

- `GET /health`: service status.
- `GET /formats`: currently supported conversion list.
- `POST /convert/image?output=jpeg` or `output=png`: upload an image as multipart form field `file`; returns the converted image as a download.

The initial image endpoint accepts files up to 8 MiB and does not intentionally save uploads to disk. This is an early prototype, not yet a finished Nokia MIDlet. Do not upload confidential files to a public test service.

## Important Nokia C3-00 note

Render gives the service an HTTPS URL. The C3-00's TLS and certificate support varies with firmware and network conditions, so a successful deployment does not prove the handset can connect. We must test the phone's actual connection before choosing the final client transport. The API is currently intended for testing from Android/desktop browsers.
