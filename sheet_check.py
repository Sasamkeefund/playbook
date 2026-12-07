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
    others = sorted({x.get("group") for x in cl + op} - set(ORDER))
    if others:
        print("  其他組（人手 / 舊組）：" + "、".join(f"{g} {sum(1 for x in cl + op if x.get('group') == g)} 張" for g in others))


if __name__ == "__main__":
    main()
