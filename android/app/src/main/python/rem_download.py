"""Consent-only transfer of immutable, allowlisted weights to app-private storage.

A single foreground transfer; no user URL, chat, model service, key, cookie or
mobile database is passed to the host. A .part file is NEVER opened by llama.cpp.
"""

import asyncio
import hashlib
import os
import shutil
from contextlib import suppress
from pathlib import Path

import httpx
from rem_catalog import WEIGHTS, Weight

from agent.core import Problem

BLOCK = 32 * 1024**2
RESERVE = 50 * 1024**2


def _host(url: httpx.URL):
    # Xet and LFS may issue signed URLs. Never log or expose the query string.
    return (
        url.scheme == "https"
        and not url.userinfo
        and url.port in (None, 443)
        and (url.host == "huggingface.co" or url.host.endswith((".hf.co", ".huggingface.co")))
    )


def _hash(path: Path):
    with path.open("rb") as stream:
        if stream.read(4) != b"GGUF":
            return ""
        stream.seek(0)
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _size(file: Path):
    return file.stat().st_size if file.is_file() and not file.is_symlink() else 0


class Downloads:
    def __init__(self, root: Path, *, pins=None, transport=None, device=None):
        self.directory = root / "weights"
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.pins = WEIGHTS if pins is None else pins
        self.transport = transport
        self.device = device
        self.task = None
        self.state = None
        self.known = {}

    def find(self, key: str) -> Weight:
        if key not in self.pins:
            raise Problem("model_not_found", 404)
        return self.pins[key]

    def path(self, item: Weight, *, partial=False) -> Path:
        # Content addressed. Never interpolate user- or network-provided file names.
        return self.directory / (item.sha256 + (".part" if partial else ".gguf"))

    def ready(self, item: Weight):
        return _size(self.path(item)) == item.size

    def validate(self, key):
        item = self.find(key)
        if not self.ready(item):
            raise Problem("model_not_installed", 409)
        return item

    def space(self):
        fn = getattr(self.device, "freeStorage", None)
        if fn is not None:
            try:
                val = int(fn())
                if val > 0:
                    return val
            except Exception:
                pass
        try:
            return shutil.disk_usage(self.directory).free
        except OSError:
            return 0

    def rows(self):
        return [
            {
                "id": it.id, "name": it.name, "use": it.use, "ram": it.ram, "repo": it.repo,
                "license": it.license, "quant": it.quant, "size": it.size, "sha256": it.sha256,
                "installed": self.ready(it), "partial": _size(self.path(it, partial=True)),
            }
            for it in self.pins.values()
        ]

    async def checked_file(self, item: Weight):
        file = self.path(item)
        if not self.ready(item):
            raise Problem("model_not_installed", 409)
        stamp = file.stat().st_mtime_ns
        if self.known.get(item.id) != stamp:
            # Verify the first time the private file is loaded in each process.
            if await asyncio.to_thread(_hash, file) != item.sha256:
                file.unlink(missing_ok=True)
                raise Problem("model_checksum", 422)
            self.known[item.id] = stamp
        return file

    def remove(self, key):
        if self.task and self.state["id"] == key:
            raise Problem("model_transfer_busy", 409)
        item = self.find(key)
        self.known.pop(key, None)
        try:
            self.path(item).unlink(missing_ok=True)
            self.path(item, partial=True).unlink(missing_ok=True)
        except OSError as err:
            raise Problem("storage_error", 503) from err
        if self.state and self.state["id"] == key:
            self.state = None

    def start(self, key, finished):
        if self.task:
            raise Problem("model_transfer_busy", 409)
        item = self.find(key)
        if self.ready(item):
            raise Problem("model_already_installed", 409)
        partial = self.path(item, partial=True)
        current = _size(partial)
        if partial.is_symlink() or current > item.size:
            partial.unlink()
            current = 0
        free = self.space()
        if free > 0 and free < item.size - current + RESERVE:
            raise Problem("model_storage_low", 409)
        self.state = {"id":key,"size":item.size,"done":current,"phase":"download","error":None}
        self.task = asyncio.create_task(self._transfer(item, partial, finished))
        return dict(self.state)

    async def pause(self, key=None):
        if self.task is not None and (not key or self.state["id"] == key):
            task = self.task
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            # A task cancelled before its first event-loop turn didn't enter finally.
            if self.task is task:
                self.state["phase"] = "paused"
                self.task = None
        return self.state

    async def _block(self, client, item, partial):
        first = _size(partial)
        last = min(first + BLOCK, item.size) - 1
        url = httpx.URL(item.url)
        for _ in range(6):
            if not _host(url):
                raise Problem("model_redirect", 502)
            client.cookies.clear()
            async with client.stream("GET", url, headers={"Range":f"bytes={first}-{last}"}) as res:
                if res.is_redirect and res.headers.get("location"):
                    url = url.join(res.headers["location"])
                    continue
                if res.status_code in (401, 403, 404, 410):
                    raise Problem("model_link_expired", 502)
                if res.status_code == 429:
                    raise Problem("model_rate", 429)
                if res.headers.get("content-encoding", "identity").lower() != "identity":
                    raise Problem("model_download_error", 502)
                if res.status_code == 206:
                    if res.headers.get("content-range") != f"bytes {first}-{last}/{item.size}":
                        raise Problem("model_bad_range", 502)
                elif res.status_code == 200 and first == 0:
                    last = item.size - 1
                elif res.status_code == 200:
                    raise Problem("model_bad_range", 502)
                else:
                    raise Problem("model_download_error", 502)
                if res.headers.get("content-length",str(last - first + 1)) != str(last - first + 1):
                    raise Problem("model_bad_range", 502)
                with partial.open("ab") as fp:
                    if fp.tell() != first:
                        raise Problem("model_bad_range", 502)
                    async for chunk in res.aiter_bytes(128 * 1024):
                        if fp.tell() + len(chunk) > last + 1:
                            raise Problem("model_bad_range", 502)
                        fp.write(chunk)
                        self.state["done"] = fp.tell()
                        await asyncio.sleep(0)
                    if fp.tell() != last + 1:
                        raise Problem("model_download_error", 502)
                return
        raise Problem("model_redirect", 502)

    async def _transfer(self, item, partial, finished):
        try:
            # Keep partial bytes on connection loss. A restart requests only missing bytes.
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(60.0, connect=20.0), follow_redirects=False, trust_env=False,
                headers={"User-Agent":"REDOUANE-EL-MOUKHTATIFI/1.1 (Android GGUF downloader)",
                         "Accept-Encoding":"identity"}, transport=self.transport,
            ) as client:
                attempts = 0
                while _size(partial) < item.size:
                    try:
                        await self._block(client, item, partial)
                        attempts = 0
                    except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError):
                        attempts += 1
                        if attempts > 2:
                            raise
                        await asyncio.sleep(2**attempts)
            self.state["phase"] = "verify"
            if _size(partial) != item.size or await asyncio.to_thread(_hash, partial) != item.sha256:
                partial.unlink(missing_ok=True)
                self.state["done"] = 0
                raise Problem("model_checksum", 422)
            target = self.path(item)
            os.replace(partial, target)
            self.known[item.id] = target.stat().st_mtime_ns
            self.state["phase"] = "installed"
            self.state["activated"] = bool(finished(item))
        except asyncio.CancelledError:
            self.state["phase"] = "paused"
            raise
        except Problem as exc:
            self.state.update(phase="failed",error=exc.code)
        except OSError:
            self.state.update(phase="failed",error="storage_error")
        except (httpx.HTTPError, httpx.InvalidURL, UnicodeError, ValueError):
            self.state.update(phase="failed",error="model_download_error")
        except Exception:
            # Do not propagate signed CDN URLs into logs or WebView.
            self.state.update(phase="failed",error="model_download_error")
        finally:
            self.task = None
