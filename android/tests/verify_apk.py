"""Verify a signed local release using only Android Build Tools and Python 3.13."""

import argparse
import hashlib
import io
import struct
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def inspect_native(data, abi):
    assert data[:6] == b"\x7fELF\x02\x01", "not a 64-bit little endian ELF"
    cpu = struct.unpack_from("<H", data, 18)[0]
    assert cpu == {"arm64-v8a": 183, "x86_64": 62}[abi], abi
    ph_offset = struct.unpack_from("<Q", data, 32)[0]
    size, count = struct.unpack_from("<HH", data, 54)
    alignments = [
        struct.unpack_from("<Q", data, off + 48)[0]
        for off in range(ph_offset, ph_offset + size * count, size)
        if struct.unpack_from("<I", data, off)[0] == 1
    ]
    assert alignments and min(alignments) >= 16384, "one or more load segments have sub-16KiB alignment"


def verify(path):
    def tool(*args):
        return subprocess.check_output([*args, str(path)], text=True)

    signature = tool("apksigner", "verify", "--verbose", "--print-certs")
    for number in (2, 3):
        assert f"Verified using v{number} scheme (APK Signature Scheme v{number}): true" in signature
    tool("zipalign", "-c", "-P", "16", "4")
    labels = tool("aapt", "dump", "badging")
    assert "package: name='com.redouane.elmoukhtatifi'" in labels
    assert "application-debuggable" not in labels
    assert "launchable-activity: name='com.redouane.elmoukhtatifi.MainActivity'" in labels
    assert "sdkVersion:'26'" in labels and "targetSdkVersion:'36'" in labels
    assert [line for line in labels.splitlines() if line.startswith("uses-permission")] == [
        "uses-permission: name='android.permission.INTERNET'"
    ]
    abis = ["arm64-v8a", "x86_64"]
    count = 0
    with zipfile.ZipFile(path) as package:
        assert package.testzip() is None
        for source in (ROOT / "agent/web", ROOT / "android/app/src/main/assets"):
            for f in source.rglob("*"):
                if f.is_file():
                    name = "assets/" + f.relative_to(source).as_posix()
                    assert package.read(name) == f.read_bytes(), name
        assert not any(
            name.endswith((".jks", ".keystore", ".p12", ".sqlite", ".sqlite3", ".env", ".key", ".db"))
            for name in package.namelist()
        )
        for abi in abis:
            assert f"lib/{abi}/libpython3.13.so" in package.namelist()
            engine = package.read(f"lib/{abi}/librem_infer.so")
            assert all(name in engine for name in (b"rem_infer", b"rem_job", b"rem_stop", b"rem_free"))
        for name in package.namelist():
            if name.endswith(".so"):
                abi = next(abi for abi in abis if abi in name)
                inspect_native(package.read(name), abi)
                count += 1
            elif name.endswith(".imy"):
                with zipfile.ZipFile(io.BytesIO(package.read(name))) as bundle:
                    assert bundle.testzip() is None
                    if name.endswith("app.imy"):
                        entry = {"rem_mobile.pyc","rem_infer.pyc","rem_download.pyc","rem_catalog.pyc"}
                        assert entry.issubset(bundle.namelist())
                        assert "agent/agents/brain.pyc" in bundle.namelist()
                        assert all(
                            n.startswith("agent/") or n in entry for n in bundle.namelist()
                        )
                    for item in bundle.namelist():
                        if item.endswith(".so"):
                            abi = next(abi for abi in abis if abi in name)
                            inspect_native(bundle.read(item), abi)
                            count += 1
    print(f"Signed v2/v3, SDK 26–36 target, two ABIs, {count} ELF libraries (16 KiB alignment)")
    print("SHA-256:", hashlib.sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("apk", type=Path)
    verify(parser.parse_args().apk)
