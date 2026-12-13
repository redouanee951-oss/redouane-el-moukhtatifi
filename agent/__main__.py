"""Run one application worker. Opt in to opening the local browser with --open."""

import argparse
import threading
import webbrowser

import uvicorn

from agent import NAME, VERSION
from agent.api import create_app
from agent.core.config import Config, local_host


def open_tab(url: str) -> None:
    try:
        if webbrowser.open_new_tab(url):
            return
    except (OSError, webbrowser.Error):
        pass
    print(f"Open this address in a browser on this computer: {url}", flush=True)


class LocalBrowserServer(uvicorn.Server):
    """Notify the OS only once startup and binding have actually succeeded."""

    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if not self.started or not local_host(self.config.host):
            return
        host = self.config.host
        authority = f"[{host}]" if ":" in host else host
        port = self.servers[0].sockets[0].getsockname()[1]
        url = f"http://{authority}:{port}/"
        print(f"{NAME} v{VERSION} | {url}\nKeep this window open. Stop with Ctrl+C.", flush=True)
        threading.Thread(target=open_tab, args=(url,), daemon=True).start()


def main():
    parser = argparse.ArgumentParser(description=NAME)
    parser.add_argument(
        "--open", action="store_true", help="Open a browser tab after the local server is ready"
    )
    args = parser.parse_args()
    cfg = Config()
    if args.open and not local_host(cfg.host):
        parser.error("--open is only for a local installation; set REM_HOST=127.0.0.1")
    options = uvicorn.Config(
        create_app(cfg),
        host=cfg.host,
        port=cfg.port,
        access_log=False,
        proxy_headers=False,
        server_header=False,
        limit_concurrency=100,
    )
    if cfg.demo:
        print(f"{NAME} v{VERSION} | Open the live preview in this conversation.", flush=True)
    server = LocalBrowserServer(options) if args.open else uvicorn.Server(options)
    server.run()
    if not server.started:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
