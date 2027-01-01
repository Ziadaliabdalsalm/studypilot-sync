from __future__ import annotations

import asyncio
import base64
import hmac
import ipaddress
import os
import socket
from urllib.parse import urlsplit

MAX_HEADER_BYTES = 16_384
CONNECT_TIMEOUT = 10
TUNNEL_IDLE_TIMEOUT = 300
MAX_CONNECTIONS = 20
CONNECTIONS = asyncio.Semaphore(MAX_CONNECTIONS)


def allowed_hosts() -> set[str]:
    raw = os.getenv(
        "ALLOWED_HOSTS",
        "developement2025-studypilot-1.editor.wix.com,manage.wix.com,notion.so,www.notion.so,api.notion.com,github.com,www.github.com",
    )
    return {item.strip().lower().rstrip(".") for item in raw.split(",") if item.strip()}


def parse_authority(authority: str) -> str:
    # CONNECT is deliberately limited to DNS names on TCP/443; no IP literals.
    parsed = urlsplit(f"https://{authority}")
    if parsed.username or parsed.password or parsed.path not in ("",) or parsed.query or parsed.fragment:
        raise ValueError("invalid CONNECT authority")
    if parsed.port != 443 or not parsed.hostname:
        raise ValueError("CONNECT must target port 443")
    host = parsed.hostname.encode("idna").decode("ascii").lower().rstrip(".")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("IP literals are blocked")
    if host not in allowed_hosts():
        raise PermissionError("host is not allowlisted")
    return host


async def resolve_public(host: str) -> list[tuple[int, str]]:
    loop = asyncio.get_running_loop()
    records = await loop.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    addresses: list[tuple[int, str]] = []
    seen: set[tuple[int, str]] = set()
    if not records:
        raise OSError("DNS returned no addresses")
    for family, _kind, _proto, _canon, sockaddr in records:
        raw_ip = sockaddr[0].split("%", 1)[0]
        address = ipaddress.ip_address(raw_ip)
        # Reject the entire DNS answer if any answer is private, reserved, etc.
        if not address.is_global:
            raise PermissionError("DNS returned a non-global address")
        item = (family, str(address))
        if item not in seen:
            seen.add(item)
            addresses.append(item)
    return addresses


def _authorized(headers: dict[str, str]) -> bool:
    username = os.getenv("EGRESS_PROXY_USER", "")
    password = os.getenv("EGRESS_PROXY_PASSWORD", "")
    if not username or not password:
        return False
    expected = "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()
    supplied = headers.get("proxy-authorization", "")
    return hmac.compare_digest(supplied, expected)


async def _pump(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    while True:
        data = await asyncio.wait_for(reader.read(65536), timeout=TUNNEL_IDLE_TIMEOUT)
        if not data:
            break
        writer.write(data)
        await writer.drain()


async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    upstream_writer = None
    try:
        async with CONNECTIONS:
            raw = await asyncio.wait_for(reader.readuntil(b"\\r\\n\\r\\n"), timeout=5)
            if len(raw) > MAX_HEADER_BYTES:
                raise ValueError("headers too large")
            lines = raw.decode("iso-8859-1").split("\\r\\n")
            request_line = lines[0].split()
            if len(request_line) != 3 or request_line[0].upper() != "CONNECT" or request_line[2] != "HTTP/1.1":
                raise ValueError("only HTTP/1.1 CONNECT is supported")
            headers: dict[str, str] = {}
            for line in lines[1:]:
                if not line:
                    continue
                if ":" not in line:
                    raise ValueError("malformed header")
                key, value = line.split(":", 1)
                key = key.strip().lower()
                if key in headers:
                    raise ValueError("duplicate header")
                headers[key] = value.strip()
            if not _authorized(headers):
                writer.write(b"HTTP/1.1 407 Proxy Authentication Required\\r\\nProxy-Authenticate: Basic realm=\"StudyPilot Egress\"\\r\\nConnection: close\\r\\n\\r\\n")
                await writer.drain()
                return
            host = parse_authority(request_line[1])
            addresses = await asyncio.wait_for(resolve_public(host), timeout=CONNECT_TIMEOUT)
            family, pinned_ip = addresses[0]
            # Connect to the validated numeric address, not the hostname: this pins DNS.
            upstream_reader, upstream_writer = await asyncio.wait_for(
                asyncio.open_connection(pinned_ip, 443, family=family),
                timeout=CONNECT_TIMEOUT,
            )
            writer.write(b"HTTP/1.1 200 Connection Established\\r\\nProxy-Agent: StudyPilot-Egress\\r\\n\\r\\n")
            await writer.drain()
            await asyncio.gather(
                _pump(reader, upstream_writer),
                _pump(upstream_reader, writer),
                return_exceptions=True,
            )
    except (ValueError, PermissionError, OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, UnicodeError):
        try:
            writer.write(b"HTTP/1.1 403 Forbidden\\r\\nConnection: close\\r\\nContent-Length: 0\\r\\n\\r\\n")
            await writer.drain()
        except OSError:
            pass
    finally:
        if upstream_writer is not None:
            upstream_writer.close()
            try:
                await upstream_writer.wait_closed()
            except OSError:
                pass
        writer.close()
        try:
            await writer.wait_closed()
        except OSError:
            pass


async def main() -> None:
    if not os.getenv("EGRESS_PROXY_USER") or not os.getenv("EGRESS_PROXY_PASSWORD"):
        raise RuntimeError("EGRESS_PROXY_USER and EGRESS_PROXY_PASSWORD are required")
    server = await asyncio.start_server(handle_client, "0.0.0.0", 3128, limit=MAX_HEADER_BYTES)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
