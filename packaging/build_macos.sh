#!/usr/bin/env bash
# Build, sign, notarize and staple the macOS app and DMG.
#
#   packaging/build_macos.sh
#
# Environment (all optional):
#   FMT_EDITION        basic or pro (default: basic)
#   FMT_VERSION        app version (default: 1.1.0)
#   SIGN_IDENTITY      codesign identity (default: the "Developer ID Application" certificate in the keychain)
#   NOTARY_PROFILE     notarytool keychain profile (default: face-matching-notary)
#   PYTHON             Python with the requirements and PyInstaller installed (default: python3)
#   SKIP_NOTARIZE=1    stop after signing the DMG
#
# The notary profile is created once with:
#   xcrun notarytool store-credentials face-matching-notary --apple-id <id> --team-id <team>
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

export FMT_EDITION="${FMT_EDITION:-basic}"
export FMT_VERSION="${FMT_VERSION:-1.1.0}"
SIGN_IDENTITY="${SIGN_IDENTITY:-Developer ID Application}"
NOTARY_PROFILE="${NOTARY_PROFILE:-face-matching-notary}"
PYTHON="${PYTHON:-python3}"

if [[ "$FMT_EDITION" == pro ]]; then APP_NAME="Face Matching Tool Pro"; TAG="-Pro"; else APP_NAME="Face Matching Tool"; TAG=""; fi
APP="dist/$APP_NAME.app"
DMG="dist/FaceMatchingTool$TAG-$FMT_VERSION-macOS-$(uname -m).dmg"
ENTITLEMENTS="packaging/entitlements.plist"
SIGN=(codesign --force --timestamp --options runtime --sign "$SIGN_IDENTITY")

step() { printf '\n==> %s\n' "$*"; }

step "Building $APP_NAME $FMT_VERSION ($FMT_EDITION)"
export PYINSTALLER_CONFIG_DIR="$ROOT/build/pyinstaller-cache"
"$PYTHON" -m PyInstaller --noconfirm --clean --log-level WARN \
    --workpath build/pyinstaller --distpath dist packaging/face_matching.spec

step "Signing nested binaries"
# Inside-out: every Mach-O file first, the bundle last. PyInstaller emits no nested
# .framework/.app bundles, so the files themselves can be signed in any order.
SIGN_LOG="$(mktemp)"
find "$APP/Contents" -type f ! -path "$APP/Contents/MacOS/*" -print0 |
    while IFS= read -r -d '' f; do if [[ "$(file -b "$f")" == Mach-O* ]]; then printf '%s\0' "$f"; fi; done |
    xargs -0 -n 1 -P 8 "${SIGN[@]}" 2>"$SIGN_LOG" || { cat "$SIGN_LOG"; exit 1; }
echo "$(grep -c 'replacing existing signature' "$SIGN_LOG") binaries signed"

step "Signing the app bundle"
"${SIGN[@]}" --entitlements "$ENTITLEMENTS" "$APP"

step "Verifying the app signature"
codesign --verify --deep --strict --verbose=2 "$APP"
codesign -d --entitlements - --xml "$APP" >/dev/null
spctl -a -vv -t exec "$APP" || echo "(expected before notarization)"

step "Self-test of the signed app (hardened runtime)"
SELF_TEST_DIR="$(mktemp -d)"
(cd "$SELF_TEST_DIR" &&
    "$ROOT/$APP/Contents/MacOS/$APP_NAME" --self-test "$ROOT/tests/data/obama_2009.jpg" "$ROOT/tests/data/obama_2012.jpg")
rm -rf "$SELF_TEST_DIR"

step "Creating $DMG"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
rm -f "$DMG"
hdiutil create -quiet -volname "$APP_NAME" -srcfolder "$STAGE" -fs HFS+ -format UDZO -imagekey zlib-level=9 "$DMG"
codesign --force --timestamp --sign "$SIGN_IDENTITY" "$DMG"
codesign --verify --verbose=2 "$DMG"

if [[ "${SKIP_NOTARIZE:-}" == 1 ]]; then
    step "Skipping notarization: $DMG"
    exit 0
fi

step "Notarizing (this can take several minutes)"
RESULT="$(xcrun notarytool submit "$DMG" --keychain-profile "$NOTARY_PROFILE" --wait --output-format json)"
echo "$RESULT"
STATUS="$(plutil -extract status raw - <<<"$RESULT")"
if [[ "$STATUS" != "Accepted" ]]; then
    xcrun notarytool log "$(plutil -extract id raw - <<<"$RESULT")" --keychain-profile "$NOTARY_PROFILE"
    echo "Notarization failed: $STATUS" >&2
    exit 1
fi

step "Stapling"
xcrun stapler staple "$DMG"
xcrun stapler validate "$DMG"
spctl -a -vv -t open --context context:primary-signature "$DMG"

step "Gatekeeper check of the app inside the DMG"
MOUNT="$(mktemp -d)"
hdiutil attach -quiet -nobrowse -readonly -mountpoint "$MOUNT" "$DMG"
spctl -a -vv -t exec "$MOUNT/$APP_NAME.app"
hdiutil detach -quiet "$MOUNT"

step "Done: $DMG ($(du -h "$DMG" | cut -f1))"
