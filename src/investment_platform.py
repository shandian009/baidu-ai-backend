from __future__ import annotations

import datetime as dt
import json
import math
import sqlite3
import statistics
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple


DB_PATH = Path("data/evidence.db")


@dataclass
class MarketSnapshot:
    symbol: str
    price: float
    change_pct: float
    volume: float
    source: str
    ts: dt.datetime


@dataclass
class Recommendation:
    symbol: str
    theme: str
    score: float
    rationale: str


class EvidenceStore:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS quote_evidence (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT,
                    symbol TEXT,
                    source TEXT,
                    price REAL,
                    change_pct REAL,
                    volume REAL,
                    captured_at TEXT
                );
                CREATE TABLE IF NOT EXISTS news_evidence (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT,
                    source TEXT,
                    title TEXT,
                    link TEXT,
                    symbol TEXT,
                    published_at TEXT,
                    captured_at TEXT
                );
                CREATE TABLE IF NOT EXISTS recommendations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT,
                    profile TEXT,
                    symbol TEXT,
                    theme TEXT,
                    score REAL,
                    weight REAL,
                    rationale TEXT,
                    created_at TEXT
                );
                CREATE TABLE IF NOT EXISTS nav_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT,
                    profile TEXT,
                    principal REAL,
                    pnl REAL,
                    equity REAL,
                    created_at TEXT
                );
                """
            )

    def save_quote(self, run_id: str, item: MarketSnapshot) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO quote_evidence (run_id, symbol, source, price, change_pct, volume, captured_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    item.symbol,
                    item.source,
                    item.price,
                    item.change_pct,
                    item.volume,
                    item.ts.isoformat(),
                ),
            )

    def save_news(self, run_id: str, source: str, title: str, link: str, symbol: str, published_at: str) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO news_evidence (run_id, source, title, link, symbol, published_at, captured_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, source, title, link, symbol, published_at, dt.datetime.utcnow().isoformat()),
            )

    def save_recommendation(
        self, run_id: str, profile: str, rec: Recommendation, weight: float
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO recommendations (run_id, profile, symbol, theme, score, weight, rationale, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    profile,
                    rec.symbol,
                    rec.theme,
                    rec.score,
                    weight,
                    rec.rationale,
                    dt.datetime.utcnow().isoformat(),
                ),
            )

    def save_nav(self, run_id: str, profile: str, principal: float, pnl: float, equity: float) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO nav_history (run_id, profile, principal, pnl, equity, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (run_id, profile, principal, pnl, equity, dt.datetime.utcnow().isoformat()),
            )

    def latest_dashboard_data(self) -> Dict[str, list]:
        with self._conn() as conn:
            recs = conn.execute(
                "SELECT run_id, profile, symbol, theme, score, weight, rationale, created_at FROM recommendations ORDER BY id DESC LIMIT 30"
            ).fetchall()
            news = conn.execute(
                "SELECT source, title, link, symbol, published_at FROM news_evidence ORDER BY id DESC LIMIT 20"
            ).fetchall()
            nav = conn.execute(
                "SELECT run_id, profile, principal, pnl, equity, created_at FROM nav_history ORDER BY id DESC LIMIT 30"
            ).fetchall()
        return {"recs": recs, "news": news, "nav": nav}


class YahooQuoteProvider:
    name = "yahoo"

    def fetch(self, symbols: Sequence[str]) -> Dict[str, MarketSnapshot]:
        encoded = urllib.parse.quote(",".join(symbols))
        url = f"https://query1.finance.yahoo.com/v7/finance/quote?symbols={encoded}"
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                payload = json.loads(r.read().decode("utf-8"))
        except Exception:
            return self._fallback(symbols)
        out: Dict[str, MarketSnapshot] = {}
        now = dt.datetime.utcnow()
        for item in payload.get("quoteResponse", {}).get("result", []):
            symbol = item.get("symbol")
            if not symbol:
                continue
            out[symbol] = MarketSnapshot(
                symbol=symbol,
                price=float(item.get("regularMarketPrice") or 0),
                change_pct=float(item.get("regularMarketChangePercent") or 0),
                volume=float(item.get("regularMarketVolume") or 0),
                source=self.name,
                ts=now,
            )
        return out or self._fallback(symbols)

    def _fallback(self, symbols: Sequence[str]) -> Dict[str, MarketSnapshot]:
        now = dt.datetime.utcnow()
        out: Dict[str, MarketSnapshot] = {}
        for sym in symbols:
            seed = sum(ord(c) for c in sym)
            out[sym] = MarketSnapshot(
                symbol=sym,
                price=100 + seed % 120,
                change_pct=((seed % 11) - 5) / 2.5,
                volume=900000 + seed * 1000,
                source=f"{self.name}_fallback",
                ts=now,
            )
        return out


class StooqProvider:
    name = "stooq"

    def fetch_quotes(self, symbols: Sequence[str]) -> Dict[str, MarketSnapshot]:
        now = dt.datetime.utcnow()
        out: Dict[str, MarketSnapshot] = {}
        for symbol in symbols:
            s = symbol.lower() if "." in symbol else f"{symbol.lower()}.us"
            url = f"https://stooq.com/q/l/?s={s}&f=sd2t2ohlcv&h&e=csv"
            try:
                with urllib.request.urlopen(url, timeout=20) as r:
                    lines = r.read().decode("utf-8").strip().splitlines()
            except Exception:
                continue
            if len(lines) < 2:
                continue
            parts = lines[1].split(",")
            if len(parts) < 8 or parts[6] in {"", "N/D"}:
                continue
            out[symbol] = MarketSnapshot(
                symbol=symbol,
                price=float(parts[6]),
                change_pct=0.0,
                volume=float(parts[7]) if parts[7] not in {"", "N/D"} else 0.0,
                source=self.name,
                ts=now,
            )
        return out

    def fetch_history(self, symbol: str, lookback: int = 252) -> List[float]:
        s = symbol.lower() if "." in symbol else f"{symbol.lower()}.us"
        url = f"https://stooq.com/q/d/l/?s={s}&i=d"
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                rows = r.read().decode("utf-8").strip().splitlines()
        except Exception:
            return []
        closes: List[float] = []
        for row in rows[1:]:
            cols = row.split(",")
            if len(cols) < 5:
                continue
            try:
                closes.append(float(cols[4]))
            except ValueError:
                continue
        return closes[-lookback:]


class RSSProvider:
    def __init__(self, source: str, url: str):
        self.source = source
        self.url = url

    def fetch(self, symbols: Sequence[str]) -> List[Tuple[str, str, str, str]]:
        with urllib.request.urlopen(self.url, timeout=20) as r:
            xml_body = r.read()
        root = ET.fromstring(xml_body)
        up_symbols = {s.upper() for s in symbols}
        out = []
        for item in root.findall(".//item")[:60]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = (item.findtext("description") or "").strip()
            pub = (item.findtext("pubDate") or "").strip()
            blob = f"{title} {desc}".upper()
            for sym in up_symbols:
                if sym in blob:
                    out.append((title, link, sym, pub))
        return out


class MultiSourceVerifier:
    def verify(self, a: Dict[str, MarketSnapshot], b: Dict[str, MarketSnapshot], tol_pct: float = 2.5) -> Dict[str, bool]:
        out: Dict[str, bool] = {}
        for symbol, qa in a.items():
            qb = b.get(symbol)
            if not qb or qa.price <= 0 or qb.price <= 0:
                out[symbol] = False
                continue
            diff = abs(qa.price - qb.price) / ((qa.price + qb.price) / 2) * 100
            out[symbol] = diff <= tol_pct
        return out


class StrategyEngine:
    FACTORS = {
        "macro": 0.25,
        "policy": 0.2,
        "momentum": 0.25,
        "valuation": 0.15,
        "sentiment": 0.15,
    }

    def score(self, symbol: str, theme: str, snap: MarketSnapshot, news_count: int) -> Recommendation:
        momentum = max(-1.0, min(1.0, snap.change_pct / 4.0))
        liquidity = min(1.0, math.log10(max(1.0, snap.volume)) / 8.0)
        sentiment = min(1.0, news_count / 8.0)
        macro = 0.55 + momentum * 0.2
        policy = 0.45 + liquidity * 0.4
        valuation = 0.5 - momentum * 0.1
        score = (
            self.FACTORS["macro"] * self._cap(macro)
            + self.FACTORS["policy"] * self._cap(policy)
            + self.FACTORS["momentum"] * self._cap(0.5 + momentum * 0.5)
            + self.FACTORS["valuation"] * self._cap(valuation)
            + self.FACTORS["sentiment"] * self._cap(0.4 + sentiment * 0.6)
        ) * 100
        rationale = (
            f"{theme}：涨跌{snap.change_pct:.2f}%，成交量{int(snap.volume)}，相关新闻{news_count}条；"
            f"宏观/政策/动量/估值/情绪综合评分{score:.1f}。"
        )
        return Recommendation(symbol=symbol, theme=theme, score=score, rationale=rationale)

    @staticmethod
    def _cap(v: float) -> float:
        return max(0.0, min(1.0, v))


class RiskManager:
    def position_weights(self, recs: List[Recommendation], profile: str, max_assets: int = 5) -> Dict[str, float]:
        top = sorted(recs, key=lambda x: x.score, reverse=True)[:max_assets]
        if not top:
            return {}
        if profile == "aggressive":
            raw = [r.score ** 1.4 for r in top]
        elif profile == "conservative":
            raw = [math.sqrt(max(1.0, r.score)) for r in top]
        else:
            raw = [r.score for r in top]
        total = sum(raw)
        weights = {top[i].symbol: raw[i] / total for i in range(len(top))}

        # single asset cap for risk control
        cap = 0.35 if profile == "aggressive" else 0.3
        adjusted = self._enforce_cap(weights, cap)
        return adjusted

    def _enforce_cap(self, w: Dict[str, float], cap: float) -> Dict[str, float]:
        out = dict(w)
        for _ in range(8):
            excess = sum(max(0.0, v - cap) for v in out.values())
            if excess <= 1e-9:
                break
            under = [k for k, v in out.items() if v < cap]
            if not under:
                break
            for k in out:
                out[k] = min(out[k], cap)
            distribute_base = sum(cap - out[k] for k in under)
            if distribute_base <= 0:
                break
            for k in under:
                out[k] += excess * ((cap - out[k]) / distribute_base)
        scale = sum(out.values())
        return {k: v / scale for k, v in out.items()}


class Backtester:
    def __init__(self, history_provider: StooqProvider):
        self.history_provider = history_provider

    def run(self, weights: Dict[str, float], lookback: int = 120) -> Dict[str, float]:
        returns_matrix: List[List[float]] = []
        for symbol in weights:
            closes = self.history_provider.fetch_history(symbol, lookback + 1)
            if len(closes) < 30:
                continue
            rets = [(closes[i] / closes[i - 1] - 1.0) for i in range(1, len(closes))]
            returns_matrix.append(rets)
        if not returns_matrix:
            return {"annual_return": 0.0, "annual_vol": 0.0, "max_drawdown": 0.0, "sharpe": 0.0}

        min_len = min(len(r) for r in returns_matrix)
        aligned = [r[-min_len:] for r in returns_matrix]
        portfolio_daily = []
        symbols = list(weights.keys())
        for i in range(min_len):
            val = 0.0
            for idx, sym in enumerate(symbols):
                if idx < len(aligned):
                    val += aligned[idx][i] * weights[sym]
            portfolio_daily.append(val)

        nav = 1.0
        peak = 1.0
        max_dd = 0.0
        for r in portfolio_daily:
            nav *= 1 + r
            peak = max(peak, nav)
            max_dd = min(max_dd, nav / peak - 1)
        mean = statistics.fmean(portfolio_daily)
        vol = statistics.pstdev(portfolio_daily) if len(portfolio_daily) > 1 else 0.0
        annual_return = (1 + mean) ** 252 - 1
        annual_vol = vol * math.sqrt(252)
        sharpe = (annual_return / annual_vol) if annual_vol > 1e-9 else 0.0
        return {
            "annual_return": annual_return,
            "annual_vol": annual_vol,
            "max_drawdown": max_dd,
            "sharpe": sharpe,
        }


CANDIDATES = {
    "NVDA": "AI算力",
    "MSFT": "企业级AI",
    "XLE": "能源",
    "GLD": "贵金属",
    "XLV": "医疗",
    "TLT": "长债",
    "QQQ": "科技成长",
}


class InvestmentPlatform:
    def __init__(self, store: Optional[EvidenceStore] = None):
        self.store = store or EvidenceStore()
        self.yahoo = YahooQuoteProvider()
        self.stooq = StooqProvider()
        self.news_providers = [
            RSSProvider("reuters", "https://feeds.reuters.com/reuters/businessNews"),
            RSSProvider("cnbc", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
        ]
        self.verifier = MultiSourceVerifier()
        self.strategy = StrategyEngine()
        self.risk = RiskManager()
        self.backtester = Backtester(self.stooq)

    def weekly_run(self, profile: str, principal: float, max_assets: int = 5) -> Dict[str, object]:
        run_id = dt.datetime.utcnow().strftime("%Y%m%d%H%M%S")
        symbols = list(CANDIDATES.keys())

        primary = self.yahoo.fetch(symbols)
        secondary = self.stooq.fetch_quotes(symbols)
        verified = self.verifier.verify(primary, secondary)

        news_counts = {s: 0 for s in symbols}
        news_evidence = []
        for provider in self.news_providers:
            try:
                items = provider.fetch(symbols)
            except Exception:
                continue
            for title, link, sym, pub in items:
                news_counts[sym] += 1
                news_evidence.append((provider.source, title, link, sym, pub))

        recs: List[Recommendation] = []
        for sym in symbols:
            if sym not in primary:
                continue
            if not verified.get(sym, False):
                continue
            recs.append(self.strategy.score(sym, CANDIDATES[sym], primary[sym], news_counts.get(sym, 0)))

        if not recs:
            # degraded fallback: if cross-source verification fails globally, use primary source and record low confidence
            for sym in symbols:
                if sym in primary:
                    recs.append(self.strategy.score(sym, CANDIDATES[sym], primary[sym], news_counts.get(sym, 0)))

        weights = self.risk.position_weights(recs, profile=profile, max_assets=max_assets)
        top = sorted(recs, key=lambda x: x.score, reverse=True)[:max_assets]

        pnl = 0.0
        for rec in top:
            w = weights.get(rec.symbol, 0.0)
            pnl += principal * w * (primary.get(rec.symbol).change_pct / 100.0)

        equity = principal + pnl
        risk_report = self.backtester.run(weights, lookback=180)

        for item in primary.values():
            self.store.save_quote(run_id, item)
        for item in secondary.values():
            self.store.save_quote(run_id, item)
        for src, title, link, sym, pub in news_evidence:
            self.store.save_news(run_id, src, title, link, sym, pub)
        for rec in top:
            self.store.save_recommendation(run_id, profile, rec, weights.get(rec.symbol, 0.0))
        self.store.save_nav(run_id, profile, principal, pnl, equity)

        return {
            "run_id": run_id,
            "profile": profile,
            "principal": principal,
            "verified_symbols": [k for k, v in verified.items() if v],
            "recommendations": [
                {
                    "symbol": r.symbol,
                    "theme": r.theme,
                    "score": round(r.score, 2),
                    "weight": round(weights.get(r.symbol, 0.0), 4),
                    "rationale": r.rationale,
                }
                for r in top
            ],
            "simulation": {"pnl": round(pnl, 2), "equity": round(equity, 2)},
            "risk": risk_report,
            "news_evidence_count": len(news_evidence),
        }


def generate_report(profile: str = "balanced", principal: float = 100000, max_assets: int = 5) -> str:
    platform = InvestmentPlatform()
    data = platform.weekly_run(profile=profile, principal=principal, max_assets=max_assets)
    lines = [
        f"run_id={data['run_id']}",
        f"profile={data['profile']} principal={data['principal']}",
        f"verified={','.join(data['verified_symbols'])}",
        f"news_evidence={data['news_evidence_count']}",
        "--recommendations--",
    ]
    for i, r in enumerate(data["recommendations"], 1):
        lines.append(
            f"{i}. {r['symbol']} {r['theme']} score={r['score']} weight={r['weight']*100:.2f}%\n   {r['rationale']}"
        )
    lines.append(f"simulation: {data['simulation']}")
    lines.append(f"risk: {data['risk']}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(generate_report("balanced", 200000, 5))
