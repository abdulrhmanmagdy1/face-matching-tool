# PyInstaller runtime hook: headless self-test of the frozen app, used by CI and release checks.
#
#   "Face Matching Tool" --self-test IMAGE1 IMAGE2
#
# Exit code: 0 = Match, 1 = No Match, 2 = error. The GUI never starts.
# Windowed builds have no console, so the result is also written to self-test.txt
# in the current directory.

import sys

if len(sys.argv) == 4 and sys.argv[1] == "--self-test":
    import contextlib
    import traceback
    from pathlib import Path

    def _self_test():
        from core import FaceMatcher
        from core.models import find_models_dir

        models = find_models_dir()
        bundled = Path(sys._MEIPASS) / "models"
        if models != bundled:
            return 2, f"models resolved to {models}, expected bundled {bundled}"
        r = FaceMatcher().compare(sys.argv[2], sys.argv[3])
        return (0 if r["match"] else 1), f"match={r['match']} similarity={r['similarity']:.4f}"

    try:
        code, text = _self_test()
    except Exception:
        code, text = 2, traceback.format_exc()
    with contextlib.suppress(OSError):  # e.g. a read-only working directory; the exit code still counts
        Path("self-test.txt").write_text(text + "\n", encoding="utf-8")
    if sys.stdout:
        print(text)
    sys.exit(code)
