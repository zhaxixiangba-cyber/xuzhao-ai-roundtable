"""Local web server (pure Python stdlib) for 5-AI Adversarial Roundtable Studio."""
from __future__ import annotations

import argparse
import json
import queue
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from config import DOCS_DIR, PERSONAS
from roundtable_engine import build_markdown, list_sessions, load_session, run_debate, sync_docs_data


class RoundtableHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def _send_json(self, payload: object, status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_bytes(self, data: bytes, ctype: str, status: int = 200, extra: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        p = parsed.path

        if p in ("/", "/index.html"):
            html = (DOCS_DIR / "index.html").read_bytes()
            self._send_bytes(html, "text/html; charset=utf-8")
            return

        if p == "/api/personas":
            self._send_json({"personas": PERSONAS})
            return

        if p == "/api/sessions":
            self._send_json({"sessions": list_sessions()})
            return

        if p.startswith("/api/session/"):
            sid = p.split("/api/session/", 1)[1]
            data = load_session(sid)
            if not data:
                self._send_json({"error": "session not found"}, status=404)
                return
            self._send_json(data)
            return

        if p.startswith("/api/export/"):
            sid = p.split("/api/export/", 1)[1]
            data = load_session(sid)
            if not data:
                self._send_json({"error": "session not found"}, status=404)
                return
            md = build_markdown(data).encode("utf-8")
            self._send_bytes(
                md,
                "text/markdown; charset=utf-8",
                extra={"Content-Disposition": f'attachment; filename="{Path(sid).name}.md"'},
            )
            return

        self._send_json({"error": "not found"}, status=404)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}

        if parsed.path == "/api/debate":
            topic = str(body.get("topic") or "").strip()
            mode = "polite" if body.get("mode") == "polite" else "adversarial"
            if not topic:
                self._send_json({"error": "topic required"}, status=400)
                return
            try:
                session = run_debate(topic, mode=mode)
                self._send_json(session)
            except Exception as err:
                self._send_json({"error": str(err)}, status=500)
            return

        if parsed.path == "/api/debate/stream":
            topic = str(body.get("topic") or "").strip()
            mode = "polite" if body.get("mode") == "polite" else "adversarial"
            if not topic:
                self._send_json({"error": "topic required"}, status=400)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

            q: queue.Queue[dict | None] = queue.Queue()

            def worker() -> None:
                try:
                    run_debate(topic, mode=mode, on_event=lambda ev: q.put(ev))
                except Exception as err:
                    q.put({"type": "error", "message": str(err)})
                finally:
                    q.put(None)

            threading.Thread(target=worker, daemon=True).start()
            while True:
                item = q.get()
                if item is None:
                    break
                chunk = f"data: {json.dumps(item, ensure_ascii=False)}\n\n".encode("utf-8")
                self.wfile.write(chunk)
                self.wfile.flush()
            return

        self._send_json({"error": "not found"}, status=404)


def main() -> None:
    ap = argparse.ArgumentParser(description="5-AI Adversarial Roundtable Studio Server")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), RoundtableHandler)
    print(f"XUZAO 5-AI Roundtable running at http://{args.host}:{args.port}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
