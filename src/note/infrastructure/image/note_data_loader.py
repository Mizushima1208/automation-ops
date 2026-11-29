"""
note記事のセクション画像生成用データローダー。
trade-history.json / strategy-performance.json から集計を返す。
"""
import json
import os

REPORTS_DIR = os.environ.get("NOTE_FX_REPORTS_DIR") or os.path.join(os.environ.get("NOTE_TRADE_ROOT", os.path.expanduser("~/src/trade-automate-gmo")), "reports")
TRADE_HISTORY_PATH = os.path.join(REPORTS_DIR, "trade-history.json")
STRATEGY_PERF_PATH = os.path.join(REPORTS_DIR, "strategy-performance.json")
ACTIVE_STRATEGIES_PATH = os.path.join(REPORTS_DIR, "active-strategies.json")

DOW_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DOW_JP = {
    "Monday": "月", "Tuesday": "火", "Wednesday": "水",
    "Thursday": "木", "Friday": "金", "Saturday": "土", "Sunday": "日",
}
SESSION_JP = {
    "tokyo": "東京",
    "london": "ロンドン",
    "ny": "NY",
    "tokyo_london_overlap": "東京×LDN",
    "london_ny_overlap": "LDN×NY",
}


def _load_json(path):
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def _strategy_display_names():
    """strategy_id -> 表示名 マップ。
    primary: strategy-performance.json
    fallback: trade-history.json の trades[].strategy_name (各 strategy_id の最新値)
    """
    names = {}
    sp = _load_json(STRATEGY_PERF_PATH)
    if sp and "strategies" in sp:
        for sid, meta in sp["strategies"].items():
            if isinstance(meta, dict) and meta.get("display_name"):
                names[sid] = meta["display_name"]
    th = _load_json(TRADE_HISTORY_PATH)
    if th and "trades" in th:
        for t in th["trades"]:
            sid = t.get("strategy_id")
            if sid and sid not in names and t.get("strategy_name"):
                names[sid] = t["strategy_name"]
    return names


def load_overall():
    """全体サマリ。なければ None。
    返り値: {total_trades, wins, losses, win_rate, total_pnl, from_date, generated_at}
    """
    th = _load_json(TRADE_HISTORY_PATH)
    if not th or "summary" not in th:
        return None
    s = th["summary"]
    return {
        "total_trades": s.get("total_trades", 0),
        "wins": s.get("wins", 0),
        "losses": s.get("losses", 0),
        "win_rate": s.get("win_rate", 0.0),
        "total_pnl": s.get("total_pnl", 0),
        "from_date": s.get("from_date"),
        "generated_at": s.get("generated_at"),
    }


def load_strategy_summary():
    """戦略別集計。pnl 降順でソート済み。
    返り値: [{key, display_name, trades, wins, pnl, win_rate}, ...]
    """
    th = _load_json(TRADE_HISTORY_PATH)
    if not th or "summary" not in th:
        return []
    by_strategy = th["summary"].get("by_strategy", {})
    names = _strategy_display_names()
    items = []
    for key, v in by_strategy.items():
        items.append({
            "key": key,
            "display_name": names.get(key, key),
            "trades": v.get("trades", 0),
            "wins": v.get("wins", 0),
            "pnl": v.get("pnl", 0),
            "win_rate": v.get("win_rate", 0.0),
        })
    items.sort(key=lambda x: x["pnl"], reverse=True)
    return items


def load_session_summary():
    """セッション別集計。pnl 降順。
    返り値: [{session, label, trades, pnl, win_rate}, ...]
    """
    th = _load_json(TRADE_HISTORY_PATH)
    if not th or "summary" not in th:
        return []
    by_session = th["summary"].get("by_session", {})
    items = []
    for key, v in by_session.items():
        items.append({
            "session": key,
            "label": SESSION_JP.get(key, key),
            "trades": v.get("trades", 0),
            "pnl": v.get("pnl", 0),
            "win_rate": v.get("win_rate", 0.0),
        })
    items.sort(key=lambda x: x["pnl"], reverse=True)
    return items


def load_dow_summary():
    """曜日別集計。Mon→Sun の順で返す(Saturday/Sunday は trades=0 なら省略)。
    返り値: [{day, label, trades, pnl, win_rate}, ...]
    """
    th = _load_json(TRADE_HISTORY_PATH)
    if not th or "summary" not in th:
        return []
    by_dow = th["summary"].get("by_day_of_week", {})
    items = []
    for day in DOW_ORDER:
        v = by_dow.get(day)
        if not v or v.get("trades", 0) == 0:
            continue
        items.append({
            "day": day,
            "label": DOW_JP.get(day, day),
            "trades": v.get("trades", 0),
            "pnl": v.get("pnl", 0),
            "win_rate": v.get("win_rate", 0.0),
        })
    return items


def load_best_worst_trades(n=3):
    """損益のベスト/ワースト各 n 件。
    返り値: {"best": [...], "worst": [...]}
    各要素: {strategy_name, instrument, pnl, date, side}
    """
    th = _load_json(TRADE_HISTORY_PATH)
    if not th or "trades" not in th:
        return {"best": [], "worst": []}
    closed = [
        t for t in th["trades"]
        if t.get("result") in ("win", "loss") and isinstance(t.get("pnl"), (int, float))
    ]
    closed.sort(key=lambda t: t["pnl"], reverse=True)

    def to_view(t):
        ts = t.get("exit_time_jst") or t.get("entry_time_jst") or ""
        return {
            "strategy_name": t.get("strategy_name") or t.get("strategy_id", ""),
            "instrument": t.get("instrument", ""),
            "pnl": t.get("pnl", 0),
            "date": ts[:10] if ts else "",
            "side": t.get("side", ""),
        }

    return {
        "best": [to_view(t) for t in closed[:n]],
        "worst": [to_view(t) for t in closed[-n:][::-1]],
    }


def load_exit_reason_summary():
    """決済理由別集計(tp/sl/maxhold等)。
    返り値: [{reason, label, trades, pnl}, ...]
    """
    th = _load_json(TRADE_HISTORY_PATH)
    if not th or "summary" not in th:
        return []
    labels = {"tp": "TP決済", "sl": "SL決済", "maxhold_or_manual": "時間切れ"}
    by_reason = th["summary"].get("by_exit_reason", {})
    items = []
    for key, v in by_reason.items():
        items.append({
            "reason": key,
            "label": labels.get(key, key),
            "trades": v.get("trades", 0),
            "pnl": v.get("pnl", 0),
        })
    items.sort(key=lambda x: x["pnl"], reverse=True)
    return items


def load_active_strategies():
    """active-strategies.json の active 戦略一覧。
    返り値: [{key, display_name, lot, instrument}, ...]
    """
    a = _load_json(ACTIVE_STRATEGIES_PATH)
    if not a:
        return []
    items = []
    actives = a.get("active_strategies") or a.get("strategies") or []
    if isinstance(actives, dict):
        actives = list(actives.values())
    for v in actives:
        if not isinstance(v, dict):
            continue
        items.append({
            "key": v.get("strategy_id") or v.get("key", ""),
            "display_name": v.get("display_name") or v.get("name", ""),
            "lot": v.get("lot", 0),
            "instrument": v.get("instrument", ""),
        })
    return items


if __name__ == "__main__":
    # 動作確認用
    print("overall:", load_overall())
    print()
    print("strategies:")
    for s in load_strategy_summary():
        print(f"  {s['display_name']}: {s['trades']}件 pnl={s['pnl']:+,}円 win={s['win_rate']:.1f}%")
    print()
    print("sessions:")
    for s in load_session_summary():
        print(f"  {s['label']}: {s['trades']}件 pnl={s['pnl']:+,}円 win={s['win_rate']:.1f}%")
    print()
    print("dow:")
    for s in load_dow_summary():
        print(f"  {s['label']}: {s['trades']}件 pnl={s['pnl']:+,}円")
    print()
    print("best/worst:")
    bw = load_best_worst_trades(3)
    for t in bw["best"]:
        print(f"  best: {t['strategy_name']} {t['instrument']} {t['pnl']:+,}円 {t['date']}")
    for t in bw["worst"]:
        print(f"  worst: {t['strategy_name']} {t['instrument']} {t['pnl']:+,}円 {t['date']}")
