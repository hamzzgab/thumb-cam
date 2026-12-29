"""Lets the folder itself be started: python src/mac gif PHOTOS"""

import sys
from pathlib import Path


def start():
    sys.path[0] = str(Path(__file__).resolve().parent.parent)  # so the tool is found as one package
    from mac.cli import main

    return main()


if __name__ == '__main__':
    sys.exit(start())
