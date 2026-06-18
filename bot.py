#!/usr/bin/env python3
"""
StockRumors Monitor Bot - Telegram Bot per monitoraggio rumors azionari
"""

import os
import asyncio
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    ContextTypes, MessageHandler, filters
)
from monitor import StockMonitor

# Configura logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Carica token da variabili d'ambiente
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "8892729477:AAFNLQT5vpra9at5-w7_v9_c6j7Z1gyYK6U)
FINNHUB_KEY    = os.getenv("FINNHUB_KEY",    "d8pt2j9r01qtgb4j5glgd8pt2j9r01qtgb4j5gm0")

monitor = StockMonitord8pt2j9r01qtgb4j5glgd8pt2j9r01qtgb4j5gm0)

# ─── COMANDI ────────────────────────────────────────────────────────────────

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🔍 Cerca Titolo",       callback_data="search")],
        [InlineKeyboardButton("📰 Ultime News",         callback_data="news")],
        [InlineKeyboardButton("🔥 Volume Anomalo",      callback_data="unusual_volume")],
        [InlineKeyboardButton("⭐ I Miei Watchlist",    callback_data="watchlist")],
        [InlineKeyboardButton("ℹ️ Aiuto",              callback_data="help")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "📈 *StockRumors Monitor*\n\n"
        "Benvenuto! Monitoro rumors, news e movimenti anomali "
        "su titoli di tutte le borse mondiali.\n\n"
        "⚠️ _Questo bot è solo informativo. Non costituisce consiglio finanziario._",
        reply_markup=reply_markup,
        parse_mode="Markdown"
    )

async def help_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 *Comandi disponibili:*\n\n"
        "/start — Menu principale\n"
        "/news — Ultime news finanziarie\n"
        "/cerca SYMBOL — Cerca un titolo (es: /cerca AAPL)\n"
        "/watchlist — Vedi i tuoi titoli salvati\n"
        "/aggiungi SYMBOL — Aggiungi alla watchlist\n"
        "/rimuovi SYMBOL — Rimuovi dalla watchlist\n"
        "/volume — Titoli con volume anomalo\n"
        "/alert on/off — Attiva/disattiva alert automatici\n\n"
        "⚠️ _Solo a scopo informativo._",
        parse_mode="Markdown"
    )

async def news_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = await update.message.reply_text("⏳ Recupero news in corso...")
    try:
        news_list = await monitor.get_market_news()
        text = "📰 *Ultime News di Mercato*\n\n"
        for n in news_list[:8]:
            text += f"• [{n['headline'][:60]}...]({n['url']})\n"
            text += f"  🕐 {n['time']} | 📌 {n['source']}\n\n"
        await msg.edit_text(text, parse_mode="Markdown", disable_web_page_preview=True)
    except Exception as e:
        await msg.edit_text(f"❌ Errore: {e}")

async def cerca_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text("Usage: /cerca SYMBOL\nEs: /cerca AAPL")
        return
    symbol = ctx.args[0].upper()
    msg = await update.message.reply_text(f"⏳ Analisi {symbol} in corso...")
    try:
        data = await monitor.get_stock_analysis(symbol)
        sentiment = data.get("sentiment", {})
        quote     = data.get("quote", {})
        news      = data.get("news", [])

        # Emoji trend
        change = quote.get("dp", 0)
        trend  = "🟢" if change > 0 else ("🔴" if change < 0 else "⚪")

        text = (
            f"📊 *{symbol}* {trend}\n\n"
            f"💵 Prezzo: `${quote.get('c', 'N/A')}`\n"
            f"📈 Variazione: `{change:.2f}%`\n"
            f"📦 Volume: `{quote.get('v', 'N/A'):,}`\n\n"
            f"🧠 *Sentiment News* (ultimi 7gg)\n"
            f"  Positivo: {sentiment.get('positiveNews', 0)}\n"
            f"  Negativo: {sentiment.get('negativeNews', 0)}\n\n"
            f"📰 *Ultime News:*\n"
        )
        for n in news[:4]:
            text += f"• [{n['headline'][:55]}...]({n['url']})\n"

        keyboard = [
            [InlineKeyboardButton(f"⭐ Aggiungi a Watchlist", callback_data=f"add_{symbol}")],
            [InlineKeyboardButton("🔄 Aggiorna",             callback_data=f"refresh_{symbol}")],
        ]
        await msg.edit_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown",
            disable_web_page_preview=True
        )
    except Exception as e:
        await msg.edit_text(f"❌ Errore per {symbol}: {e}")

async def volume_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = await update.message.reply_text("⏳ Analisi volumi anomali in corso...")
    try:
        results = await monitor.get_unusual_volume()
        text = "🔥 *Titoli con Volume Anomalo*\n\n"
        for r in results[:10]:
            text += (
                f"• *{r['symbol']}* — Vol ratio: `{r['volume_ratio']:.1f}x`\n"
                f"  Prezzo: `${r['price']:.2f}` | Var: `{r['change']:.2f}%`\n\n"
            )
        text += "\n⚠️ _Volume anomalo non è segnale di acquisto._"
        await msg.edit_text(text, parse_mode="Markdown")
    except Exception as e:
        await msg.edit_text(f"❌ Errore: {e}")

async def watchlist_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    wl = monitor.get_watchlist(user_id)
    if not wl:
        await update.message.reply_text(
            "📋 La tua watchlist è vuota.\nUsa /aggiungi SYMBOL per aggiungere titoli."
        )
        return
    msg = await update.message.reply_text("⏳ Aggiorno watchlist...")
    text = "⭐ *La tua Watchlist*\n\n"
    for symbol in wl:
        try:
            quote  = await monitor.get_quote(symbol)
            change = quote.get("dp", 0)
            trend  = "🟢" if change > 0 else ("🔴" if change < 0 else "⚪")
            text  += f"{trend} *{symbol}* — `${quote.get('c','N/A')}` ({change:+.2f}%)\n"
        except:
            text += f"⚪ *{symbol}* — dati non disponibili\n"
    await msg.edit_text(text, parse_mode="Markdown")

async def aggiungi_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text("Usage: /aggiungi SYMBOL\nEs: /aggiungi TSLA")
        return
    symbol  = ctx.args[0].upper()
    user_id = str(update.effective_user.id)
    monitor.add_to_watchlist(user_id, symbol)
    await update.message.reply_text(f"✅ *{symbol}* aggiunto alla watchlist!", parse_mode="Markdown")

async def rimuovi_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text("Usage: /rimuovi SYMBOL")
        return
    symbol  = ctx.args[0].upper()
    user_id = str(update.effective_user.id)
    monitor.remove_from_watchlist(user_id, symbol)
    await update.message.reply_text(f"🗑️ *{symbol}* rimosso dalla watchlist.", parse_mode="Markdown")

async def alert_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if not ctx.args or ctx.args[0].lower() not in ("on", "off"):
        await update.message.reply_text("Usage: /alert on oppure /alert off")
        return
    stato = ctx.args[0].lower() == "on"
    monitor.set_alert(user_id, stato)
    emoji = "✅" if stato else "🔕"
    await update.message.reply_text(
        f"{emoji} Alert automatici {'attivati' if stato else 'disattivati'}."
    )

# ─── CALLBACK BUTTONS ───────────────────────────────────────────────────────

async def button_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "news":
        await query.message.reply_text("Usa /news per le ultime news.")
    elif data == "unusual_volume":
        await query.message.reply_text("Usa /volume per i volumi anomali.")
    elif data == "watchlist":
        await query.message.reply_text("Usa /watchlist per la tua watchlist.")
    elif data == "help":
        await query.message.reply_text("Usa /help per i comandi.")
    elif data == "search":
        await query.message.reply_text("Scrivi /cerca SYMBOL\nEs: /cerca AAPL")
    elif data.startswith("add_"):
        symbol  = data.split("_", 1)[1]
        user_id = str(update.effective_user.id)
        monitor.add_to_watchlist(user_id, symbol)
        await query.message.reply_text(f"✅ {symbol} aggiunto alla watchlist!")
    elif data.startswith("refresh_"):
        symbol = data.split("_", 1)[1]
        fake_update = update
        fake_update.callback_query.message.text = f"/cerca {symbol}"
        ctx.args = [symbol]
        await cerca_cmd(query, ctx)

# ─── ALERT AUTOMATICI ───────────────────────────────────────────────────────

async def send_alerts(app: Application):
    """Invia alert periodici agli utenti con watchlist attiva."""
    while True:
        await asyncio.sleep(300)  # ogni 5 minuti
        try:
            alerts = await monitor.check_alerts()
            for user_id, messages in alerts.items():
                for msg_text in messages:
                    try:
                        await app.bot.send_message(
                            chat_id=int(user_id),
                            text=msg_text,
                            parse_mode="Markdown"
                        )
                    except Exception as e:
                        logger.error(f"Errore alert per {user_id}: {e}")
        except Exception as e:
            logger.error(f"Errore nel ciclo alert: {e}")

# ─── MAIN ───────────────────────────────────────────────────────────────────

def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start",     start))
    app.add_handler(CommandHandler("help",      help_cmd))
    app.add_handler(CommandHandler("news",      news_cmd))
    app.add_handler(CommandHandler("cerca",     cerca_cmd))
    app.add_handler(CommandHandler("volume",    volume_cmd))
    app.add_handler(CommandHandler("watchlist", watchlist_cmd))
    app.add_handler(CommandHandler("aggiungi",  aggiungi_cmd))
    app.add_handler(CommandHandler("rimuovi",   rimuovi_cmd))
    app.add_handler(CommandHandler("alert",     alert_cmd))
    app.add_handler(CallbackQueryHandler(button_handler))

    # Avvia task alert in background
    loop = asyncio.get_event_loop()
    loop.create_task(send_alerts(app))

    logger.info("🤖 Bot avviato!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
