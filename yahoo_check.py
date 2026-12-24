"""只讀檢查 Yahoo 日線數據（2026-12-24）。

用途：睇最新幾條日 K 線嘅時間戳、成交量，同 scan.py 嘅「剪走未收市 bar」（_trim_after）會唔會錯剪。
唔會改任何嘢，只係 print。GitHub Actions →「Yahoo Check (read-only)」→ Run workflow。
"""
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import requests

import scan

NY = ZoneInfo("America/New_York")
TICKERS = ["SPY", "AAPL", "MSFT", "ETR", "CVX", "EURUSD=X"]


def fmt(ts):
    if not ts:
        return "—"
    u = datetime.fromtimestamp(ts, timezone.utc)
    return f"{u:%m-%d %H:%M}Z / {u.astimezone(NY):%m-%d %H:%M} 紐約"


def raw_chart(tk):
    p2 = int(time.time()) + 86400
    p1 = p2 - 5 * 366 * 86400
    for host in ("query1", "query2"):
        url = (f"https://{host}.finance.yahoo.com/v8/finance/chart/{tk}"
               f"?interval=1d&period1={p1}&period2={p2}")
        try:
            r = requests.get(url, headers=scan.YF_HEADERS, timeout=15)
            if r.status_code == 200:
                res = (r.json().get("chart") or {}).get("result")
                if res:
                    return res[0], host
        except Exception as e:
            print(f"  {host} 出錯：{e}")
    return None, None


def main():
    now = datetime.now(timezone.utc)
    want = scan.expected_session()
    print(f"而家：{now:%Y-%m-%d %H:%M}Z / {now.astimezone(NY):%Y-%m-%d %H:%M} 紐約｜expected_session = {want}")
    for tk in TICKERS:
        r0, host = raw_chart(tk)
        print(f"\n=== {tk}（{host}）")
        if not r0:
            print("  攞唔到數據")
            continue
        m = r0.get("meta", {})
        print(f"  exchangeTimezoneName={m.get('exchangeTimezoneName')}  regularMarketTime={fmt(m.get('regularMarketTime'))}")
        print("  meta：" + "，".join(f"{k}={v}" for k, v in m.items() if not isinstance(v, (dict, list))))
        reg = ((m.get("currentTradingPeriod") or {}).get("regular") or {})
        print(f"  今日交易時段：{fmt(reg.get('start'))} → {fmt(reg.get('end'))}")
        ts = r0.get("timestamp", [])
        q = r0["indicators"]["quote"][0]
        print("  最後 5 條（原始）：")
        for i in range(max(0, len(ts) - 5), len(ts)):
            vals = {k: (q.get(k) or [None] * len(ts))[i] for k in ("open", "high", "low", "close", "volume")}
            cl = vals["close"]
            print(f"    {fmt(ts[i])}  open={vals['open']}  high={vals['high']}  low={vals['low']}  close={cl}  volume={vals['volume']}"
                  f"  UTC日={datetime.fromtimestamp(ts[i], timezone.utc):%m-%d}  紐約日={datetime.fromtimestamp(ts[i], NY):%m-%d}")
        h = scan.fetch_history(tk)
        if h:
            last = scan._last_bar_date(h)
            trimmed = scan._trim_after(h, want)
            print(f"  fetch_history 最後一條：{last}｜_trim_after({want}) 之後最後一條：{scan._last_bar_date(trimmed)}")


def nasdaq_check():
    """2026-12-24：業績日曆（NASDAQ API）由 12/17 起次次攞到 0 隻 → 睇吓係咩原因。"""
    from datetime import timedelta
    print("\n=== NASDAQ 業績日曆 API")
    base = {"User-Agent": scan.YF_HEADERS["User-Agent"], "Accept": "application/json"}
    browser = dict(base, **{"Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9",
                            "Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"})
    today = datetime.now(timezone.utc).date()
    for d in (today - timedelta(days=7), today - timedelta(days=6), today + timedelta(days=13)):
        url = f"https://api.nasdaq.com/api/calendar/earnings?date={d:%Y-%m-%d}"
        for name, h in (("scan 而家嘅 header", base), ("似瀏覽器嘅 header", browser)):
            try:
                r = requests.get(url, headers=h, timeout=12)
                txt = r.text[:160].replace("\n", " ")
                rows = None
                try:
                    rows = len(((r.json().get("data") or {}).get("rows")) or [])
                except Exception:
                    pass
                print(f"  {d} {name}: HTTP {r.status_code}，rows={rows}｜{txt}")
            except Exception as e:
                print(f"  {d} {name}: 出錯 {type(e).__name__}: {e}")
    n = len(scan.get_earnings_calendar())
    print(f"  scan.get_earnings_calendar() 而家攞到：{n} 隻")


if __name__ == "__main__":
    main()
    nasdaq_check()
