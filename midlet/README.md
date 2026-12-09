# Nokia C3-00 Java ME browser build

The first browser client is a small MIDP 2.0 / CLDC 1.1 MIDlet for the 320x240 keypad display. It currently fetches small text/HTML pages over direct HTTP or handset-supported HTTPS, follows a limited number of redirects, and displays extracted text. It is not a full modern browser and does not yet support SOCKS5, JavaScript, downloads, forms, clickable links, WebSockets, HTTP/2 or arbitrary TLS upgrades.

## Build locally

Requirements: JDK 8, and a Linux-compatible Java ME Wireless Toolkit / SDK containing:

- `lib/cldcapi11.jar`
- `lib/midpapi20.jar`
- executable `bin/preverify` (locations may vary)

Set `WTK_HOME` to the SDK root, then run:

```sh
WTK_HOME=/path/to/wtk bash scripts/build-midlet.sh
```

Outputs:

- `dist/AnonVoxBrowser.jar`
- `dist/AnonVoxBrowser.jad`

The build uses the SDK's actual MIDP/CLDC APIs and preverifier. It deliberately fails rather than packaging an un-preverified desktop Java class file as a phone MIDlet.

## GitHub Actions and Releases

Workflow: `.github/workflows/browser-release.yml`

- Pull requests and pushes to `main` build the MIDlet and attach JAR/JAD as workflow artifacts.
- Push a tag named `browser-v0.1.0` (increment the version for each release) to build and publish both files on the GitHub Releases page.
- `workflow_dispatch` can build a chosen version and upload artifacts.

One-time repository setup is required: add an Actions secret named `J2ME_SDK_URL`. Its value must be a direct HTTPS download URL for a Linux Java ME WTK/SDK archive that includes `cldcapi11.jar`, `midpapi20.jar`, and an executable `preverify`. Use a legally redistributable SDK package and review its licence. Do not commit SDK binaries or credentials into the repository.

After configuring the secret, create a release by pushing a version tag:

```sh
git tag browser-v0.1.0
git push origin browser-v0.1.0
```

GitHub Actions only publishes a Release after the compile, preverification, packaging, and basic JAR/JAD checks succeed. A successful CI build is not a substitute for testing on a physical Nokia C3-00.

## Gateway mode and connection preferences (browser v1.0 source)

The MIDlet now routes entered destinations through the configured gateway instead of attempting modern HTTPS directly from the handset. Configure the gateway in **Settings**. The default Render hostname is a placeholder/example and must be replaced with a reachable legacy-HTTP front door if the handset cannot use TLS.

The Settings screen offers Automatic (Wi-Fi preferred), Wi-Fi only, Mobile data only, and Ask/handset selection. These are saved preferences, not guaranteed bearer controls: standard MIDP 2.0 Generic Connection Framework does not provide a portable API to enumerate, force, or fail over between Wi-Fi and cellular packet-data bearers. The Nokia firmware, Java application access-point settings, and operator configuration select the actual connection. To enforce the selected bearer, a Nokia-specific API/SDK or a handset-level access-point configuration is required. Automatic fallback is therefore not guaranteed by this portable MIDlet.

The app uses the handset's HTTP stack only for the gateway URL. The gateway performs the modern HTTPS origin fetch. If the gateway endpoint redirects the phone to HTTPS, the old handset may still fail; the configured front door must accept plain HTTP from the phone and forward to the cloud service over HTTPS. Plain HTTP is not private: do not send passwords, payment details, or session secrets.
