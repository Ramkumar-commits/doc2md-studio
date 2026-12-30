"""Build standalone Doc2MDStudio.exe using PyInstaller."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENTRY_SCRIPT = ROOT / "src" / "doc2md_studio" / "__main__.py"


def main() -> int:
    try:
        import PyInstaller.__main__ as pyinstaller_main
    except ImportError:
        print(
            "PyInstaller is not installed. Run: pip install -e .[build]",
            file=sys.stderr,
        )
        return 1

    dist_dir = ROOT / "dist"
    build_dir = ROOT / "build"
    if dist_dir.exists():
        shutil.rmtree(dist_dir)
    if build_dir.exists():
        shutil.rmtree(build_dir)

    pyinstaller_main.run(
        [
            str(ENTRY_SCRIPT),
            "--name=Doc2MDStudio",
            "--onefile",
            "--noconsole",
            "--clean",
            f"--paths={ROOT / 'src'}",
            f"--distpath={dist_dir}",
            f"--workpath={build_dir}",
            f"--specpath={build_dir}",
        ]
    )
    print(f"Built standalone executable: {dist_dir / 'Doc2MDStudio.exe'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
