"""Paper Trade Google Sheet 檢查（只讀，唔會改任何記錄）。
用法：GitHub → Actions →「Sheet Check (read-only)」→ Run workflow，結果喺 log 度睇。
睇三樣嘢：
  1. 重複記錄（同一隻股、同一組、同一日、同一入場價出現多過一次）
  2. GRMN S1A0 嘅記錄（每晚「重新計」都改唔到嗰張）
  3. 各組戰績：強市入場 / 全部入場（唔計「唔計戰績」），有重複嘅組另外計埋去重後
"""
import json
from collections import defaultdict
import paper_trade as pt

VOID = "唔計戰績"
ORDER = ["S1A0", "S1A1", "S1V1A", "S3A", "S3B", "S3C", "S5R", "S5S", "S5S2", "S5C", "S5C2",
         "S6A", "S6C", "S7E20", "S7S10"]


def d10(s):
    nd = pt._norm_date(str(s or ""))
    return "%04d-%02d-%02d" % nd if nd else ""


def key(x):
    try:
        e = round(float(x.get("entry") or 0), 2)
    except (TypeError, ValueError):
        e = x.get("entry")
    return (x.get("ticker"), x.get("group"), d10(x.get("entryDate")), e)


def stat(L):
    n = len(L)
    if not n:
        return "0 張"
    w = sum(1 for x in L if float(x.get("r") or 0) > 0)
    R = sum(float(x.get("r") or 0) for x in L)
    return f"{n} 張 勝率 {w / n * 100:.0f}% 每單 {R / n:+.2f}R 累計 {R:+.1f}R"


def main():
    pf = pt.gv_get("paper_list")
    if not isinstance(pf, dict) or "open" not in pf or "closed" not in pf:
        print("❌ 讀唔到 Google Sheet（paper_list），冇嘢檢查")
        return
    op, cl = pf.get("open", []), pf.get("closed", [])
    mr = json.load(open("data.json", encoding="utf-8")).get("marketRegime", {})
    days = sorted(mr)

    def regime(x):
        d = d10(x.get("entryDate"))
        ks = [k for k in days if k <= d]
        return mr[ks[-1]]["regime"] if ks else "?"

    print(f"持倉 {len(op)} 張、已平倉 {len(cl)} 張（其中唔計戰績 {sum(1 for x in cl if VOID in str(x.get('reason') or ''))} 張）")

    # 1. 重複記錄
    dup_keys = set()
    for name, L in (("已平倉", cl), ("持倉", op)):
        g = defaultdict(list)
        for x in L:
            g[key(x)].append(x)
        dups = {k: v for k, v in g.items() if len(v) > 1}
        dup_keys |= set(dups)
        print(f"\n== {name}重複：{len(dups)} 組，多出 {sum(len(v) - 1 for v in dups.values())} 張")
        for k, v in sorted(dups.items(), key=lambda kv: (str(kv[0][1]), kv[0][2], str(kv[0][0]))):
            print(f"  [{k[1]}] {k[0]} 入場 {k[2]} @ {k[3]} × {len(v)}：" +
                  "；".join(f"平倉 {d10(x.get('exitDate')) or '—'} R={x.get('r')}" for x in v))
    # 同一張單喺持倉同已平倉都有
    both = {key(x) for x in op} & {key(x) for x in cl}
    print(f"\n== 同時喺持倉同已平倉：{len(both)} 張")
    for k in sorted(both, key=lambda k: (str(k[1]), k[2])):
        print(f"  [{k[1]}] {k[0]} 入場 {k[2]} @ {k[3]}")

    # 2. GRMN S1A0
    print("\n== GRMN S1A0 記錄：")
    for st, L in (("已平倉", cl), ("持倉", op)):
        for x in L:
            if x.get("ticker") == "GRMN" and x.get("group") == "S1A0":
                print(f"  {st}：入場 {d10(x.get('entryDate'))} @ {x.get('entry')} 平倉 {d10(x.get('exitDate')) or '—'} "
                      f"R={x.get('r')} 原因 {x.get('reason') or '—'}｜state {str(x.get('state') or '')[-40:]}")

    # 3. 各組戰績
    ok = [x for x in cl if VOID not in str(x.get("reason") or "")]
    print("\n== 各組戰績（已平倉，唔計「唔計戰績」）")
    for grp in ORDER:
        L = [x for x in ok if x.get("group") == grp]
        if not L and not any(x.get("group") == grp for x in op):
            continue
        S = [x for x in L if regime(x) == "強"]
        line = f"  {grp:6s} 強市入場：{stat(S)} ｜ 全部入場：{stat(L)} ｜ 持倉 {sum(1 for x in op if x.get('group') == grp)}"
        if any(key(x) in dup_keys for x in L):
            seen, U = set(), []
            for x in L:
                if key(x) not in seen:
                    seen.add(key(x)); U.append(x)
            line += f"\n         去重後 → 強市入場：{stat([x for x in U if regime(x) == '強'])} ｜ 全部入場：{stat(U)}"
        print(line)
    # 4. 按開單當日大市分（強 / 中 / 弱）；中市再分 SPY 喺 EMA50 上 / 下
    def spy_vs_e50(x):
        d = d10(x.get("entryDate"))
        ks = [k for k in days if k <= d]
        if not ks:
            return None
        v = mr[ks[-1]]
        return v.get("spy") is not None and v.get("e50") is not None and v["spy"] > v["e50"]

    print("\n== 按開單當日大市分（已平倉，唔計「唔計戰績」）")
    for grp in ORDER:
        L = [x for x in ok if x.get("group") == grp]
        if not L:
            continue
        print(f"  {grp:6s} 強：{stat([x for x in L if regime(x) == '強'])} ｜ 中：{stat([x for x in L if regime(x) == '中'])} ｜ 弱：{stat([x for x in L if regime(x) == '弱'])}")
        if grp in ("S1A0", "S1A1"):
            M = [x for x in L if regime(x) == "中"]
            ne = [x for x in M if "業績前" not in str(x.get("state") or "")]
            print(f"         中市 + 唔係業績前：{stat(ne)}")
            print(f"         中市、SPY 喺 EMA50 上：{stat([x for x in ne if spy_vs_e50(x)])} ｜ SPY 喺 EMA50 下：{stat([x for x in ne if spy_vs_e50(x) is False])}")
            S = [x for x in L if regime(x) == "強"]
            print(f"         強市 + 唔係業績前：{stat([x for x in S if '業績前' not in str(x.get('state') or '')])}")
    # 5. S1 排序研究：邊類 S1 單表現好啲（資金唔夠買晒時揀邊隻）
    import re

    def num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    def feats(x):
        st = str(x.get("state") or "")
        e, s, t1 = num(x.get("entry")), num(x.get("stop")), num(x.get("t1"))
        rr = (t1 - e) / (e - s) if None not in (e, s, t1) and e > s else None
        sd = (e - s) / e * 100 if None not in (e, s) and e > s else None
        m = re.search(r"跌穿([\d.]+)%", st)
        return {"顏色": "🟢" if "🟢" in st else "🔵",
                "計劃": "T1全平" if "T1全平" in st else "T1半+T2半",
                "R:R到T1": None if rr is None else ("<1" if rr < 1 else "1–2" if rr < 2 else "≥2"),
                "止蝕距離": None if sd is None else ("<2%" if sd < 2 else "2–4%" if sd < 4 else "≥4%"),
                "Bonus": None if num(x.get("bonus")) is None else ("0–2" if num(x.get("bonus")) <= 2 else "3" if num(x.get("bonus")) == 3 else "4–5"),
                "趨勢日數": None if num(x.get("trend")) is None else ("3–6" if num(x.get("trend")) < 7 else "7–14" if num(x.get("trend")) < 15 else "15+"),
                "跌穿深度": None if not m else ("<1%" if float(m.group(1)) < 1 else "1–3%" if float(m.group(1)) < 3 else "≥3%"),
                "RSI": None if num(x.get("rsi")) is None else ("<50" if num(x.get("rsi")) < 50 else "50–60" if num(x.get("rsi")) < 60 else "≥60")}

    S1 = [x for x in ok if x.get("group") == "S1A0"]
    sets = {"強市+唔係業績前": [x for x in S1 if regime(x) == "強" and "業績前" not in str(x.get("state") or "")],
            "全部": S1}
    print("\n== S1A0 排序研究（每格：張數 勝率 每單期望）")
    for name in ("顏色", "計劃", "R:R到T1", "止蝕距離", "Bonus", "趨勢日數", "跌穿深度", "RSI"):
        print(f"  [{name}]")
        for sname, L in sets.items():
            buckets = {}
            for x in L:
                b = feats(x)[name]
                if b is not None:
                    buckets.setdefault(b, []).append(x)
            print(f"    {sname}：" + " ｜ ".join(f"{b} {stat(v)}" for b, v in sorted(buckets.items())))
    others = sorted({x.get("group") for x in cl + op} - set(ORDER))
    if others:
        print("  其他組（人手 / 舊組）：" + "、".join(f"{g} {sum(1 for x in cl + op if x.get('group') == g)} 張" for g in others))


if __name__ == "__main__":
    main()
