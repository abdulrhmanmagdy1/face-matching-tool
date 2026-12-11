# PyInstaller spec for the Face Matching Tool desktop app (macOS .app, Windows onedir).
#
#   pyinstaller packaging/face_matching.spec
#
# FMT_ENTRY   entry script relative to the repository root (default: desktop/app_basic.py)
# FMT_VERSION version string embedded in the app (default: 1.0.0)
# The face models are taken from $FMT_MODELS_DIR or the user cache, and downloaded
# there first if missing (see core/models.py).

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))
from core.models import MODELS, ensure_models  # noqa: E402

APP_NAME = "Face Matching Tool"
BUNDLE_ID = "com.facematchingtool.desktop"
ENTRY = os.environ.get("FMT_ENTRY", "desktop/app_basic.py")
VERSION = os.environ.get("FMT_VERSION", "1.0.0")

models_dir = ensure_models()
datas = collect_data_files("customtkinter") + [(str(models_dir / name), "models") for name in MODELS]

a = Analysis(
    [str(ROOT / ENTRY)],
    pathex=[str(ROOT)],
    datas=datas,
    runtime_hooks=[str(Path(SPECPATH) / "rthook_self_test.py")],
    # Not used by the desktop app; keeps them out if they are installed in the build env.
    excludes=[
        "fastapi", "starlette", "uvicorn", "pydantic", "multipart",
        "matplotlib", "scipy", "pandas", "IPython", "pytest", "setuptools",
    ],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name=APP_NAME,
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name=APP_NAME, upx=False)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name=f"{APP_NAME}.app",
        bundle_identifier=BUNDLE_ID,
        version=VERSION,
        info_plist={
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "NSHighResolutionCapable": True,
            "NSCameraUsageDescription": "The camera is used to capture a face photo for comparison.",
            "LSMinimumSystemVersion": "11.0",
        },
    )
