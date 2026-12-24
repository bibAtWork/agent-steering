#!/usr/bin/env python3
"""Prints the building blocks of the Python code, one per line as "<name> <folder>": the direct sub-packages of
the root package (tests/architecture/importlinter.ini) that hold production code. scripts/architecture/arc42.py
requires each one in a diagram.
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verify import ROOT, root_package  # noqa: E402


def main():
    package = root_package()
    base = os.path.join(ROOT, "src", package)
    if not package or not os.path.isdir(base):
        return
    for name in sorted(os.listdir(base)):
        folder = os.path.join(base, name)
        if os.path.isdir(folder) and any(
                file.endswith(".py") and file != "__init__.py" for _, _, files in os.walk(folder) for file in files):
            print(name, f"src/{package}/{name}")


if __name__ == "__main__":
    main()
