"""Identify this repository's local gate environment without logging its contents."""

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from importlib.metadata import distributions


def main() -> None:
    inputs = {
        "python": (sys.executable, sys.version, platform.platform()),
        "git": (shutil.which("git"), subprocess.check_output(["git", "--version"], text=True)),
        "packages": sorted((dist.name, dist.version) for dist in distributions()),
        "settings": {
            key: os.getenv(key)
            for key in ("PYTHONPATH", "PYTEST_ADDOPTS", "PYTEST_DISABLE_PLUGIN_AUTOLOAD", "MYPYPATH")
        },
    }
    print(hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest())


if __name__ == "__main__":
    main()
