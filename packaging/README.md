# Packaging

The desktop app is frozen with PyInstaller from a single spec,
`face_matching.spec`, which bundles the face models into `models/` inside the
app. At runtime `core/models.py` finds them there before looking in the user
cache.

| Variable      | Meaning                                      | Default                |
|---------------|----------------------------------------------|------------------------|
| `FMT_ENTRY`   | Entry script, relative to the repository root | `desktop/app_basic.py` |
| `FMT_VERSION` | Version embedded in the app                   | `1.0.0`                |

When the models are not in `$FMT_MODELS_DIR` or `~/.face-matching-tool/models`,
the spec downloads and verifies them first.

## macOS (signed and notarized DMG)

You need Xcode command line tools, a "Developer ID Application" certificate in
the login keychain, and a notarytool keychain profile. Create the profile once:

```bash
xcrun notarytool store-credentials face-matching-notary \
    --apple-id <apple-id> --team-id <team-id>
```

Then build:

```bash
pip install -r requirements.txt
packaging/build_macos.sh
```

The script builds the app, signs every nested binary and then the bundle
(hardened runtime, `entitlements.plist`), verifies the signature, runs a
headless self-test of the signed app, creates and signs the DMG, notarizes it,
staples the ticket and checks the result with Gatekeeper. The output is
`dist/FaceMatchingTool-<version>-macOS-<arch>.dmg`.

You can override the defaults with `SIGN_IDENTITY`, `NOTARY_PROFILE`, `PYTHON`
and `SKIP_NOTARIZE=1`.

The app is built for the architecture of the build machine (`arm64` on Apple
silicon). On Intel Macs, run the app from source or use the web app.

## Windows (GitHub Actions)

`.github/workflows/build-windows.yml` builds a onedir app on `windows-latest`
and smoke-tests the frozen executable on a matching pair and a non-matching
pair. It uploads `FaceMatchingTool-<version>-Windows-x64.zip` as an artifact.
On a `v*` tag it also attaches the zip to the GitHub Release. It runs on tags,
on pull requests that touch the app or packaging, and manually from the Actions
tab, where you can choose the entry script.

To build locally on Windows:

```powershell
pip install -r requirements.txt
pyinstaller --noconfirm packaging/face_matching.spec
```

The Windows build is not code-signed, so SmartScreen may ask for confirmation
on first launch ("More info" → "Run anyway").

## Self-test

Every build can run a headless check that skips the GUI:

```bash
"dist/Face Matching Tool.app/Contents/MacOS/Face Matching Tool" --self-test img1.jpg img2.jpg
"dist\Face Matching Tool\Face Matching Tool.exe" --self-test img1.jpg img2.jpg
```

The exit code is 0 for Match, 1 for No Match and 2 for an error, including
models that did not load from the bundle. The result is also written to
`self-test.txt` in the current directory.

## Release

1. Tag the release: `git tag v1.0.0 && git push origin v1.0.0`. CI builds the
   Windows zip and attaches it to the release.
2. Build the DMG locally with `FMT_VERSION=1.0.0 packaging/build_macos.sh`.
3. Upload it: `gh release upload v1.0.0 dist/FaceMatchingTool-1.0.0-macOS-arm64.dmg`.
