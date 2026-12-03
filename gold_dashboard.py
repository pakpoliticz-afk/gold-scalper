import streamlit as st
import requests
import pandas as pd
import numpy as np
from datetime import datetime, timezone, timedelta

st.set_page_config(page_title="Gold Scalper Pro", page_icon="🏆", layout="centered")

# 15 second cache taake refresh dabane par bhi API block na ho
@st.cache_data(ttl=15)
def get_ohlcv_df(timeframe, limit=200):
    # 1. KuCoin Public Klines (PAXG-USDT) - Cloud servers par zero rate-limit
    kc_map = {'1m': '1min', '5m': '5min', '15m': '15min', '1h': '1hour', '4h': '4hour'}
    try:
        url = f"https://api.kucoin.com/api/v1/market/candles?type={kc_map[timeframe]}&symbol=PAXG-USDT"
        res = requests.get(url, timeout=8).json()
        if res.get("code") == "200000" and res.get("data"):
            # KuCoin format: [time, open, close, high, low, volume, turnover] (newest first)
            raw = res["data"][:limit][::-1]
            df = pd.DataFrame(raw, columns=['time', 'open', 'close', 'high', 'low', 'volume', 'turnover'])
            for col in ['open', 'high', 'low', 'close', 'volume']:
                df[col] = df[col].astype(float)
            return df[['time', 'open', 'high', 'low', 'close', 'volume']]
    except Exception:
        pass

    # 2. Backup: OKX Public Klines (PAXG-USDT)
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

def get_session_pkt():
    pkt = datetime.now(timezone.utc) + timedelta(hours=5)
    h = pkt.hour
    if 13 <= h < 17:
        return f"🔥 LONDON KILLZONE ({pkt.strftime('%I:%M %p')} PKT)"
    elif 18 <= h < 22:
        return f"🚀 NY / LONDON OVERLAP ({pkt.strftime('%I:%M %p')} PKT)"
    elif 22 <= h or h < 2:
        return f"🇺🇸 NEW YORK LATE ({pkt.strftime('%I:%M %p')} PKT)"
    return f"💤 ASIAN SESSION ({pkt.strftime('%I:%M %p')} PKT)"

def get_order_flow():
    df1 = get_ohlcv_df('1m', 60)
    if df1 is None:
        return None
    def calc(sub):
        rng = (sub['high'] - sub['low']).replace(0, 0.001)
        buy_ratio = (sub['close'] - sub['low']) / rng
        buy_vol = (sub['volume'] * buy_ratio).sum()
        sell_vol = sub['volume'].sum() - buy_vol
        tot = buy_vol + sell_vol
        if tot == 0:
            return 0.0, 0.0, 50.0, 50.0
        return round(buy_vol, 2), round(sell_vol, 2), round((buy_vol/tot)*100, 1), round((sell_vol/tot)*100, 1)
    return {
        '1m': calc(df1.tail(1)),
        '5m': calc(df1.tail(5)),
        '15m': calc(df1.tail(15)),
        '1h': calc(df1.tail(60))
    }

def analyze_mtf(timeframes=['1m', '5m', '15m', '1h', '4h']):
    rows = []
    for tf in timeframes:
        df = get_ohlcv_df(tf, 100)
        if df is None or len(df) < 35:
            continue
        ema12 = df['close'].ewm(span=12, adjust=False).mean()
        ema26 = df['close'].ewm(span=26, adjust=False).mean()
        macd = ema12 - ema26
        sig = macd.ewm(span=9, adjust=False).mean()

        if macd.iloc[-3] <= sig.iloc[-3] and macd.iloc[-2] > sig.iloc[-2]:
            m_stat = "🟢 CROSS UP CONFIRMED"
        elif macd.iloc[-3] >= sig.iloc[-3] and macd.iloc[-2] < sig.iloc[-2]:
            m_stat = "🔴 CROSS DOWN CONFIRMED"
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
        elif rsi.iloc[-3] <= rsi_ma.iloc[-3] and rsi.iloc[-2] > rsi_ma.iloc[-2]:
            r_alert = "🟢 RSI MA Cross UP"
        elif rsi.iloc[-3] >= rsi_ma.iloc[-3] and rsi.iloc[-2] < rsi_ma.iloc[-2]:
            r_alert = "🔴 RSI MA Cross DOWN"
        else:
            r_alert = f"Sup {rsi_sup} | Res {rsi_res}"

        rows.append({"TF": tf.upper(), "MACD": m_stat, "RSI": curr_rsi, "RSI Status": r_alert})
    return pd.DataFrame(rows)

# --- UI ---
st.title("🏆 Gold Scalper Pro")
st.caption(f"Live Institutional Overview • {get_session_pkt()}")

if st.button("🔄 Refresh Live Data", use_container_width=True):
    st.cache_data.clear()
    st.rerun()

col_s1, col_s2 = st.columns(2)
main_tf = col_s1.selectbox("Main Timeframe", ["15m", "5m", "1m"], index=0)
balance = col_s2.number_input("Account ($)", min_value=10, value=200, step=10)

df = get_ohlcv_df(main_tf, 200)
if df is None:
    st.error("⚠️ Data server busy hai, 5 second baad Refresh button dabayein.")
    st.stop()

price = round(float(df['close'].iloc[-1]), 2)

# POC
bins = np.linspace(df['low'].min(), df['high'].max(), 51)
typ = (df['high'] + df['low'] + df['close']) / 3
vp, edges = np.histogram(typ, bins=bins, weights=df['volume'])
idx = np.argmax(vp)
poc = round(float((edges[idx] + edges[idx + 1]) / 2), 2)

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

# ATR & Lot Size
tr = pd.concat([df['high'] - df['low'], np.abs(df['high'] - df['close'].shift()), np.abs(df['low'] - df['close'].shift())], axis=1).max(axis=1)
atr = round(float(tr.rolling(14).mean().iloc[-1]), 2)
sl_usd = round(atr * 1.2, 2)
tp_usd = round(atr * 2.0, 2)
lot_size = max(0.01, round((balance * 0.01) / max(sl_usd, 0.5), 2))

# Support / Resistance & Liquidity Sweep
sup = round(float(df['low'].iloc[-30:-2].min()), 2)
res = round(float(df['high'].iloc[-30:-2].max()), 2)
c_sweep, c_curr = df.iloc[-2], df.iloc[-1]
liq_status = "⏳ No Liquidity Sweep Yet"
liq_dir = "NONE"
if c_sweep['high'] > res and c_sweep['close'] < res:
    if c_curr['close'] < c_sweep['low']:
        liq_status, liq_dir = f"🔴 SELL CONFIRMED! High (${res}) Swept + MSS", "SELL"
    else:
        liq_status = f"⚠️ High (${res}) Swept — Wait for ${round(c_sweep['low'], 2)} break"
elif c_sweep['low'] < sup and c_sweep['close'] > sup:
    if c_curr['close'] > c_sweep['high']:
        liq_status, liq_dir = f"🟢 BUY CONFIRMED! Low (${sup}) Swept + MSS", "BUY"
    else:
        liq_status = f"⚠️ Low (${sup}) Swept — Wait for ${round(c_sweep['high'], 2)} break"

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
mtf_df = analyze_mtf()

# Confluence Score
buy_s, sell_s = 0, 0
if price > poc: buy_s += 20
else: sell_s += 20
if price > ema200: buy_s += 15
else: sell_s += 15
if "ACCUMULATION" in smart_money or "MARKUP" in smart_money: buy_s += 20
else: sell_s += 20
if flow and flow['5m'][2] > 55: buy_s += 25
elif flow and flow['5m'][3] > 55: sell_s += 25
if liq_dir == "BUY": buy_s += 20
elif liq_dir == "SELL": sell_s += 20

st.divider()
if buy_s >= 70:
    st.success(f"### 🔥 STRONG BUY ({buy_s}%)\n**Lot:** {lot_size} | **SL:** -${sl_usd} | **TP:** +${tp_usd}")
elif sell_s >= 70:
    st.error(f"### 🔥 STRONG SELL ({sell_s}%)\n**Lot:** {lot_size} | **SL:** +${sl_usd} | **TP:** -${tp_usd}")
else:
    st.warning(f"### ⏳ WAIT / NO CLEAR EDGE\n**Buy Strength:** {buy_s}% | **Sell Strength:** {sell_s}% (Recommended Lot: {lot_size})")

m1, m2, m3 = st.columns(3)
m1.metric("Gold Price", f"${price}")
m2.metric("POC (Magnet)", f"${poc}", "Bullish" if price > poc else "Bearish")
m3.metric("200 EMA", f"${ema200}")

st.info(f"**💧 Liquidity:** {liq_status}\n\n**🏦 Smart Money:** {smart_money}  |  **🧲 FVG:** {fvg_txt}\n\n**🛡️ Support:** ${sup}  |  **🚧 Resistance:** ${res}")

if flow:
    st.subheader("⚖️ Buyers vs Sellers Pressure")
    for tf_lbl, key in [("Last 1 Min", "1m"), ("Last 5 Min", "5m"), ("Last 15 Min", "15m"), ("Last 1 Hour", "1h")]:
        bv, sv, bp, sp = flow[key]
        st.write(f"**{tf_lbl}:** 🟢 Buy {bp}% vs 🔴 Sell {sp}%")
        st.progress(int(bp))

st.subheader("📊 Multi-Timeframe MACD & RSI")
st.dataframe(mtf_df, use_container_width=True, hide_index=True)
