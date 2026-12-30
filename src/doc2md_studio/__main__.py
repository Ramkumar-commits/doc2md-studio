"""Package entry point: launches GUI without args, or CLI when args are given."""

from __future__ import annotations

import sys


def main() -> int:
    if len(sys.argv) <= 1:
        from doc2md_studio.ui.app_window import launch_app

        launch_app()
        return 0
    from doc2md_studio.cli import main as cli_main

    return cli_main(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
