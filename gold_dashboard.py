import streamlit as st
import requests
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timezone, timedelta
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="Gold Scalper Pro", page_icon="🏆", layout="centered")

# --- AUTO REFRESH & SETTINGS ---
col_top1, col_top2 = st.columns([2, 1])
with col_top1:
    st.title("🏆 Gold Scalper Pro")
with col_top2:
    auto_ref = st.toggle("⚡ Auto-Refresh (15s)", value=True)

if auto_ref:
    st_autorefresh(interval=15000, key="gold_refresh")

# --- 1. MACRO DRIVERS: DXY & US 10Y BOND YIELDS ---
@st.cache_data(ttl=60)
def get_macro_drivers():
    drivers = {}
    for key, ticker in [("DXY", "DX-Y.NYB"), ("US10Y", "^TNX")]:
        try:
            t = yf.Ticker(ticker)
            hist = t.history(period="2d", interval="15m")
            if len(hist) >= 2:
                curr = float(hist['Close'].iloc[-1])
                prev_day_close = float(t.history(period="5d", interval="1d")['Close'].iloc[-2])
                chg_pct = ((curr - prev_day_close) / prev_day_close) * 100
                drivers[key] = {"val": round(curr, 3 if key == "US10Y" else 2), "chg": round(chg_pct, 2)}
        except Exception:
            drivers[key] = None
    return drivers

# --- 2. HIGH-IMPACT USD NEWS CALENDAR (FOREXFACTORY FEED) ---
@st.cache_data(ttl=600)
def get_usd_news():
    try:
        url = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
        events = requests.get(url, timeout=8).json()
        now_utc = datetime.now(timezone.utc)
        today_pkt = (now_utc + timedelta(hours=5)).date()
        
        usd_high = []
        urgent_alert = None
        for ev in events:
            if ev.get("country") == "USD" and ev.get("impact") == "High":
                ev_time_utc = datetime.fromisoformat(ev["date"].replace("Z", "+00:00"))
                ev_time_pkt = ev_time_utc + timedelta(hours=5)
                if ev_time_pkt.date() == today_pkt:
                    diff_mins = (ev_time_utc - now_utc).total_seconds() / 60
                    time_str = ev_time_pkt.strftime("%I:%M %p PKT")
                    usd_high.append(f"**{time_str}** — {ev['title']} (Forecast: {ev.get('forecast', 'N/A')})")
                    if -20 <= diff_mins <= 30:
                        urgent_alert = f"🚨 HIGH-IMPACT USD NEWS ALERT: '{ev['title']}' at {time_str} (Spread & Slippage Risk!)"
        return usd_high, urgent_alert
    except Exception:
        return [], None

# --- 3. GOLD OHLCV DATA (KUCOIN -> OKX) ---
@st.cache_data(ttl=12)
def get_ohlcv_df(timeframe, limit=200):
    kc_map = {'1m': '1min', '5m': '5min', '15m': '15min', '1h': '1hour', '4h': '4hour'}
    try:
        url = f"https://api.kucoin.com/api/v1/market/candles?type={kc_map[timeframe]}&symbol=PAXG-USDT"
        res = requests.get(url, timeout=8).json()
        if res.get("code") == "200000" and res.get("data"):
            raw = res["data"][:limit][::-1]
            df = pd.DataFrame(raw, columns=['time', 'open', 'close', 'high', 'low', 'volume', 'turnover'])
            for col in ['open', 'high', 'low', 'close', 'volume']:
                df[col] = df[col].astype(float)
            return df[['time', 'open', 'high', 'low', 'close', 'volume']]
    except Exception:
        pass

    okx_map = {'1m': '1m', '5m': '5m', '15m': '15m', '1h': '1H', '4h': '4H'}
    try:
        url = f"https://www.okx.com/api/v5/market/candles?instId=PAXG-USDT&bar={okx_map[timeframe]}&limit={limit}"
        res = requests.get(url, timeout=8).json()
        if res.get("code") == "0" and res.get("data"):
            raw = res["data"][::-1]
            df = pd.DataFrame(raw, columns=['time', 'open', 'high', 'low', 'close', 'volume', 'volCcy', 'volCcyQuote', 'confirm'])
            for col in ['open', 'high', 'low', 'close', 'volume']:
                df[col] = df[col].astype(float)
            return df[['time', 'open', 'high', 'low', 'close', 'volume']]
    except Exception:
        pass
    return None

@st.cache_data(ttl=300)
def get_prev_day_hl():
    try:
        url = "https://api.kucoin.com/api/v1/market/candles?type=1day&symbol=PAXG-USDT"
        res = requests.get(url, timeout=8).json()
        if res.get("code") == "200000" and len(res["data"]) >= 2:
            prev = res["data"][1]
            return round(float(prev[3]), 2), round(float(prev[4]), 2)
    except Exception:
        pass
    return None, None

def get_session_pkt():
    pkt = datetime.now(timezone.utc) + timedelta(hours=5)
    h = pkt.hour
    if 13 <= h < 17: return f"🔥 LONDON KILLZONE ({pkt.strftime('%I:%M %p')} PKT)"
    elif 18 <= h < 22: return f"🚀 NY / LONDON OVERLAP ({pkt.strftime('%I:%M %p')} PKT)"
    elif 22 <= h or h < 2: return f"🇺🇸 NEW YORK LATE ({pkt.strftime('%I:%M %p')} PKT)"
    return f"💤 ASIAN SESSION ({pkt.strftime('%I:%M %p')} PKT)"

def get_order_flow():
    df1 = get_ohlcv_df('1m', 60)
    if df1 is None: return None
    def calc(sub):
        rng = (sub['high'] - sub['low']).replace(0, 0.001)
        buy_ratio = (sub['close'] - sub['low']) / rng
        buy_vol = (sub['volume'] * buy_ratio).sum()
        sell_vol = sub['volume'].sum() - buy_vol
        tot = buy_vol + sell_vol
        if tot == 0: return 0.0, 0.0, 50.0, 50.0
        return round(buy_vol, 2), round(sell_vol, 2), round((buy_vol/tot)*100, 1), round((sell_vol/tot)*100, 1)
    return {'1m': calc(df1.tail(1)), '5m': calc(df1.tail(5)), '15m': calc(df1.tail(15)), '1h': calc(df1.tail(60))}

def analyze_mtf(timeframes=['1m', '5m', '15m', '1h', '4h']):
    rows = []
    alerts = []
    for tf in timeframes:
        df = get_ohlcv_df(tf, 100)
        if df is None or len(df) < 35: continue
        ema12 = df['close'].ewm(span=12, adjust=False).mean()
        ema26 = df['close'].ewm(span=26, adjust=False).mean()
        macd = ema12 - ema26
        sig = macd.ewm(span=9, adjust=False).mean()

        if macd.iloc[-3] <= sig.iloc[-3] and macd.iloc[-2] > sig.iloc[-2]:
            m_stat = "🟢 CROSS UP CONFIRMED"
            alerts.append(f"⚡ **{tf.upper()} MACD Cross UP Confirmed!**")
        elif macd.iloc[-3] >= sig.iloc[-3] and macd.iloc[-2] < sig.iloc[-2]:
            m_stat = "🔴 CROSS DOWN CONFIRMED"
            alerts.append(f"⚡ **{tf.upper()} MACD Cross DOWN Confirmed!**")
        elif macd.iloc[-1] > sig.iloc[-1]:
            m_stat = "📈 Bullish"
        else:
            m_stat = "📉 Bearish"

        delta = df['close'].diff()
        gain = delta.where(delta > 0, 0.0).ewm(alpha=1/14, min_periods=14, adjust=False).mean()
        loss = (-delta.where(delta < 0, 0.0)).ewm(alpha=1/14, min_periods=14, adjust=False).mean()
        rsi = 100 - (100 / (1 + (gain / loss.replace(0, 0.0001))))
        rsi_ma = rsi.rolling(14).mean()

        curr_rsi = round(float(rsi.iloc[-1]), 1)
        rsi_sup = round(float(rsi.iloc[-32:-2].min()), 1)
        rsi_res = round(float(rsi.iloc[-32:-2].max()), 1)

        if rsi.iloc[-2] < rsi_sup and curr_rsi < rsi_sup:
            r_alert = f"🚨 Sup Broken (<{rsi_sup})"
            alerts.append(f"🚨 **{tf.upper()} RSI Support Broken (< {rsi_sup})!**")
        elif rsi.iloc[-3] <= rsi_ma.iloc[-3] and rsi.iloc[-2] > rsi_ma.iloc[-2]:
            r_alert = "🟢 RSI MA Cross UP"
        elif rsi.iloc[-3] >= rsi_ma.iloc[-3] and rsi.iloc[-2] < rsi_ma.iloc[-2]:
            r_alert = "🔴 RSI MA Cross DOWN"
        else:
            r_alert = f"Sup {rsi_sup} | Res {rsi_res}"

        rows.append({"TF": tf.upper(), "MACD": m_stat, "RSI": curr_rsi, "RSI Status": r_alert})
    return pd.DataFrame(rows), alerts

# --- HEADER & CONTROLS ---
st.caption(f"Live Institutional Overview • {get_session_pkt()}")
col_s1, col_s2, col_s3 = st.columns([1, 1, 1])
main_tf = col_s1.selectbox("Timeframe", ["15m", "5m", "1m"], index=0)
balance = col_s2.number_input("Balance ($)", min_value=10, value=200, step=10)
if col_s3.button("🔄 Refresh Now", use_container_width=True):
    st.cache_data.clear()
    st.rerun()

# --- NEWS & MACRO DRIVERS BAR ---
usd_news, urgent_news_alert = get_usd_news()
if urgent_news_alert:
    st.error(urgent_news_alert)

macro = get_macro_drivers()
dxy = macro.get("DXY")
us10y = macro.get("US10Y")

c_m1, c_m2, c_m3 = st.columns(3)
if dxy:
    dxy_bias = "Bullish Gold" if dxy['chg'] < 0 else "Bearish Gold"
    c_m1.metric("💵 DXY (US Dollar)", f"{dxy['val']}", f"{dxy['chg']}% ({dxy_bias})", delta_color="inverse")
else:
    c_m1.metric("💵 DXY (US Dollar)", "Loading...")

if us10y:
    y_bias = "Bullish Gold" if us10y['chg'] < 0 else "Bearish Gold"
    c_m2.metric("🏦 US 10Y Yield", f"{us10y['val']}%", f"{us10y['chg']}% ({y_bias})", delta_color="inverse")
else:
    c_m2.metric("🏦 US 10Y Yield", "Loading...")

# --- FETCH MAIN GOLD DATA ---
df = get_ohlcv_df(main_tf, 200)
if df is None:
    st.error("⚠️ Data feed busy, 5 second mein auto-refresh hoga...")
    st.stop()

price = round(float(df['close'].iloc[-1]), 2)
c_m3.metric("🥇 Gold (PAXG)", f"${price}")

# POC & VWAP
bins = np.linspace(df['low'].min(), df['high'].max(), 51)
typ = (df['high'] + df['low'] + df['close']) / 3
vp, edges = np.histogram(typ, bins=bins, weights=df['volume'])
idx = np.argmax(vp)
poc = round(float((edges[idx] + edges[idx + 1]) / 2), 2)

vwap_df = df.tail(96)
vwap = round(float((((vwap_df['high'] + vwap_df['low'] + vwap_df['close']) / 3) * vwap_df['volume']).sum() / vwap_df['volume'].sum()), 2)

# Smart Money A/D & 200 EMA
hl = (df['high'] - df['low']).replace(0, 0.001)
ad = ((((df['close'] - df['low']) - (df['high'] - df['close'])) / hl) * df['volume']).cumsum()
ema200 = round(float(df['close'].ewm(span=200, adjust=False).mean().iloc[-1]), 2)
ad_slope = ad.iloc[-1] - ad.iloc[-10]
p_slope = df['close'].iloc[-1] - df['close'].iloc[-10]
if ad_slope > 0 and p_slope <= 0: smart_money = "🟢 ACCUMULATION"
elif ad_slope < 0 and p_slope >= 0: smart_money = "🔴 DISTRIBUTION"
elif ad_slope > 0: smart_money = "📈 MARKUP"
else: smart_money = "📉 MARKDOWN"

# ATR, Lot Size & PDH/PDL
tr = pd.concat([df['high'] - df['low'], np.abs(df['high'] - df['close'].shift()), np.abs(df['low'] - df['close'].shift())], axis=1).max(axis=1)
atr = round(float(tr.rolling(14).mean().iloc[-1]), 2)
sl_usd = round(atr * 1.2, 2)
tp_usd = round(atr * 2.0, 2)
lot_size = max(0.01, round((balance * 0.01) / max(sl_usd, 0.5), 2))
pdh, pdl = get_prev_day_hl()

# Support / Resistance & Liquidity Sweep
sup = round(float(df['low'].iloc[-30:-2].min()), 2)
res = round(float(df['high'].iloc[-30:-2].max()), 2)
c_sweep, c_curr = df.iloc[-2], df.iloc[-1]
liq_status = "⏳ No Liquidity Sweep Yet"
liq_dir = "NONE"
live_alerts = []

if c_sweep['high'] > res and c_sweep['close'] < res:
    if c_curr['close'] < c_sweep['low']:
        liq_status, liq_dir = f"🔴 SELL CONFIRMED! High (${res}) Swept + MSS", "SELL"
        live_alerts.append(f"💧 **Liquidity Sweep SELL Confirmed** above ${res}!")
    else:
        liq_status = f"⚠️ High (${res}) Swept — Wait for ${round(c_sweep['low'], 2)} break"
        live_alerts.append(f"⚠️ **High (${res}) Liquidity Swept** — Watch for Sell setup!")
elif c_sweep['low'] < sup and c_sweep['close'] > sup:
    if c_curr['close'] > c_sweep['high']:
        liq_status, liq_dir = f"🟢 BUY CONFIRMED! Low (${sup}) Swept + MSS", "BUY"
        live_alerts.append(f"💧 **Liquidity Sweep BUY Confirmed** below ${sup}!")
    else:
        liq_status = f"⚠️ Low (${sup}) Swept — Wait for ${round(c_sweep['high'], 2)} break"
        live_alerts.append(f"⚠️ **Low (${sup}) Liquidity Swept** — Watch for Buy setup!")

# Candlestick Pattern + Pattern Break Detector
c1, c2 = df.iloc[-2], df.iloc[-3]
body1 = abs(c1['close'] - c1['open'])
range1 = c1['high'] - c1['low']
u_wick = c1['high'] - max(c1['open'], c1['close'])
l_wick = min(c1['open'], c1['close']) - c1['low']
pat_txt = "NONE (Consolidation)"

if (c2['close'] < c2['open']) and (c1['close'] > c1['open']) and (c1['close'] > c2['open']) and (c1['open'] < c2['close']):
    inv = round(float(c1['low']), 2)
    if price < inv:
        pat_txt = f"🚨 BULLISH ENGULFING BROKEN (< ${inv}) — WAIT!"
        live_alerts.append(pat_txt)
    else:
        pat_txt = f"🟢 BULLISH ENGULFING (Valid above ${inv})"
elif (c2['close'] > c2['open']) and (c1['close'] < c1['open']) and (c1['open'] > c2['close']) and (c1['close'] < c2['open']):
    inv = round(float(c1['high']), 2)
    if price > inv:
        pat_txt = f"🚨 BEARISH ENGULFING BROKEN (> ${inv}) — WAIT!"
        live_alerts.append(pat_txt)
    else:
        pat_txt = f"🔴 BEARISH ENGULFING (Valid below ${inv})"
elif l_wick > (body1 * 2) and u_wick < (body1 * 0.5) and range1 > 0:
    inv = round(float(c1['low']), 2)
    pat_txt = f"🚨 HAMMER BROKEN (< ${inv}) — WAIT!" if price < inv else f"🟢 BULLISH HAMMER (Valid above ${inv})"
elif u_wick > (body1 * 2) and l_wick < (body1 * 0.5) and range1 > 0:
    inv = round(float(c1['high']), 2)
    pat_txt = f"🚨 SHOOTING STAR BROKEN (> ${inv}) — WAIT!" if price > inv else f"🔴 SHOOTING STAR (Valid below ${inv})"

# FVG
fvg_txt = "No Active FVG Nearby"
for i in range(len(df) - 3, len(df) - 25, -1):
    cl, cr = df.iloc[i - 1], df.iloc[i + 1]
    if cr['low'] > cl['high'] and price >= cl['high']:
        fvg_txt = f"🟢 Bullish FVG: ${round(cl['high'], 2)} - ${round(cr['low'], 2)}"
        break
    elif cr['high'] < cl['low'] and price <= cl['low']:
        fvg_txt = f"🔴 Bearish FVG: ${round(cr['high'], 2)} - ${round(cl['low'], 2)}"
        break

flow = get_order_flow()
mtf_df, mtf_alerts = analyze_mtf()
live_alerts.extend(mtf_alerts)

# Confluence Score (Including DXY + Yields + Technicals)
buy_s, sell_s = 0, 0
if price > poc: buy_s += 15
else: sell_s += 15
if price > vwap: buy_s += 10
else: sell_s += 10
if price > ema200: buy_s += 10
else: sell_s += 10
if "ACCUMULATION" in smart_money or "MARKUP" in smart_money: buy_s += 15
else: sell_s += 15
if flow and flow['5m'][2] > 55: buy_s += 20
elif flow and flow['5m'][3] > 55: sell_s += 20
if liq_dir == "BUY": buy_s += 15
elif liq_dir == "SELL": sell_s += 15
if dxy and dxy['chg'] < 0: buy_s += 15
elif dxy and dxy['chg'] > 0: sell_s += 15

# --- VERDICT & LIVE ALERTS ---
st.divider()
if buy_s >= 70:
    st.success(f"### 🔥 STRONG BUY ({buy_s}%)\n**Lot:** {lot_size} | **SL:** -${sl_usd} | **TP:** +${tp_usd} | **ATR:** ${atr}")
elif sell_s >= 70:
    st.error(f"### 🔥 STRONG SELL ({sell_s}%)\n**Lot:** {lot_size} | **SL:** +${sl_usd} | **TP:** -${tp_usd} | **ATR:** ${atr}")
else:
    st.warning(f"### ⏳ WAIT / NO CLEAR EDGE\n**Buy Strength:** {buy_s}% | **Sell Strength:** {sell_s}% | **Lot:** {lot_size} | **ATR:** ${atr}")

if live_alerts:
    with st.expander(f"🔔 LIVE ALERTS ({len(live_alerts)} Active)", expanded=True):
        for a in live_alerts:
            st.markdown(f"- {a}")

# --- KEY LEVELS CARD ---
st.info(
    f"**🎯 POC:** ${poc} | **📊 VWAP:** ${vwap} | **📈 200 EMA:** ${ema200}\n\n"
    f"**💧 Liquidity:** {liq_status}\n\n"
    f"**🕯️ Candle Pattern:** {pat_txt}\n\n"
    f"**🏦 Smart Money:** {smart_money} | **🧲 FVG:** {fvg_txt}\n\n"
    f"**🛡️ Support:** ${sup} | **🚧 Resistance:** ${res} | **📅 Prev Day:** H ${pdh} / L ${pdl}"
)

# --- ORDER FLOW ---
if flow:
    st.subheader("⚖️ Buyers vs Sellers Pressure")
    for tf_lbl, key in [("Last 1 Min", "1m"), ("Last 5 Min", "5m"), ("Last 15 Min", "15m"), ("Last 1 Hour", "1h")]:
        bv, sv, bp, sp = flow[key]
        st.write(f"**{tf_lbl}:** 🟢 Buy {bp}% vs 🔴 Sell {sp}%")
        st.progress(int(bp))

# --- MTF MACD & RSI TABLE ---
st.subheader("📊 Multi-Timeframe MACD & RSI (1m – 4h)")
st.dataframe(mtf_df, use_container_width=True, hide_index=True)

# --- TODAY'S USD ECONOMIC CALENDAR ---
st.subheader("📅 Today's High-Impact USD News (PKT)")
if usd_news:
    for item in usd_news:
        st.markdown(f"- {item}")
else:
    st.caption("✅ Aaj koi High-Impact USD news baqi nahi hai.")
