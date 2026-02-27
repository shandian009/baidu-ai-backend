from __future__ import annotations

import argparse
import html
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.investment_platform import EvidenceStore, InvestmentPlatform


class DashboardHandler(BaseHTTPRequestHandler):
    store = EvidenceStore()

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/run":
            query = parse_qs(parsed.query)
            profile = query.get("profile", ["balanced"])[0]
            principal = float(query.get("principal", ["100000"])[0])
            max_assets = int(query.get("max_assets", ["5"])[0])
            result = InvestmentPlatform(self.store).weekly_run(profile, principal, max_assets)
            self._send_html(
                "<h2>Run Complete</h2>"
                f"<pre>{html.escape(str(result))}</pre>"
                '<p><a href="/">Back</a></p>'
            )
            return

        data = self.store.latest_dashboard_data()
        self._send_html(self._render_home(data))

    def _render_home(self, data: dict) -> str:
        rec_rows = "".join(
            f"<tr><td>{r[0]}</td><td>{r[1]}</td><td>{r[2]}</td><td>{r[3]}</td><td>{r[4]:.2f}</td><td>{r[5]*100:.2f}%</td><td>{html.escape(r[7] or '')}</td></tr>"
            for r in data["recs"]
        )
        news_rows = "".join(
            f"<tr><td>{n[0]}</td><td>{n[3]}</td><td><a href='{html.escape(n[2])}'>{html.escape((n[1] or '')[:80])}</a></td><td>{html.escape(n[4] or '')}</td></tr>"
            for n in data["news"]
        )
        nav_rows = "".join(
            f"<tr><td>{n[0]}</td><td>{n[1]}</td><td>{n[2]:.2f}</td><td>{n[3]:.2f}</td><td>{n[4]:.2f}</td><td>{n[5]}</td></tr>"
            for n in data["nav"]
        )

        return f"""
        <html><head><meta charset='utf-8'/><title>Investment Dashboard</title>
        <style>body{{font-family:Arial;margin:24px}} table{{border-collapse:collapse;width:100%}} td,th{{border:1px solid #ddd;padding:6px}} th{{background:#f7f7f7}} .grid{{display:grid;grid-template-columns:1fr;gap:20px}}</style>
        </head><body>
          <h1>投研仪表盘</h1>
          <p>运行新策略：
            <a href='/run?profile=aggressive&principal=100000&max_assets=5'>激进</a> |
            <a href='/run?profile=balanced&principal=100000&max_assets=5'>正常</a> |
            <a href='/run?profile=conservative&principal=100000&max_assets=5'>稳健</a>
          </p>
          <div class='grid'>
            <section>
              <h2>推荐记录（含理由）</h2>
              <table><tr><th>Run</th><th>Profile</th><th>Symbol</th><th>Theme</th><th>Score</th><th>Weight</th><th>Time</th></tr>{rec_rows}</table>
            </section>
            <section>
              <h2>新闻证据链</h2>
              <table><tr><th>Source</th><th>Symbol</th><th>Title</th><th>Published</th></tr>{news_rows}</table>
            </section>
            <section>
              <h2>每日净值</h2>
              <table><tr><th>Run</th><th>Profile</th><th>Principal</th><th>PnL</th><th>Equity</th><th>Time</th></tr>{nav_rows}</table>
            </section>
          </div>
        </body></html>
        """

    def _send_html(self, body: str):
        encoded = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    server = HTTPServer((args.host, args.port), DashboardHandler)
    print(f"Dashboard running at http://{args.host}:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
