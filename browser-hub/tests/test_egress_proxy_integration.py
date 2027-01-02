"""Synthetic loopback integration coverage for the Egress CONNECT proxy."""

import asyncio
import base64

import egress_proxy


def test_authenticated_connect_tunnels_to_synthetic_upstream(monkeypatch):
    async def scenario():
        monkeypatch.setenv("ALLOWED_HOSTS", "allowed.example")
        monkeypatch.setenv("EGRESS_PROXY_USER", "synthetic-user")
        monkeypatch.setenv("EGRESS_PROXY_PASSWORD", "synthetic-password")

        async def echo_handler(reader, writer):
            try:
                while data := await reader.read(4096):
                    writer.write(data)
                    await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()

        upstream = await asyncio.start_server(echo_handler, "127.0.0.1", 0)
        upstream_port = upstream.sockets[0].getsockname()[1]
        original_open_connection = asyncio.open_connection

        async def synthetic_open_connection(host=None, port=None, *args, **kwargs):
            if host == "93.184.216.34" and port == 443:
                return await original_open_connection(
                    "127.0.0.1", upstream_port, *args, **kwargs
                )
            return await original_open_connection(host, port, *args, **kwargs)

        async def synthetic_public_dns(_host):
            return [(asyncio.socket.AF_INET, "93.184.216.34")]

        monkeypatch.setattr(asyncio, "open_connection", synthetic_open_connection)
        monkeypatch.setattr(egress_proxy, "resolve_public", synthetic_public_dns)

        proxy = await asyncio.start_server(
            egress_proxy.handle_client, "127.0.0.1", 0
        )
        proxy_port = proxy.sockets[0].getsockname()[1]
        token = base64.b64encode(
            b"synthetic-user:synthetic-password"
        ).decode()

        try:
            reader, writer = await original_open_connection(
                "127.0.0.1", proxy_port
            )
            writer.write(
                (
                    "CONNECT allowed.example:443 HTTP/1.1\\r\\n"
                    "Host: allowed.example:443\\r\\n"
                    f"Proxy-Authorization: Basic {token}\\r\\n"
                    "\\r\\n"
                ).encode()
            )
            await writer.drain()
            response = await asyncio.wait_for(reader.readuntil(b"\\r\\n\\r\\n"), 2)
            assert response.startswith(b"HTTP/1.1 200 Connection Established")

            payload = b"synthetic-egress-tunnel-check"
            writer.write(payload)
            await writer.drain()
            echoed = await asyncio.wait_for(reader.readexactly(len(payload)), 2)
            assert echoed == payload

            writer.close()
            await writer.wait_closed()
        finally:
            proxy.close()
            upstream.close()
            await proxy.wait_closed()
            await upstream.wait_closed()

    asyncio.run(scenario())
