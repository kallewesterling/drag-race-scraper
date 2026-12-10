#!/usr/bin/env python3
"""The Werkroom review queue: one question at a time, made for a phone.

    http://herdr:8795/              the page (tools/review/index.html)
    GET  /api/queue                 the items not yet answered (skipped ones last), and counts
    POST /api/answer                {"id", "value", "note"}: appended to review/answers.jsonl
    GET  /api/answers               every answer so far (the latest per item counts)

The queue is review/queue.json, made by tools/review/make_queue.py after a build. Answers
about Wikidata links are read by the build (dragrace/build.py); the rest are applied in the
next working session. value "skip" keeps an item in the queue, at the end.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import threading
from datetime import datetime, timezone
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
QUEUE = ROOT / "review" / "queue.json"
ANSWERS = ROOT / "review" / "answers.jsonl"
LOCK = threading.Lock()


def answers() -> list[dict]:
    if not ANSWERS.exists():
        return []
    return [json.loads(line) for line in ANSWERS.read_text(encoding="utf-8").splitlines() if line.strip()]


def latest() -> dict[str, dict]:
    out = {}
    for a in answers():
        out[a["id"]] = a
    return out


def queue() -> dict:
    items = json.loads(QUEUE.read_text(encoding="utf-8"))["items"] if QUEUE.exists() else []
    done = latest()
    todo = [i for i in items if i["id"] not in done or done[i["id"]]["value"] == "skip"]
    todo.sort(key=lambda i: i["id"] in done)          # skipped ones last (stable otherwise)
    # a skipped item comes back with the note left when skipping it
    todo = [{**i, "_skipped": True, "_note": done[i["id"]].get("note") or ""} if i["id"] in done else i for i in todo]
    kinds = {}
    for i in items:
        k = kinds.setdefault(i["kind"], {"total": 0, "answered": 0})
        k["total"] += 1
        k["answered"] += i["id"] in done and done[i["id"]]["value"] != "skip"
    return {"items": todo, "total": len(items), "answered": sum(k["answered"] for k in kinds.values()), "kinds": kinds}


class Handler(BaseHTTPRequestHandler):
    def send(self, status: int, body: bytes, ctype: str):
        gz = len(body) > 2048 and "gzip" in (self.headers.get("Accept-Encoding") or "")
        if gz:
            body = gzip.compress(body)
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        if gz:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, obj, status=200):
        self.send(status, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            return self.send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/api/queue":
            return self.json(queue())
        if path == "/api/answers":
            return self.json(answers())
        self.send(404, b"not found", "text/plain")

    do_HEAD = do_GET

    def do_POST(self):
        if self.path != "/api/answer":
            return self.send(404, b"not found", "text/plain")
        try:
            a = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            items = {i["id"]: i for i in json.loads(QUEUE.read_text(encoding="utf-8"))["items"]}
            item = items[a["id"]]
            allowed = {o["value"] for o in item["options"]} | {"skip"} | ({"none"} if item.get("none") else set())
            if a["value"] not in allowed:
                raise ValueError(f"not an option: {a['value']}")
        except (ValueError, KeyError, json.JSONDecodeError) as e:
            return self.json({"error": str(e)}, 400)
        row = {"id": a["id"], "kind": item["kind"], "value": a["value"], "note": (a.get("note") or "").strip() or None,
               "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        with LOCK:
            ANSWERS.parent.mkdir(exist_ok=True)
            with ANSWERS.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.json({"ok": True})

    def log_message(self, fmt, *args):
        if self.command == "POST":
            super().log_message(fmt, *args)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default=os.environ.get("WERKROOM_REVIEW_HOST", "0.0.0.0"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("WERKROOM_REVIEW_PORT", 8795)))
    args = ap.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), partial(Handler))
    print(f"Werkroom review: http://{args.host}:{args.port}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
