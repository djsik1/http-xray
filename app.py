"""
HTTP X-Ray — classroom demo.

Performs a REAL DNS lookup, TCP connect, optional TLS handshake, and raw
HTTP/1.1 request/response for a URL typed in by the instructor, streaming
each stage to the browser over Server-Sent Events (SSE) so the frontend can
animate it live.

Deliberately uses raw `socket`/`ssl` instead of `requests`/`http.client` so
the literal bytes sent/received can be shown to students.

Run:
    pip install -r requirements.txt
    python app.py
    open http://127.0.0.1:5000
"""

import json
import os
import socket
import ssl
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from urllib.parse import urlsplit

from flask import Flask, Response, render_template, request, stream_with_context

app = Flask(__name__)

# socket.getaddrinfo() is a blocking OS call with no timeout parameter of its
# own, so a bad/unresponsive DNS lookup can't be bounded with sock.settimeout().
# Running it in a worker thread and capping Future.result() is the standard
# way to enforce a timeout on it.
dns_executor = ThreadPoolExecutor(max_workers=4)

STAGE_TIMEOUT = 5  # seconds, per network stage — keeps a bad URL from hanging class
ANIMATION_PACE = (
    0.45  # seconds — artificial pause between stages so the animation is readable
)
MAX_RESPONSE_BYTES = 65536  # cap how much of a response body we read, for demo purposes
BODY_PREVIEW_BYTES = 500  # how much of the body we show on screen


def sse_event(payload: dict) -> str:
    return f"event: step\ndata: {json.dumps(payload)}\n\n"


def parse_target(raw_url: str):
    if "://" not in raw_url:
        raw_url = "http://" + raw_url
    parsed = urlsplit(raw_url)

    if parsed.scheme not in ("http", "https"):
        raise ValueError(
            f"Unsupported scheme '{parsed.scheme}' — use http:// or https://"
        )

    host = parsed.hostname
    if not host:
        raise ValueError("Could not find a hostname in that URL")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query

    return parsed.scheme, host, port, path


def generate_trace(raw_url: str):
    try:
        scheme, host, port, path = parse_target(raw_url)
    except ValueError as exc:
        yield sse_event(
            {"stage": "parse", "status": "error", "detail": str(exc), "duration_ms": 0}
        )
        return

    sock = None
    total_start = time.perf_counter()

    try:
        # --- Stage 1: DNS lookup ---------------------------------------
        t0 = time.perf_counter()
        future = dns_executor.submit(
            socket.getaddrinfo, host, port, proto=socket.IPPROTO_TCP
        )
        try:
            infos = future.result(timeout=STAGE_TIMEOUT)
        except FutureTimeoutError:
            raise TimeoutError(
                f"DNS lookup for '{host}' timed out after {STAGE_TIMEOUT}s"
            )
        ip = infos[0][4][0]
        duration_ms = (time.perf_counter() - t0) * 1000
        yield sse_event(
            {
                "stage": "dns",
                "status": "ok",
                "detail": f"{host}  →  {ip}",
                "duration_ms": round(duration_ms, 1),
            }
        )
        time.sleep(ANIMATION_PACE)

        # --- Stage 2: TCP handshake --------------------------------------
        t0 = time.perf_counter()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(STAGE_TIMEOUT)
        sock.connect((ip, port))
        duration_ms = (time.perf_counter() - t0) * 1000
        yield sse_event(
            {
                "stage": "tcp",
                "status": "ok",
                "detail": f"3-way handshake completed with {ip}:{port}",
                "duration_ms": round(duration_ms, 1),
            }
        )
        time.sleep(ANIMATION_PACE)

        # --- Stage 3: TLS handshake (https only) ------------------------
        if scheme == "https":
            t0 = time.perf_counter()
            context = ssl.create_default_context()
            sock = context.wrap_socket(sock, server_hostname=host)
            duration_ms = (time.perf_counter() - t0) * 1000
            cipher_name = sock.cipher()[0] if sock.cipher() else "unknown"
            yield sse_event(
                {
                    "stage": "tls",
                    "status": "ok",
                    "detail": f"{sock.version()}  /  {cipher_name}",
                    "duration_ms": round(duration_ms, 1),
                }
            )
            time.sleep(ANIMATION_PACE)

        # --- Stage 4: send raw HTTP request -------------------------------
        request_text = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}\r\n"
            f"User-Agent: HTTP-XRay-Classroom-Demo/1.0\r\n"
            f"Accept: */*\r\n"
            f"Connection: close\r\n"
            f"\r\n"
        )
        t0 = time.perf_counter()
        sock.sendall(request_text.encode())
        duration_ms = (time.perf_counter() - t0) * 1000
        yield sse_event(
            {
                "stage": "request",
                "status": "ok",
                "detail": request_text,
                "duration_ms": round(duration_ms, 1),
            }
        )
        time.sleep(ANIMATION_PACE)

        # --- Stage 5: read raw HTTP response ------------------------------
        t0 = time.perf_counter()
        raw = b""
        while len(raw) < MAX_RESPONSE_BYTES:
            chunk = sock.recv(4096)
            if not chunk:
                break
            raw += chunk
        duration_ms = (time.perf_counter() - t0) * 1000

        header_end = raw.find(b"\r\n\r\n")
        if header_end == -1:
            headers_text = raw.decode(errors="replace")
            body = b""
        else:
            headers_text = raw[:header_end].decode(errors="replace")
            body = raw[header_end + 4 :]

        status_line = (
            headers_text.split("\r\n", 1)[0] if headers_text else "(no response)"
        )
        body_preview = body[:BODY_PREVIEW_BYTES].decode(errors="replace")

        yield sse_event(
            {
                "stage": "response",
                "status": "ok",
                "detail": headers_text,
                "status_line": status_line,
                "body_preview": body_preview,
                "bytes_received": len(raw),
                "duration_ms": round(duration_ms, 1),
            }
        )

        total_ms = (time.perf_counter() - total_start) * 1000
        yield sse_event(
            {"stage": "done", "status": "ok", "duration_ms": round(total_ms, 1)}
        )

    except Exception as exc:
        yield sse_event(
            {
                "stage": "error",
                "status": "error",
                "detail": f"{type(exc).__name__}: {exc}",
                "duration_ms": 0,
            }
        )
    finally:
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/healthz")
def healthz():
    return {"status": "ok"}, 200


@app.route("/api/trace")
def trace():
    raw_url = request.args.get("url", "").strip()
    if not raw_url:
        return Response(
            sse_event(
                {
                    "stage": "parse",
                    "status": "error",
                    "detail": "No URL given",
                    "duration_ms": 0,
                }
            ),
            mimetype="text/event-stream",
        )

    return Response(
        stream_with_context(generate_trace(raw_url)),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


if __name__ == "__main__":
    # HOST defaults to localhost-only; the Docker image overrides it to 0.0.0.0
    # so the container's mapped port is actually reachable from outside it.
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", 5000)),
        threaded=True,
        debug=False,
    )
