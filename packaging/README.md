# Packaging

The desktop app is frozen with PyInstaller from a single spec,
`face_matching.spec`, which bundles the face models into `models/` inside the
app. At runtime `core/models.py` finds them there before looking in the user
cache.

| Variable      | Meaning                                      | Default                |
|---------------|----------------------------------------------|------------------------|
| `FMT_EDITION` | `basic` (`desktop/app_basic.py`) or `pro` (`desktop/app_pro.py`, built as "Face Matching Tool Pro") | `basic` |
| `FMT_VERSION` | Version embedded in the app | `1.1.0` |

The two editions have different app names, bundle IDs and installer IDs, so
they can be installed side by side.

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
`dist/FaceMatchingTool-<version>-macOS-<arch>.dmg`, or
`dist/FaceMatchingTool-Pro-<version>-macOS-<arch>.dmg` with `FMT_EDITION=pro`.

You can override the defaults with `SIGN_IDENTITY`, `NOTARY_PROFILE`, `PYTHON`
and `SKIP_NOTARIZE=1`.

The app is built for the architecture of the build machine (`arm64` on Apple
silicon). On Intel Macs, run the app from source or use the web app.

## Windows (GitHub Actions)

`.github/workflows/build-windows.yml` builds both editions as onedir apps on `windows-latest`,
packs it into an installer (`packaging/windows_installer.iss`, Inno Setup) and a
portable zip, installs it silently and smoke-tests the installed executable on a
matching pair and a non-matching pair. It uploads
`FaceMatchingTool-windows-setup.exe` and `FaceMatchingTool-windows.zip` (basic) and
`FaceMatchingTool-Pro-windows-setup.exe` and `FaceMatchingTool-Pro-windows.zip` (pro)
as artifacts. On a `v*` tag it also attaches all four to a draft GitHub Release. It runs on tags,
on pull requests that touch the app or packaging, and manually from the Actions tab.

The installer installs per user by default (`%LOCALAPPDATA%\Programs`, no admin
rights), with a Start-menu shortcut, an optional desktop shortcut and an entry in
Installed apps for uninstalling. The zip is for PCs where installing is blocked.

To build locally on Windows:

```powershell
pip install -r requirements.txt
pyinstaller --noconfirm packaging/face_matching.spec
```

The Windows build is not code-signed, so SmartScreen may ask for confirmation
on first launch ("More info" → "Run anyway").

## App icon

`assets/icon.svg` is the logo. `assets/icon.ico` (Windows) and
`assets/icon.icns` (macOS) are generated from it with
`python packaging/make_icon.py`, which draws the same shapes with Pillow; keep
the two in sync when the logo changes.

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

Release assets keep the same names in every version, so links to
`releases/latest/download/<name>` always point to the newest build:
`FaceMatchingTool-mac.dmg`, `FaceMatchingTool-windows-setup.exe` and
`FaceMatchingTool-windows.zip` for the basic edition, and the same names with
`FaceMatchingTool-Pro-` for the Pro edition.

1. Tag the release: `git tag v1.1.0 && git push origin v1.1.0`. The tag must
   match `core.__version__`, or the Windows build fails. CI builds the Windows
   installers and zips and attaches them to a draft release.
2. Build both DMGs locally from the tag commit with
   `FMT_VERSION=1.1.0 packaging/build_macos.sh` and
   `FMT_EDITION=pro FMT_VERSION=1.1.0 packaging/build_macos.sh`.
3. Upload them under the stable names (renaming does not affect notarization):
   `cp dist/FaceMatchingTool-1.1.0-macOS-arm64.dmg dist/FaceMatchingTool-mac.dmg`,
   `cp dist/FaceMatchingTool-Pro-1.1.0-macOS-arm64.dmg dist/FaceMatchingTool-Pro-mac.dmg`,
   then `gh release upload v1.1.0 dist/FaceMatchingTool-mac.dmg dist/FaceMatchingTool-Pro-mac.dmg`.
4. Publish the release: `gh release edit v1.1.0 --draft=false`.
