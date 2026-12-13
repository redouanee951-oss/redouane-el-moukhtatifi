"""Download the locked Android/Python dependencies before the isolated pip step."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
DEST = ROOT / "build" / "wheels"


def download(item):
    name, (url, expected) = item
    destination = DEST / name
    if destination.is_file() and hashlib.sha256(destination.read_bytes()).hexdigest() == expected:
        return
    with urlopen(url, timeout=90) as res:
        data = res.read(16_000_000)
    if hashlib.sha256(data).hexdigest() != expected:
        raise RuntimeError(f"Checksum mismatch: {name}")
    tempfile = destination.with_suffix(".partial")
    tempfile.write_bytes(data)
    tempfile.replace(destination)


def main():
    lock = {}
    for row in (ROOT / "wheels.lock").read_text(encoding="utf8").splitlines():
        digest, url = row.split()
        parsed = urlsplit(url)
        name = Path(parsed.path).name
        if (
            parsed.hostname not in {"files.pythonhosted.org", "pypi.flet.dev"}
            or parsed.scheme != "https"
            or name in lock
            or not name.endswith(".whl")
            or len(digest) != 64
        ):
            raise ValueError("Invalid dependency in wheels.lock")
        lock[name] = (url, digest)
    DEST.mkdir(parents=True, exist_ok=True)
    for old in DEST.glob("*.whl"):
        if old.name not in lock:
            old.unlink()
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(download, lock.items()))
    print(f"Checked SHA-256 for all {len(lock)} wheels.")


if __name__ == "__main__":
    main()
