"""
StockMonitor — Modulo di analisi mercato tramite Finnhub API
"""

import json
import asyncio
import aiohttp
from datetime import datetime, timezone
from pathlib import Path

FINNHUB_BASE = "https://finnhub.io/api/v1"

# Titoli di riferimento per il check dei volumi anomali
WATCHLIST_UNIVERSO = [
    # USA Large Cap
    "AAPL","MSFT","GOOGL","AMZN","NVDA","META","TSLA","BRK.B","JPM","V",
    "UNH","XOM","LLY","JNJ","WMT","MA","PG","HD","CVX","MRK",
    # ETF
    "SPY","QQQ","IWM","GLD","SLV",
    # Europa (ADR/listing US)
    "SAP","ASML","NVO","TM","SONY",
    # Crypto-relate
    "COIN","MSTR","RIOT","MARA",
]

DATA_FILE = Path("data/users.json")


class StockMonitor:
    def __init__(self, api_key: str):
        self.api_key = api_key
        DATA_FILE.parent.mkdir(exist_ok=True)
        if not DATA_FILE.exists():
            DATA_FILE.write_text(json.dumps({"watchlists": {}, "alerts": {}}))

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _load_data(self) -> dict:
        return json.loads(DATA_FILE.read_text())

    def _save_data(self, data: dict):
        DATA_FILE.write_text(json.dumps(data, indent=2))

    async def _get(self, endpoint: str, params: dict = None) -> dict:
        url = f"{FINNHUB_BASE}/{endpoint}"
        p   = {"token": self.api_key, **(params or {})}
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=p, timeout=aiohttp.ClientTimeout(total=10)) as r:
                if r.status != 200:
                    raise Exception(f"API error {r.status}")
                return await r.json()

    # ── Dati di mercato ──────────────────────────────────────────────────────

    async def get_quote(self, symbol: str) -> dict:
        """Prezzo e variazione corrente."""
        return await self._get("quote", {"symbol": symbol})

    async def get_market_news(self, category: str = "general") -> list:
        """News generali di mercato."""
        data = await self._get("news", {"category": category})
        out  = []
        for n in data[:20]:
            out.append({
                "headline": n.get("headline", ""),
                "url":      n.get("url", ""),
                "source":   n.get("source", ""),
                "time":     datetime.fromtimestamp(
                    n.get("datetime", 0), tz=timezone.utc
                ).strftime("%d/%m %H:%M"),
            })
        return out

    async def get_company_news(self, symbol: str) -> list:
        """News specifiche per un simbolo (ultimi 7 giorni)."""
        from datetime import timedelta
        today = datetime.now(tz=timezone.utc)
        week  = today - timedelta(days=7)
        data  = await self._get("company-news", {
            "symbol": symbol,
            "from":   week.strftime("%Y-%m-%d"),
            "to":     today.strftime("%Y-%m-%d"),
        })
        out = []
        for n in data[:10]:
            out.append({
                "headline": n.get("headline", ""),
                "url":      n.get("url", ""),
                "source":   n.get("source", ""),
                "time":     datetime.fromtimestamp(
                    n.get("datetime", 0), tz=timezone.utc
                ).strftime("%d/%m %H:%M"),
            })
        return out

    async def get_news_sentiment(self, symbol: str) -> dict:
        """Sentiment delle news per simbolo."""
        try:
            return await self._get("news-sentiment", {"symbol": symbol})
        except:
            return {}

    async def get_stock_analysis(self, symbol: str) -> dict:
        """Analisi completa: quote + news + sentiment."""
        quote, news, sentiment = await asyncio.gather(
            self.get_quote(symbol),
            self.get_company_news(symbol),
            self.get_news_sentiment(symbol),
            return_exceptions=True
        )
        return {
            "quote":     quote     if not isinstance(quote, Exception)     else {},
            "news":      news      if not isinstance(news, Exception)      else [],
            "sentiment": sentiment if not isinstance(sentiment, Exception) else {},
        }

    async def get_unusual_volume(self) -> list:
        """
        Trova titoli con volume anomalo rispetto alla media.
        Usa la lista WATCHLIST_UNIVERSO come universo di ricerca.
        """
        tasks   = [self.get_quote(s) for s in WATCHLIST_UNIVERSO]
        quotes  = await asyncio.gather(*tasks, return_exceptions=True)
        results = []
        for symbol, q in zip(WATCHLIST_UNIVERSO, quotes):
            if isinstance(q, Exception):
                continue
            current_vol = q.get("v",  0)
            avg_vol     = q.get("av", 1) or 1
            price       = q.get("c",  0)
            change      = q.get("dp", 0)
            ratio       = current_vol / avg_vol if avg_vol else 0
            if ratio >= 1.5 and price > 0:          # volume almeno 1.5x la media
                results.append({
                    "symbol":       symbol,
                    "price":        price,
                    "change":       change,
                    "volume":       current_vol,
                    "avg_volume":   avg_vol,
                    "volume_ratio": ratio,
                })
        results.sort(key=lambda x: x["volume_ratio"], reverse=True)
        return results[:15]

    # ── Watchlist / Alert ────────────────────────────────────────────────────

    def get_watchlist(self, user_id: str) -> list:
        data = self._load_data()
        return data["watchlists"].get(user_id, [])

    def add_to_watchlist(self, user_id: str, symbol: str):
        data = self._load_data()
        wl   = data["watchlists"].setdefault(user_id, [])
        if symbol not in wl:
            wl.append(symbol)
        self._save_data(data)

    def remove_from_watchlist(self, user_id: str, symbol: str):
        data = self._load_data()
        wl   = data["watchlists"].get(user_id, [])
        if symbol in wl:
            wl.remove(symbol)
        self._save_data(data)

    def set_alert(self, user_id: str, active: bool):
        data = self._load_data()
        data["alerts"][user_id] = active
        self._save_data(data)

    async def check_alerts(self) -> dict:
        """
        Controlla tutti gli utenti con alert attivi
        e invia notifiche se un titolo varia > 3% o ha volume anomalo.
        """
        data    = self._load_data()
        to_send = {}

        for user_id, active in data["alerts"].items():
            if not active:
                continue
            wl = data["watchlists"].get(user_id, [])
            if not wl:
                continue

            msgs = []
            for symbol in wl:
                try:
                    q      = await self.get_quote(symbol)
                    change = q.get("dp", 0)
                    price  = q.get("c",  0)
                    vol    = q.get("v",  0)
                    avg_v  = q.get("av", 1) or 1
                    ratio  = vol / avg_v

                    alerts = []
                    if abs(change) >= 3:
                        emoji = "🚀" if change > 0 else "💥"
                        alerts.append(f"{emoji} Variazione: `{change:+.2f}%`")
                    if ratio >= 2:
                        alerts.append(f"🔥 Volume anomalo: `{ratio:.1f}x` la media")

                    if alerts:
                        msg  = f"⚠️ *ALERT: {symbol}*\n"
                        msg += f"💵 Prezzo: `${price:.2f}`\n"
                        msg += "\n".join(alerts)
                        msg += "\n\n_Solo informativo — non è consiglio finanziario._"
                        msgs.append(msg)
                except:
                    pass

            if msgs:
                to_send[user_id] = msgs

        return to_send
