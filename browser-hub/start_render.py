from __future__ import annotations

import asyncio
import os
import signal
import socket
import sys
import urllib.error
import urllib.request
from collections.abc import Awaitable


STARTUP_TIMEOUT_SECONDS = 45
POLL_INTERVAL_SECONDS = 0.5


def _http_ready(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False


def _tcp_ready(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False


async def wait_until(check: Awaitable[bool] | object, description: str, processes: list[asyncio.subprocess.Process]) -> None:
    deadline = asyncio.get_running_loop().time() + STARTUP_TIMEOUT_SECONDS
    while asyncio.get_running_loop().time() < deadline:
        for process in processes:
            if process.returncode is not None:
                raise RuntimeError(f"A required StudyPilot process exited during startup (code {process.returncode}).")
        if await asyncio.to_thread(check):  # type: ignore[arg-type]
            return
        await asyncio.sleep(POLL_INTERVAL_SECONDS)
    raise RuntimeError(f"Timed out waiting for {description}.")


async def stop_processes(processes: list[asyncio.subprocess.Process]) -> None:
    for process in reversed(processes):
        if process.returncode is None:
            process.terminate()
    try:
        await asyncio.wait_for(
            asyncio.gather(*(process.wait() for process in processes), return_exceptions=True),
            timeout=10,
        )
    except asyncio.TimeoutError:
        for process in processes:
            if process.returncode is None:
                process.kill()
        await asyncio.gather(*(process.wait() for process in processes), return_exceptions=True)


async def main() -> None:
    required = (
        "BROWSER_HUB_API_KEY",
        "EGRESS_PROXY_USER",
        "EGRESS_PROXY_PASSWORD",
        "AUTH0_DOMAIN",
        "AUTH0_AUDIENCE",
        "MCP_ALLOWED_HOSTS",
    )
    missing = [name for name in required if not os.getenv(name, "").strip()]
    if missing:
        raise RuntimeError("Missing required Render environment variables: " + ", ".join(missing))

    port = int(os.getenv("PORT", "10000"))
    env = os.environ.copy()
    env.update(
        {
            "EGRESS_PROXY_URL": "http://127.0.0.1:3128",
            "BROWSER_HUB_URL": "http://127.0.0.1:8000",
            "MCP_TRANSPORT": "streamable-http",
            "MCP_HOST": "0.0.0.0",
            "MCP_PORT": str(port),
        }
    )

    processes: list[asyncio.subprocess.Process] = []
    loop = asyncio.get_running_loop()
    shutdown = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, shutdown.set)

    try:
        proxy = await asyncio.create_subprocess_exec(
            sys.executable, "egress_proxy.py", env=env
        )
        processes.append(proxy)
        await wait_until(lambda: _tcp_ready("127.0.0.1", 3128), "local egress proxy", processes)

        browser_hub = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
            "--workers",
            "1",
            env=env,
        )
        processes.append(browser_hub)
        await wait_until(
            lambda: _http_ready("http://127.0.0.1:8000/health"),
            "private Browser Hub health endpoint",
            processes,
        )

        remote_mcp = await asyncio.create_subprocess_exec(
            sys.executable, "mcp_server.py", env=env
        )
        processes.append(remote_mcp)
        await wait_until(
            lambda: _http_ready(f"http://127.0.0.1:{port}/health"),
            "Remote MCP health endpoint",
            processes,
        )

        print("StudyPilot Render processes are ready.", flush=True)
        process_waiters = [asyncio.create_task(p.wait()) for p in processes]
        shutdown_waiter = asyncio.create_task(shutdown.wait())
        done, pending = await asyncio.wait(
            [*process_waiters, shutdown_waiter],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
        if shutdown_waiter not in done:
            raise RuntimeError("A StudyPilot service exited unexpectedly; stopping the container.")
    finally:
        await stop_processes(processes)


if __name__ == "__main__":
    asyncio.run(main())
