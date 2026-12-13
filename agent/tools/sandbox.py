"""Opt-in Linux runner. No subprocess ever receives untrusted code outside bubblewrap.

Supported target: a Debian-family x86_64 host with user namespaces, libseccomp and the
system CPython runtime. There is deliberately no compatibility fallback to normal Python.
"""

import asyncio
import ctypes as c
import errno
import os
import platform
import shutil
import tempfile
from pathlib import Path

from agent.core import Problem

PYTHON = Path("/usr/bin/python3")
LIB = Path("/lib/x86_64-linux-gnu")
LOADER = Path("/lib64/ld-linux-x86-64.so.2")
DEPS = ["libc.so.6", "libm.so.6", "libz.so.1", "libexpat.so.1", "libbz2.so.1.0", "liblzma.so.5"]


def available() -> bool:
    return bool(
        platform.system() == "Linux"
        and platform.machine() == "x86_64"
        and os.geteuid() != 0
        and PYTHON.is_file()
        and LOADER.is_file()
        and (LIB / "libseccomp.so.2").is_file()
        and shutil.which("bwrap")
        and shutil.which("prlimit")
    )


def _filter(stream):
    """Export a fail-closed allowlist of syscalls for a single isolated interpreter."""
    so = c.CDLL(str(LIB / "libseccomp.so.2"))
    so.seccomp_init.argtypes = [c.c_uint32]
    so.seccomp_init.restype = c.c_void_p
    so.seccomp_release.argtypes = [c.c_void_p]
    so.seccomp_rule_add.argtypes = [c.c_void_p, c.c_uint32, c.c_int, c.c_uint]
    so.seccomp_syscall_resolve_name.argtypes = [c.c_char_p]
    so.seccomp_export_bpf.argtypes = [c.c_void_p, c.c_int]
    profile = so.seccomp_init(0x00050000 | errno.EPERM)
    if not profile:
        raise Problem("sandbox_unavailable", 403)
    allowed = """execve exit_group exit read readv write writev pread64 openat close close_range newfstatat
        stat statx fstat lstat lseek getdents64 getcwd readlink readlinkat faccessat faccessat2 access
        fcntl ioctl dup dup2 dup3 chdir umask getuid geteuid getgid getegid getpid gettid getppid uname
        rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack arch_prctl getrandom prlimit64 getrlimit
        clock_gettime clock_nanosleep nanosleep gettimeofday times sched_getaffinity getrusage rseq
        set_robust_list set_tid_address futex mmap mprotect madvise mremap munmap brk""".split()
    try:
        for name in allowed:
            call = so.seccomp_syscall_resolve_name(name.encode())
            if call < 0 or so.seccomp_rule_add(profile, 0x7FFF0000, call, 0) != 0:
                raise Problem("sandbox_unavailable", 403)
        if so.seccomp_export_bpf(profile, stream.fileno()) != 0:
            raise Problem("sandbox_unavailable", 403)
        stream.seek(0)
    finally:
        so.seccomp_release(profile)


def _arguments(fd):
    stdlib = Path("/usr/lib") / PYTHON.resolve().name
    binds = []
    for path in [PYTHON, stdlib, LOADER, *(LIB / lib for lib in DEPS)]:
        if not path.exists():
            raise Problem("sandbox_unavailable", 403)
        binds.extend(["--ro-bind", str(path), str(path)])
    # RLIMIT_NPROC on the launcher counts every thread of the host user, including
    # model threads. Instead forbid all fork/clone calls in the guest's allowlist.
    return [
        shutil.which("prlimit"),
        "--cpu=2",
        "--as=201326592",
        "--fsize=32768",
        "--nofile=64",
        "--core=0",
        "--",
        shutil.which("bwrap"),
        "--unshare-all",
        "--unshare-user",
        "--disable-userns",
        "--as-pid-1",
        "--unshare-net",
        "--unshare-pid",
        "--die-with-parent",
        "--new-session",
        "--clearenv",
        "--cap-drop",
        "ALL",
        *binds,
        "--size",
        "4194304",
        "--tmpfs",
        "/tmp",
        "--chdir",
        "/tmp",
        "--remount-ro",
        "/",
        "--seccomp",
        str(fd),
        "--",
        str(PYTHON),
        "-I",
        "-S",
        "-B",
        "-X",
        "utf8",
        "-",
    ]


async def run_python(code: str):
    if not available():
        raise Problem("sandbox_unavailable", 403)
    if len(code.encode()) > 24_000:
        raise Problem("code_too_long", 422)
    try:
        with tempfile.TemporaryFile() as rules, tempfile.TemporaryFile() as output:
            _filter(rules)
            proc = await asyncio.create_subprocess_exec(
                *_arguments(rules.fileno()),
                stdin=asyncio.subprocess.PIPE,
                stdout=output,
                stderr=asyncio.subprocess.STDOUT,
                pass_fds=(rules.fileno(),),
                env={"PATH": "/usr/bin:/bin"},
                cwd="/",
                start_new_session=True,
            )
            try:
                await asyncio.wait_for(proc.communicate(code.encode()), timeout=5)
            finally:
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()
            output.seek(0)
            value = output.read(8192).decode("utf-8", "replace")
            if proc.returncode and value.startswith(("bwrap:", "prlimit:", "/usr/bin/python3: error")):
                raise Problem("sandbox_unavailable", 403)
            return proc.returncode, value
    except TimeoutError as e:
        raise Problem("sandbox_timeout", 408) from e
    except (OSError, AttributeError) as e:
        raise Problem("sandbox_unavailable", 403) from e
