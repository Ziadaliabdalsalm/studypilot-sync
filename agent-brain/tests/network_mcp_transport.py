"""TEST_ONLY HTTP transport for exercising MCP JSON-RPC over localhost."""

import json
import socket
import urllib.error
import urllib.request
from typing import Any


class HTTPMCPTransport:
    """Minimal HTTP POST transport; intended only for local synthetic tests."""

    TEST_ONLY = True

    def __init__(self, endpoint: str, timeout: float = 1.0) -> None:
        if not endpoint.startswith("http://127.0.0.1:") and not endpoint.startswith("http://localhost:"):
            raise ValueError("test transport only permits a localhost HTTP endpoint")
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        self.endpoint = endpoint
        self.timeout = timeout
        self.next_id = 1

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        request_id = self.next_id
        self.next_id += 1
        message: dict[str, Any] = {
            "jsonrpc": "2.0", "id": request_id, "method": method,
        }
        if params is not None:
            message["params"] = params
        body = json.dumps(message).encode("utf-8")
        request = urllib.request.Request(
            self.endpoint,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (TimeoutError, socket.timeout) as exc:
            raise TimeoutError("MCP HTTP request timed out") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise TimeoutError("MCP HTTP request timed out") from exc
            raise ConnectionError("MCP HTTP connection failed") from exc
        except (ConnectionError, OSError) as exc:
            raise ConnectionError("MCP HTTP connection failed") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("invalid MCP HTTP JSON response") from exc

        if not isinstance(payload, dict) or payload.get("id") != request_id:
            raise ValueError("invalid MCP JSON-RPC response")
        return payload

    def notify(self, method: str) -> None:
        # MCP notifications do not carry a JSON-RPC id. The local test endpoint
        # accepts them and returns HTTP 202 with an empty body.
        message = {"jsonrpc": "2.0", "method": method}
        request = urllib.request.Request(
            self.endpoint,
            data=json.dumps(message).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout):
                return
        except (TimeoutError, socket.timeout) as exc:
            raise TimeoutError("MCP HTTP notification timed out") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise TimeoutError("MCP HTTP notification timed out") from exc
            raise ConnectionError("MCP HTTP connection failed") from exc
