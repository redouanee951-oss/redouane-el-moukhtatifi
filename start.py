"""Local starter for an extracted release. Installs only in this project's private environment."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def main():
    print("REDOUANE EL MOUKHTATIFI | Local browser launcher")
    if sys.version_info < (3, 11):  # noqa: UP036 - this launcher also runs before installation
        print("Please install Python 3.11 or later, then run this launcher again.")
        return 1
    if not (ROOT / "pyproject.toml").is_file() or not (ROOT / "agent" / "web" / "index.html").is_file():
        print("Extract the entire ZIP file before starting.")
        return 1
    os.chdir(ROOT)
    marker = ENV / ".rem-1.1.0"
    if not PYTHON.is_file() or not marker.exists():
        print("First run: Python packages will be installed inside this folder (.venv).")
        if input("Install and start? [y/N] ").strip().lower() not in {"y", "yes", "oui", "نعم"}:
            return 0
        if not PYTHON.exists():
            subprocess.run([sys.executable, "-m", "venv", str(ENV)], check=True)
        subprocess.run(
            [str(PYTHON), "-m", "pip", "install", "--disable-pip-version-check", "-e", "."], check=True
        )
        marker.write_text("Local dependencies installed.\n", encoding="utf-8")
    return subprocess.call([str(PYTHON), "-m", "agent", "--open"])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
    except (OSError, subprocess.CalledProcessError, EOFError) as exc:
        print("Could not start. Check Python, network and folder permissions.", exc)
        sys.exit(1)
