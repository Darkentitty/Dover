"""DOVR Live GitHub Interest Desktop Widget (Windows / Tkinter).

Sleek, dark-mode, draggable, always-on-top desktop widget that polls
https://api.github.com/repos/Darkentitty/Dover every 60 seconds and displays
Stars, Forks, Watchers, Open Issues, and 1-click links to GitHub & Traffic.
"""

from __future__ import annotations

import json
import threading
import time
import tkinter as tk
import urllib.request
import webbrowser
from datetime import datetime


REPO_SLUG = "Darkentitty/Dover"
API_URL = f"https://api.github.com/repos/{REPO_SLUG}"
REPO_URL = f"https://github.com/{REPO_SLUG}"
TRAFFIC_URL = f"https://github.com/{REPO_SLUG}/graphs/traffic"
REFRESH_INTERVAL_MS = 60_000


class DOVRWidget:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("DOVR · GitHub Live")
        self.root.attributes("-topmost", True)
        self.root.resizable(False, False)
        self.root.configure(bg="#0f172a")

        # Position in top-right corner of screen
        w, h = 300, 225
        sw = self.root.winfo_screenwidth()
        self.root.geometry(f"{w}x{h}+{sw - w - 30}+40")
        self.root.lift()
        self.root.focus_force()

        self._drag_x = 0
        self._drag_y = 0

        # Outer border frame
        outer = tk.Frame(self.root, bg="#1e293b", bd=1, relief="solid")
        outer.pack(fill="both", expand=True, padx=1, pady=1)

        inner = tk.Frame(outer, bg="#0f172a")
        inner.pack(fill="both", expand=True, padx=10, pady=8)

        # Header bar (draggable)
        header = tk.Frame(inner, bg="#0f172a")
        header.pack(fill="x")
        header.bind("<Button-1>", self._start_drag)
        header.bind("<B1-Motion>", self._do_drag)

        self.dot = tk.Label(header, text="●", fg="#22c55e", bg="#0f172a", font=("Segoe UI", 10))
        self.dot.pack(side="left")

        title = tk.Label(
            header,
            text=" DOVR · GitHub Live",
            fg="#f8fafc",
            bg="#0f172a",
            font=("Segoe UI Semibold", 10),
        )
        title.pack(side="left")
        title.bind("<Button-1>", self._start_drag)
        title.bind("<B1-Motion>", self._do_drag)

        close_btn = tk.Button(
            header,
            text="×",
            command=self.root.destroy,
            fg="#94a3b8",
            bg="#0f172a",
            activebackground="#ef4444",
            activeforeground="#ffffff",
            bd=0,
            font=("Segoe UI", 12, "bold"),
            cursor="hand2",
        )
        close_btn.pack(side="right")

        sub = tk.Label(
            inner,
            text=REPO_SLUG,
            fg="#64748b",
            bg="#0f172a",
            font=("Consolas", 8),
            anchor="w",
        )
        sub.pack(fill="x", pady=(0, 8))

        # 2x2 Metrics Grid
        grid = tk.Frame(inner, bg="#0f172a")
        grid.pack(fill="both", expand=True)
        for col in (0, 1):
            grid.columnconfigure(col, weight=1)

        self.lbl_stars = self._metric_card(grid, 0, 0, "STARS", "#facc15")
        self.lbl_forks = self._metric_card(grid, 0, 1, "FORKS", "#38bdf8")
        self.lbl_watch = self._metric_card(grid, 1, 0, "WATCHERS", "#a78bfa")
        self.lbl_issues = self._metric_card(grid, 1, 1, "ISSUES", "#fb7185")

        # Footer buttons + timestamp
        footer = tk.Frame(inner, bg="#0f172a")
        footer.pack(fill="x", pady=(8, 0))

        self.status_lbl = tk.Label(
            footer,
            text="Updating...",
            fg="#64748b",
            bg="#0f172a",
            font=("Segoe UI", 8),
        )
        self.status_lbl.pack(side="left")

        for label, cmd in [
            ("Traffic", lambda: webbrowser.open(TRAFFIC_URL)),
            ("Repo", lambda: webbrowser.open(REPO_URL)),
            ("↻", self.refresh_async),
        ]:
            btn = tk.Button(
                footer,
                text=label,
                command=cmd,
                fg="#e2e8f0",
                bg="#1e293b",
                activebackground="#334155",
                activeforeground="#ffffff",
                bd=0,
                padx=7,
                pady=2,
                font=("Segoe UI", 8),
                cursor="hand2",
            )
            btn.pack(side="right", padx=(4, 0))

        self.refresh_async()
        self._schedule_refresh()

    def _metric_card(self, parent: tk.Frame, row: int, col: int, label: str, accent: str) -> tk.Label:
        card = tk.Frame(parent, bg="#1e293b", padx=8, pady=5)
        card.grid(row=row, column=col, sticky="nsew", padx=3, pady=3)
        tk.Label(card, text=label, fg="#94a3b8", bg="#1e293b", font=("Segoe UI", 7, "bold"), anchor="w").pack(fill="x")
        val = tk.Label(card, text="—", fg=accent, bg="#1e293b", font=("Segoe UI", 14, "bold"), anchor="w")
        val.pack(fill="x")
        return val

    def _start_drag(self, event: tk.Event) -> None:
        self._drag_x = event.x
        self._drag_y = event.y

    def _do_drag(self, event: tk.Event) -> None:
        x = self.root.winfo_x() + event.x - self._drag_x
        y = self.root.winfo_y() + event.y - self._drag_y
        self.root.geometry(f"+{x}+{y}")

    def _schedule_refresh(self) -> None:
        self.root.after(REFRESH_INTERVAL_MS, self._tick)

    def _tick(self) -> None:
        self.refresh_async()
        self._schedule_refresh()

    def refresh_async(self) -> None:
        threading.Thread(target=self._fetch_stats, daemon=True).start()

    def _fetch_stats(self) -> None:
        try:
            req = urllib.request.Request(
                API_URL,
                headers={"User-Agent": "dovr-desktop-widget", "Accept": "application/vnd.github+json"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            stars = data.get("stargazers_count", 0)
            forks = data.get("forks_count", 0)
            watch = data.get("subscribers_count", data.get("watchers_count", 0))
            issues = data.get("open_issues_count", 0)
            now_str = datetime.now().strftime("%H:%M:%S")
            self.root.after(0, lambda: self._apply_stats(stars, forks, watch, issues, f"Live · {now_str}", "#22c55e"))
        except Exception as exc:
            self.root.after(0, lambda: self._apply_error(str(exc)[:28]))

    def _apply_stats(self, stars: int, forks: int, watch: int, issues: int, msg: str, dot_color: str) -> None:
        self.lbl_stars.config(text=str(stars))
        self.lbl_forks.config(text=str(forks))
        self.lbl_watch.config(text=str(watch))
        self.lbl_issues.config(text=str(issues))
        self.status_lbl.config(text=msg)
        self.dot.config(fg=dot_color)

    def _apply_error(self, msg: str) -> None:
        self.status_lbl.config(text=f"Retry: {msg}")
        self.dot.config(fg="#f59e0b")

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    DOVRWidget().run()
