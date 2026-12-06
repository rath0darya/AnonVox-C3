# Browser release pipeline

The repository builds the Nokia C3-00 MIDlet with a public, version-pinned toolchain. No proprietary Java ME SDK download URL or `J2ME_SDK_URL` secret is required.

## Automatic build

Every relevant push to `main` runs the build and uploads the JAR/JAD pair as a GitHub Actions artifact. This checks that changes still compile and package correctly.

## Publish a version to GitHub Releases

After updating the browser source and version, create and push a version tag:

```sh
git checkout main
git pull --ff-only
git tag browser-v1.0.0
git push origin browser-v1.0.0
```

Replace `1.0.0` with the new version. The `browser-v*` tag triggers the same build and, only after a successful build, publishes a GitHub Release containing:

- `AnonVoxBrowser.jar` — install/send to the Nokia C3-00.
- `AnonVoxBrowser.jad` — Java Application Descriptor with matching version and exact JAR size.

Do not reuse an existing version tag. Increment the version for each release (for example, `browser-v1.0.1`).

## Toolchain

The build downloads pinned public dependencies:
- Eclipse ECJ 3.38.0
- MicroEmu CLDC 1.1 API stubs 2.0.4
- MicroEmu MIDP 2.0 API stubs 2.0.4
- ProGuard 7.8.2 in Java ME preverification mode

The build rasterizes `midlet/resources/icon.svg` into a 32×32 `icon.png` resource and includes it in the JAR. The JAR manifest and JAD both reference `/icon.png`.

## Compatibility note

A successful build proves compilation, packaging, icon inclusion and JAD size/version consistency. It does not prove compatibility with every Nokia C3-00 firmware or network. Test each release on the handset, especially HTTPS/TLS connectivity.
