"""`python -m holdem`과 exe의 진입점."""

import sys

from holdem.ui.app import run


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
