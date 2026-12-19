#!/usr/bin/env python3
"""Prints the building blocks of the Java code, one per line as "<name> <folder>": the direct sub-packages of
the base package (Gradle `group`) that hold production code. scripts/architecture/arc42.py requires each one
to appear in a diagram, so the design is updated before the code.
"""
import os
import re

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
GROUP = re.compile(r"""^\s*group\s*=\s*["']([\w.]+)["']""", re.M)


def base_package():
    for name in ("build.gradle", "build.gradle.kts"):
        try:
            with open(os.path.join(ROOT, name), encoding="utf-8") as handle:
                match = GROUP.search(handle.read())
        except OSError:
            continue
        if match:
            return match.group(1)
    return None


def has_java(folder):
    return any(name.endswith(".java") for _, _, files in os.walk(folder) for name in files)


def main():
    package = base_package()
    if not package:
        return
    base = os.path.join(ROOT, "src", "main", "java", *package.split("."))
    if not os.path.isdir(base):
        return
    for name in sorted(os.listdir(base)):
        folder = os.path.join(base, name)
        if os.path.isdir(folder) and has_java(folder):
            print(name, os.path.relpath(folder, ROOT).replace(os.sep, "/"))


if __name__ == "__main__":
    main()
