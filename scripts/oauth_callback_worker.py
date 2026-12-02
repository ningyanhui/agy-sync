"""Detached loopback HTTP server for Google OAuth 2.0 + PKCE browser sign-in."""

from __future__ import annotations

import json
import secrets
import sys
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from agy_sync.gdrive_api import (  # noqa: E402
    build_authorize_url,
    exchange_code_for_tokens,
    generate_pkce_pair,
    load_oauth_store,
)
from agy_sync.paths import SyncPaths  # noqa: E402


def main() -> int:
    if len(sys.argv) < 2:
        return 2
    handshake_path = Path(sys.argv[1])
    paths = SyncPaths.discover()
    store = load_oauth_store(paths)
    client_id = str(store.get("clientId") or "")
    if not client_id:
        handshake_path.write_text(json.dumps({"ok": False, "error": "OAuth Client ID not configured"}), encoding="utf-8")
        return 1

    verifier, challenge = generate_pkce_pair()
    state = secrets.token_urlsafe(24)
    done_event = threading.Event()
    result_box: dict[str, object] = {}

    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != "/callback":
                self.send_response(404)
                self.end_headers()
                return
            qs = urllib.parse.parse_qs(parsed.query)
            err = (qs.get("error") or [""])[0]
            code = (qs.get("code") or [""])[0]
            got_state = (qs.get("state") or [""])[0]
            if err or not code or got_state != state:
                msg = f"Authorization failed: {err or 'invalid state/code'}"
                self.send_response(400)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(f"<html><body><h2>{msg}</h2></body></html>".encode("utf-8"))
                result_box["error"] = msg
                done_event.set()
                return

            redirect_uri = f"http://127.0.0.1:{self.server.server_port}/callback"
            try:
                exchange_code_for_tokens(paths, code, redirect_uri, verifier)
                body = (
                    "<html><body style='font-family:sans-serif;padding:40px;text-align:center;'>"
                    "<h2>Antigravity Sync Authorized</h2>"
                    "<p>Google Drive authorization succeeded. You can close this browser tab and return to Antigravity.</p>"
                    "</body></html>"
                )
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(body.encode("utf-8"))
            except Exception as exc:
                self.send_response(500)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(f"<html><body><h2>Token exchange failed</h2><pre>{exc}</pre></body></html>".encode("utf-8"))
            finally:
                done_event.set()

        def log_message(self, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), CallbackHandler)
    redirect_uri = f"http://127.0.0.1:{server.server_port}/callback"
    auth_url = build_authorize_url(client_id, redirect_uri, state, challenge)

    handshake_path.parent.mkdir(parents=True, exist_ok=True)
    handshake_path.write_text(
        json.dumps({"ok": True, "authUrl": auth_url, "port": server.server_port}),
        encoding="utf-8",
    )

    try:
        webbrowser.open(auth_url)
    except Exception:
        pass

    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    done_event.wait(timeout=180)
    server.shutdown()
    server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
