# Browser release pipeline setup

1. In the repository, open Settings → Secrets and variables → Actions → New repository secret.
2. Name it `J2ME_SDK_URL`.
3. Set its value to a direct HTTPS URL for a Linux Java ME SDK archive. The archive must include MIDP 2.0 and CLDC 1.1 API jars plus the platform `preverify` executable. A source-only archive or a Windows-only installer will not work on the Ubuntu runner.
4. Push a tag such as `browser-v0.1.0`.

The workflow fails with an explicit setup error when the secret is missing. It never substitutes a desktop JVM class file for CLDC-preverified bytecode. Only successful tag builds create a GitHub Release with both the JAR and JAD attached.

SDK redistribution and download terms are the repository maintainer's responsibility. Prefer a trusted, licence-compatible mirror; avoid embedding credentials in the URL.
