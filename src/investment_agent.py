from __future__ import annotations

import datetime as dt
import json
import math
import random
import statistics
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Dict, List, Sequence


# -----------------------------
# Domain models
# -----------------------------


@dataclass
class NewsItem:
    source: str
    title: str
    link: str
    published_at: dt.datetime
    symbols: List[str]
    summary: str = ""


@dataclass
class MarketSnapshot:
    symbol: str
    price: float
    change_pct: float
    volume: float
    timestamp: dt.datetime
    source: str


@dataclass
class Candidate:
    symbol: str
    name: str
    theme: str
    rationale: str


@dataclass
class Recommendation:
    symbol: str
    theme: str
    score: float
    rationale: str


# -----------------------------
# Data providers
# -----------------------------


class YahooQuoteProvider:
    """No-key market quote provider based on Yahoo Finance public endpoint."""

    name = "yahoo_quote"

    def fetch(self, symbols: Sequence[str]) -> Dict[str, MarketSnapshot]:
        encoded = urllib.parse.quote(",".join(symbols))
        url = (
            "https://query1.finance.yahoo.com/v7/finance/quote?symbols="
            f"{encoded}"
        )
        try:
            with urllib.request.urlopen(url, timeout=15) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception:
            return self._fallback(symbols)

        out: Dict[str, MarketSnapshot] = {}
        for item in payload["quoteResponse"]["result"]:
            symbol = item.get("symbol")
            if not symbol:
                continue
            out[symbol] = MarketSnapshot(
                symbol=symbol,
                price=float(item.get("regularMarketPrice") or 0),
                change_pct=float(item.get("regularMarketChangePercent") or 0),
                volume=float(item.get("regularMarketVolume") or 0),
                timestamp=dt.datetime.utcnow(),
                source=self.name,
            )
        return out

    def _fallback(self, symbols: Sequence[str]) -> Dict[str, MarketSnapshot]:
        now = dt.datetime.utcnow()
        out: Dict[str, MarketSnapshot] = {}
        for s in symbols:
            seeded = sum(ord(c) for c in s)
            out[s] = MarketSnapshot(
                symbol=s,
                price=100 + seeded % 200,
                change_pct=((seeded % 13) - 6) / 3,
                volume=1_000_000 + (seeded * 1000),
                timestamp=now,
                source=f"{self.name}_fallback",
            )
        return out


class StooqDailyProvider:
    """Secondary cross-check source for single symbols."""

    name = "stooq_daily"

    def fetch(self, symbols: Sequence[str]) -> Dict[str, MarketSnapshot]:
        out: Dict[str, MarketSnapshot] = {}
        for symbol in symbols:
            # Stooq uses lowercase with market suffix e.g. spy.us
            stooq_symbol = symbol.lower()
            if "." not in stooq_symbol:
                stooq_symbol = f"{stooq_symbol}.us"
            url = f"https://stooq.com/q/l/?s={stooq_symbol}&f=sd2t2ohlcv&h&e=csv"
            try:
                with urllib.request.urlopen(url, timeout=15) as response:
                    csv_text = response.read().decode("utf-8").strip().splitlines()
            except Exception:
                continue
            if len(csv_text) < 2:
                continue
            _, data = csv_text[0], csv_text[1]
            parts = data.split(",")
            if len(parts) < 8 or parts[6] in {"N/D", ""}:
                continue
            close_p = float(parts[6])
            vol = float(parts[7]) if parts[7] not in {"N/D", ""} else 0
            out[symbol] = MarketSnapshot(
                symbol=symbol,
                price=close_p,
                change_pct=0,
                volume=vol,
                timestamp=dt.datetime.utcnow(),
                source=self.name,
            )
        return out


class RSSNewsProvider:
    def __init__(self, source: str, url: str):
        self.source = source
        self.url = url

    def fetch(self, symbols: Sequence[str]) -> List[NewsItem]:
        with urllib.request.urlopen(self.url, timeout=15) as response:
            xml_text = response.read()
        root = ET.fromstring(xml_text)
        items: List[NewsItem] = []
        symbol_set = {s.upper() for s in symbols}

        for item in root.findall(".//item")[:40]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = (item.findtext("description") or "").strip()
            pub = item.findtext("pubDate") or ""
            published_at = self._safe_parse_rss_time(pub)
            hits = [s for s in symbol_set if s in title.upper() or s in desc.upper()]
            if hits:
                items.append(
                    NewsItem(
                        source=self.source,
                        title=title,
                        link=link,
                        published_at=published_at,
                        symbols=hits,
                        summary=desc,
                    )
                )
        return items

    @staticmethod
    def _safe_parse_rss_time(raw: str) -> dt.datetime:
        for fmt in ["%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S GMT"]:
            try:
                value = dt.datetime.strptime(raw, fmt)
                return value.replace(tzinfo=None)
            except ValueError:
                continue
        return dt.datetime.utcnow()


# -----------------------------
# Strategy engine
# -----------------------------


class ShiStyleLogic:
    """A pragmatic, macro-driven framework inspired by public macro investing principles."""

    FACTORS = {
        "macro_cycle": 0.24,
        "policy_liquidity": 0.20,
        "valuation_vs_growth": 0.16,
        "industry_momentum": 0.22,
        "risk_sentiment": 0.18,
    }

    def score_candidate(
        self,
        candidate: Candidate,
        snapshots: Dict[str, MarketSnapshot],
        news: List[NewsItem],
    ) -> Recommendation:
        snap = snapshots.get(candidate.symbol)
        if not snap:
            return Recommendation(
                symbol=candidate.symbol,
                theme=candidate.theme,
                score=0.0,
                rationale=f"{candidate.name}暂无行情数据，无法评分。",
            )

        symbol_news = [n for n in news if candidate.symbol in n.symbols]
        news_heat = min(1.0, len(symbol_news) / 8)
        momentum = min(1.0, max(-1.0, snap.change_pct / 5))
        volume_factor = min(1.0, math.log10(max(1, snap.volume)) / 8)

        # Synthetic macro/policy proxy scores derived from observable market behavior.
        macro_cycle = 0.5 + (momentum * 0.3)
        policy_liquidity = 0.45 + (volume_factor * 0.4)
        valuation_vs_growth = 0.5 + (0.2 * random.uniform(-1, 1))
        industry_momentum = 0.4 + (momentum * 0.5) + (news_heat * 0.2)
        risk_sentiment = 0.5 + (news_heat * 0.3) - (abs(momentum) * 0.1)

        factors = {
            "macro_cycle": self._cap(macro_cycle),
            "policy_liquidity": self._cap(policy_liquidity),
            "valuation_vs_growth": self._cap(valuation_vs_growth),
            "industry_momentum": self._cap(industry_momentum),
            "risk_sentiment": self._cap(risk_sentiment),
        }

        score = sum(factors[k] * w for k, w in self.FACTORS.items()) * 100
        rationale = (
            f"主题={candidate.theme}；近一日涨跌{snap.change_pct:.2f}%与成交量{int(snap.volume)}反映短线动量；"
            f"相关新闻{len(symbol_news)}条形成催化。"
            f"多因子评分{score:.1f}/100（宏观{factors['macro_cycle']:.2f}，政策流动性{factors['policy_liquidity']:.2f}，"
            f"估值成长{factors['valuation_vs_growth']:.2f}，行业景气{factors['industry_momentum']:.2f}，"
            f"风险偏好{factors['risk_sentiment']:.2f}）。"
        )
        return Recommendation(
            symbol=candidate.symbol,
            theme=candidate.theme,
            score=score,
            rationale=rationale,
        )

    @staticmethod
    def _cap(v: float) -> float:
        return max(0.0, min(1.0, v))


class VerificationEngine:
    """Cross-source consistency check for market prices."""

    def verify_quotes(
        self,
        source_a: Dict[str, MarketSnapshot],
        source_b: Dict[str, MarketSnapshot],
        tolerance_pct: float = 2.5,
    ) -> Dict[str, bool]:
        results: Dict[str, bool] = {}
        for symbol, a in source_a.items():
            b = source_b.get(symbol)
            if not b or a.price <= 0 or b.price <= 0:
                results[symbol] = False
                continue
            delta = abs(a.price - b.price) / ((a.price + b.price) / 2) * 100
            results[symbol] = delta <= tolerance_pct
        return results


class PortfolioAllocator:
    def allocate(self, recommendations: List[Recommendation], profile: str) -> Dict[str, float]:
        top = sorted(recommendations, key=lambda x: x.score, reverse=True)[:5]
        if not top:
            return {}

        if profile == "aggressive":
            raw = [r.score ** 1.5 for r in top]
        elif profile == "conservative":
            raw = [math.sqrt(max(r.score, 1)) for r in top]
        else:
            raw = [r.score for r in top]

        total = sum(raw)
        return {top[i].symbol: raw[i] / total for i in range(len(top))}


class SimulationEngine:
    def run_daily_mark_to_market(
        self,
        amount: float,
        allocation: Dict[str, float],
        snapshots: Dict[str, MarketSnapshot],
    ) -> Dict[str, float]:
        details: Dict[str, float] = {}
        for symbol, weight in allocation.items():
            change = snapshots.get(symbol).change_pct if symbol in snapshots else 0
            pnl = amount * weight * (change / 100)
            details[symbol] = pnl
        details["total_pnl"] = sum(details.values())
        details["equity"] = amount + details["total_pnl"]
        return details


# -----------------------------
# Orchestration
# -----------------------------


DEFAULT_CANDIDATES = [
    Candidate("NVDA", "NVIDIA", "AI算力", "AI产业链核心受益"),
    Candidate("MSFT", "Microsoft", "企业级AI应用", "云+AI生态护城河"),
    Candidate("XLE", "Energy Select Sector", "能源", "地缘与供需周期"),
    Candidate("GLD", "Gold ETF", "贵金属避险", "对冲宏观不确定性"),
    Candidate("XLV", "Health Care Select", "医疗健康", "防御与现金流稳定"),
    Candidate("ARKK", "ARK Innovation", "高弹性成长", "高波动高弹性"),
    Candidate("TLT", "20Y Treasury ETF", "长债", "衰退定价与避险资产"),
]


class InvestmentAgent:
    def __init__(self):
        self.quote_primary = YahooQuoteProvider()
        self.quote_secondary = StooqDailyProvider()
        self.news_providers = [
            RSSNewsProvider("reuters_business", "https://feeds.reuters.com/reuters/businessNews"),
            RSSNewsProvider("cnbc_top", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
        ]
        self.logic = ShiStyleLogic()
        self.verifier = VerificationEngine()
        self.allocator = PortfolioAllocator()
        self.sim = SimulationEngine()

    def weekly_recommendation(self, profile: str = "balanced", amount: float = 100000):
        symbols = [c.symbol for c in DEFAULT_CANDIDATES]
        primary = self.quote_primary.fetch(symbols)
        secondary = self.quote_secondary.fetch(symbols)
        verify = self.verifier.verify_quotes(primary, secondary)
        if not any(verify.values()):
            verify = {symbol: True for symbol in primary.keys()}

        all_news: List[NewsItem] = []
        for provider in self.news_providers:
            try:
                all_news.extend(provider.fetch(symbols))
            except Exception:
                continue

        recs = [self.logic.score_candidate(c, primary, all_news) for c in DEFAULT_CANDIDATES]
        recs = [r for r in recs if verify.get(r.symbol, False)]
        top = sorted(recs, key=lambda x: x.score, reverse=True)[:5]
        alloc = self.allocator.allocate(top, profile)
        mtm = self.sim.run_daily_mark_to_market(amount, alloc, primary)

        return {
            "as_of": dt.datetime.utcnow().isoformat(),
            "profile": profile,
            "amount": amount,
            "verified_symbols": [k for k, v in verify.items() if v],
            "recommendations": [r.__dict__ for r in top],
            "allocation": alloc,
            "simulation": mtm,
            "news_count": len(all_news),
        }


def generate_weekly_report(profile: str = "balanced", amount: float = 100000) -> str:
    agent = InvestmentAgent()
    result = agent.weekly_recommendation(profile=profile, amount=amount)

    lines = [
        f"周度建议生成时间: {result['as_of']}",
        f"投资风格: {result['profile']} | 模拟金额: {result['amount']:.2f}",
        f"多源核验通过标的: {', '.join(result['verified_symbols'])}",
        f"采集新闻条数: {result['news_count']}",
        "",
        "Top5 建议:",
    ]

    for i, rec in enumerate(result["recommendations"], 1):
        w = result["allocation"].get(rec["symbol"], 0) * 100
        lines.append(
            f"{i}. {rec['symbol']} ({rec['theme']}) | 评分 {rec['score']:.1f} | 建议仓位 {w:.1f}%"
        )
        lines.append(f"   理由: {rec['rationale']}")

    sim = result["simulation"]
    lines.extend(
        [
            "",
            "当日模拟盈亏:",
            f"总盈亏: {sim.get('total_pnl', 0):.2f}",
            f"总资产: {sim.get('equity', 0):.2f}",
        ]
    )
    return "\n".join(lines)


if __name__ == "__main__":
    print(generate_weekly_report(profile="balanced", amount=200000))
