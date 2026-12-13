#!/usr/bin/env python3
"""Runs a command with a time limit and kills its whole process group when the limit is reached.

Usage: run_with_timeout.py <seconds> <command> [arguments...]. Exit 124 on timeout, like GNU timeout, which
macOS does not ship. Killing the group also stops child processes (e.g. Gradle) that keep the output open.
"""
import os
import signal
import subprocess
import sys


def main():
    limit, command = float(sys.argv[1]), sys.argv[2:]
    process = subprocess.Popen(command, start_new_session=True)
    try:
        return process.wait(timeout=limit)
    except subprocess.TimeoutExpired:
        for sig, grace in ((signal.SIGTERM, 5), (signal.SIGKILL, 5)):
            try:
                os.killpg(process.pid, sig)
            except ProcessLookupError:
                break
            try:
                process.wait(timeout=grace)
                break
            except subprocess.TimeoutExpired:
                continue
        return 124


if __name__ == "__main__":
    sys.exit(main())
