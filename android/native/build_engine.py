"""Build a CPU-only, static dependency graph for two Android ABIs; no model downloads."""

import hashlib
import os
import shutil
import subprocess
import tarfile
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
BUILD = ROOT.parent / "build"
CACHE = Path(os.environ.get("REM_NATIVE_WORK", BUILD / "inference")).resolve()
NDK = Path(
    os.environ.get("ANDROID_NDK_HOME", Path(os.environ.get("ANDROID_HOME", "")) / "ndk/28.2.13676358")
).resolve()
ARTIFACT = "https://files.pythonhosted.org/packages/6c/50/e3eba8a25c3927659da15d80bdc3f5ce8692f4f7cda16eeabde5185e1164/llama_cpp_python-0.3.38.tar.gz"
DIGEST = "0570c9736b5e2a239b651da18687238eeba7fc2369dcdfd8cbb009dc1321e23f"
PREFIX = "llama_cpp_python-0.3.38/vendor/llama.cpp"


def fetch():
    CACHE.mkdir(exist_ok=True, parents=True)
    path = CACHE / "llama.tar.gz"
    if not path.exists():
        tmp = CACHE / "llama.partial"
        with urlopen(ARTIFACT, timeout=120) as response, tmp.open("wb") as out:
            shutil.copyfileobj(response, out, 1024**2)
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != DIGEST:
            tmp.unlink()
            raise RuntimeError("llama.cpp source checksum mismatch")
        tmp.replace(path)
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != DIGEST:
            raise RuntimeError("Cached llama.cpp source checksum mismatch")
    src = CACHE / PREFIX
    stamp = CACHE / ".source-digest"
    if not stamp.is_file() or stamp.read_text() != DIGEST or not (src / "include/llama.h").exists():
        if src.exists():
            shutil.rmtree(src)
        with tarfile.open(path) as package:
            regular = (
                x
                for x in package
                if x.name.startswith(PREFIX + "/") and "/.git/" not in x.name and x.isfile()
            )
            package.extractall(CACHE, members=regular, filter="data")
        stamp.write_text(DIGEST)
    return src


def main():
    toolchain = NDK / "build/cmake/android.toolchain.cmake"
    if not toolchain.exists():
        raise SystemExit("Set ANDROID_NDK_HOME to Android NDK r28c")
    src = fetch()
    jobs = os.environ.get("REM_JOBS", "2")
    for abi in ("x86_64", "arm64-v8a"):
        where = CACHE / f"cmake-{abi}"
        subprocess.run(
            [
                "cmake",
                "-S",
                str(ROOT),
                "-B",
                str(where),
                f"-DCMAKE_TOOLCHAIN_FILE={toolchain}",
                "-DCMAKE_BUILD_TYPE=Release",
                "-DANDROID_PLATFORM=android-26",
                f"-DANDROID_ABI={abi}",
                "-DANDROID_STL=c++_static",
                "-DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON",
                "-DCMAKE_C_FLAGS_RELEASE=-O3 -DNDEBUG",
                "-DCMAKE_CXX_FLAGS_RELEASE=-O2 -DNDEBUG",
                f"-DREM_LLAMA_SRC={src}",
            ],
            check=True,
        )
        subprocess.run(
            ["cmake", "--build", str(where), "--target", "rem_infer", "--parallel", jobs], check=True
        )
        dest = BUILD / "model-libs" / abi / "librem_infer.so"
        dest.parent.mkdir(parents=True, exist_ok=True)
        strip = next((NDK / "toolchains/llvm/prebuilt").glob("*/bin/llvm-strip*"))
        subprocess.run(
            [str(strip), "--strip-unneeded", str(where / "librem_infer.so"), "-o", str(dest)], check=True
        )
        print("Ready", abi, dest.stat().st_size, flush=True)


if __name__ == "__main__":
    main()
