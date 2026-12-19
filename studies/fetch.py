"""Download only the pinned study inputs into a separate data directory."""

import hashlib
import subprocess
import sys
from pathlib import Path

from gridmargin.check import read

from .holdout import SOURCES


def main(folder):
    pins = read(Path(__file__).with_name("pins.json"))
    for name, (root, files) in SOURCES.items():
        (folder / name).mkdir(parents=True, exist_ok=True)
        for f in files:
            target = folder / name / f
            data = (
                target.read_bytes()
                if target.exists()
                else subprocess.check_output(
                    [
                        "curl",
                        "-fsSL",
                        "https://raw.githubusercontent.com/" + root + "/" + f,
                    ]
                )
            )
            if hashlib.sha256(data).hexdigest() != pins[name][f]:
                raise ValueError(f"unexpected bytes for {target}")
            if not target.exists():
                with target.open("xb") as out:
                    out.write(data)
            print("checked", target)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
