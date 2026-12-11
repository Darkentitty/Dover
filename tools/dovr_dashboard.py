"""DOVR Live GitHub Interest Web Widget (http://127.0.0.1:8765).

Zero-dependency local HTTP server displaying live GitHub stats for
Darkentitty/Dover with auto-refresh every 30 seconds and 1-click links to
the repository and GitHub Traffic insights.
"""

from __future__ import annotations

import json
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

REPO = "Darkentitty/Dover"
API_URL = f"https://api.github.com/repos/{REPO}"

HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>DOVR · GitHub Live Monitor</title>
<style>
  body { margin:0; font-family: 'Segoe UI', system-ui, sans-serif; background:#0b1120; color:#f8fafc; display:flex; align-items:center; justify-content:center; min-height:100vh; }
  .card { width:420px; background:#0f172a; border:1px solid #1e293b; border-radius:16px; padding:24px; box-shadow:0 20px 50px rgba(0,0,0,.5); }
  .head { display:flex; align-items:center; justify-content:space-between; margin-bottom:6px; }
  .title { font-size:18px; font-weight:700; display:flex; align-items:center; gap:8px; }
  .dot { width:10px; height:10px; border-radius:50%; background:#22c55e; box-shadow:0 0 10px #22c55e; }
  .repo { font-family:Consolas, monospace; font-size:12px; color:#94a3b8; margin-bottom:18px; }
  .grid { display:grid; grid-template-columns:1fr 1fr; gap:12px; margin-bottom:18px; }
  .stat { background:#1e293b; border-radius:12px; padding:14px; }
  .label { font-size:11px; font-weight:700; letter-spacing:.08em; color:#94a3b8; text-transform:uppercase; }
  .val { font-size:30px; font-weight:800; margin-top:4px; }
  .stars { color:#facc15; } .forks { color:#38bdf8; } .watch { color:#a78bfa; } .issues { color:#fb7185; }
  .foot { display:flex; align-items:center; justify-content:space-between; gap:8px; }
  .ts { font-size:12px; color:#64748b; }
  .btns { display:flex; gap:8px; }
  a, button { background:#1e293b; color:#e2e8f0; border:1px solid #334155; border-radius:8px; padding:7px 12px; font-size:12px; font-weight:600; text-decoration:none; cursor:pointer; }
  a:hover, button:hover { background:#334155; }
</style>
</head>
<body>
  <div class="card">
    <div class="head">
      <div class="title"><span class="dot" id="dot"></span> DOVR · GitHub Live</div>
      <button onclick="loadStats()">↻ Refresh</button>
    </div>
    <div class="repo">github.com/Darkentitty/Dover · Author: Jason Lang</div>
    <div class="grid">
      <div class="stat"><div class="label">Stars</div><div class="val stars" id="stars">—</div></div>
      <div class="stat"><div class="label">Forks</div><div class="val forks" id="forks">—</div></div>
      <div class="stat"><div class="label">Watchers</div><div class="val watch" id="watch">—</div></div>
      <div class="stat"><div class="label">Open Issues</div><div class="val issues" id="issues">—</div></div>
    </div>
    <div class="foot">
      <div class="ts" id="ts">Updating...</div>
      <div class="btns">
        <a href="https://github.com/Darkentitty/Dover/graphs/traffic" target="_blank">Traffic &amp; Views</a>
        <a href="https://github.com/Darkentitty/Dover" target="_blank">Open Repo</a>
      </div>
    </div>
  </div>
<script>
async function loadStats() {
  try {
    const r = await fetch('/api/stats');
    const d = await r.json();
    document.getElementById('stars').textContent = d.stars;
    document.getElementById('forks').textContent = d.forks;
    document.getElementById('watch').textContent = d.watchers;
    document.getElementById('issues').textContent = d.issues;
    document.getElementById('ts').textContent = 'Live · ' + new Date().toLocaleTimeString();
    document.getElementById('dot').style.background = '#22c55e';
  } catch (e) {
    document.getElementById('ts').textContent = 'Retrying...';
    document.getElementById('dot').style.background = '#f59e0b';
  }
}
loadStats();
setInterval(loadStats, 30000);
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return

    def do_GET(self) -> None:
        if self.path == "/api/stats":
            req = urllib.request.Request(
                API_URL,
                headers={"User-Agent": "dovr-dashboard", "Accept": "application/vnd.github+json"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            payload = json.dumps(
                {
                    "stars": data.get("stargazers_count", 0),
                    "forks": data.get("forks_count", 0),
                    "watchers": data.get("subscribers_count", data.get("watchers_count", 0)),
                    "issues": data.get("open_issues_count", 0),
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(payload)
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(HTML_PAGE.encode("utf-8"))


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
