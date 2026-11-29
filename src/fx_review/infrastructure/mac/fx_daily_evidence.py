#!/usr/bin/env python3
"""Collect a sanitized FX development/operations evidence journal, stdout only."""
from __future__ import annotations

import argparse
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

JST = timezone(timedelta(hours=9))
SCHEMA = "fx-daily-evidence-v1"
AWS_SCHEMA = "fx-aws-evidence-v1"
MAX_INPUT = 4 * 1024 * 1024
PREFLIGHT_PARENT = (Path.home() / "Documents/Codex/2026-11-28/new-chat"
                    / "outputs/fx-dots-migration")
TICKERS = {"USD_JPY", "GBP_JPY"}
STRATEGIES = {
    "fib_golden_pocket_m5_usdjpy", "fib_golden_pocket_usdjpy",
    "donchian_h1_usdjpy", "m5_ema_pullback_usdjpy",
    "donchian_h1_gbpjpy", "fib_pullback_h1_gbpjpy",
}


def timestamp(value):
    if not isinstance(value, str) or len(value) > 45:
        return None
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return t.astimezone(JST) if t.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None


def iso(t):
    return t.isoformat(timespec="seconds") if t else None


def small_text(path, max_bytes=MAX_INPUT):
    if path.is_symlink() or not path.is_file():
        return None
    try:
        with path.open("rb") as r:
            data = r.read(max_bytes+1)
        return data.decode("utf-8") if len(data) <= max_bytes else None
    except (OSError, UnicodeError):
        return None


def small_json(path):
    s = small_text(path)
    if s is None:
        return None
    def reject_nonfinite(_):
        raise ValueError("nonfinite")
    def distinct_keys(pairs):
        d={}
        for k,v in pairs:
            if k in d:
                raise ValueError("duplicate JSON object key")
            d[k]=v
        return d
    try:
        data = json.loads(s, parse_constant=reject_nonfinite, object_pairs_hook=distinct_keys)
        return data if isinstance(data, dict) else None
    except (ValueError, RecursionError):
        return None


def period(start, end):
    return {"start_jst": iso(start), "end_jst": iso(end)}


def source_status(status, at=None, **extra):
    return {"status": status, "source_time_jst": iso(at), **extra}


def evidence(topic, status, source, observed, interval, hypothesis, test,
             outcome, production_applied, unresolved, gaps, publication_safe=True):
    # Stable across collector reruns; do not hash credentials, local paths or input log content.
    ident = {"topic": topic, "source": source, "status": status,
             "source_time": iso(observed), "period": interval, "outcome": outcome}
    key = hashlib.sha256(json.dumps(ident, ensure_ascii=False, sort_keys=True,
                                   separators=(",", ":")).encode()).hexdigest()[:20]
    return {"id": "fxe-" + key, "status": status, "topic": topic,
            "date_jst": observed.date().isoformat() if observed else None,
            "acquired_at_jst": iso(observed), "period": interval, "source": source,
            "hypothesis": hypothesis, "test": test, "outcome": outcome,
            "production_applied": production_applied, "unresolved": unresolved,
            "data_gaps": gaps, "publication_safe": publication_safe}


def in_window(t, start, end):
    return t is not None and start <= t < end


def state_for(t, start, end):
    return "available" if in_window(t, start, end) else "stale" if t and t < start else "missing"


def summarize_local(reports, start, end, sources, findings):
    active = small_json(reports/"active-strategies.json") or {}
    at = timestamp(active.get("as_of"))
    rows = active.get("strategies")
    if not isinstance(rows, list) or len(rows) > 1000:
        rows = None
    source = "Macの戦略スナップショット"
    status = state_for(at, start, end)
    sources["strategy_export"] = source_status(status if rows else "missing", at,
        source=source, not_runtime_trace=True)
    if status == "available" and rows and active.get("runtime_source") == "production_api":
        supported = []
        for row in rows:
            if not isinstance(row, dict) or row.get("instrument") not in TICKERS:
                continue
            enabled = row.get("enabled")
            if isinstance(enabled, dict) and type(enabled.get("effective")) is bool:
                supported.append(enabled["effective"])
        if supported:
            findings.append(evidence("strategy_snapshot", "observation", source, at,
                period(at, at), None, "取得時刻と、対象2通貨ペアの有効フラグを照合。",
                {"tracked_two_pair_count": len(supported), "enabled_count": sum(supported)},
                None, ["スナップショットは常時の稼働・発注・変更理由を保証しない。"], []))

    ledger = small_json(reports/"trade-history.json") or {}
    meta = ledger.get("summary")
    meta = meta if isinstance(meta, dict) else {}
    at = timestamp(meta.get("generated_at"))
    rows = ledger.get("trades")
    source = "Macの実取引台帳スナップショット"
    status = state_for(at, start, end)
    if not isinstance(rows, list) or len(rows) > 25000:
        rows = None
    latest = None
    if rows is not None:
        exits = [timestamp(x.get("exit_time_jst")) for x in rows if isinstance(x, dict)]
        latest = max((x for x in exits if x and (not at or x <= at)), default=None)
    sources["trade_ledger_copy"] = source_status(status if rows is not None else "missing", at,
        source=source, latest_recorded_close_jst=iso(latest), coverage_complete=False)
    if status == "available" and rows is not None:
        # A copy observed today does not prove the date's broker coverage.
        unique=set()
        unidentifiable=False
        for row in rows:
            if not isinstance(row,dict):
                continue
            t=timestamp(row.get("exit_time_jst"))
            if not in_window(t,start,end) or at<t:
                continue
            key=row.get("id")
            if type(key) is int or isinstance(key,str) and 0<len(key)<=256:
                unique.add((type(key).__name__,key))
            else:
                unidentifiable=True
        seen=len(unique)
        if unidentifiable:
            sources["trade_ledger_copy"]["some_rows_without_stable_id"] = True
        if seen:
            findings.append(evidence("ledger_records_observed", "observation", source, at,
                period(start, end), None, "指定日の決済時刻を持つ台帳行のみを抽出。",
                {"recorded_close_rows": seen, "coverage_complete": False}, None,
                ["期間全体のAWS・業者データの完全性は未確認。"], ["一部の運用証跡未取得。"]))
        else:
            sources["trade_ledger_copy"]["observed_on_report_date"] = "no_matching_rows_in_copy_not_zero_trades"

    pro = small_json(reports/"pro-market-snapshot.json") or {}
    at = timestamp(pro.get("snapshot_at"))
    sources["market_snapshot"] = source_status(state_for(at, start, end), at,
        source="Macの相場参考スナップショット", not_engine_evaluation=True,
        not_live_market_confirmation=True)
    t = small_json(reports/"regime-triggers.json") or {}
    at = timestamp(t.get("generated_at"))
    sources["mac_regime_reference"] = source_status(state_for(at, start, end), at,
        source="Macの相場トリガー参考出力", not_dots_apply_evidence=True)


def summarize_preflight(folder, start, end, sources, findings):
    d = small_json(folder/"aws-state-readonly.json") or {}
    at = timestamp(d.get("checkedAt"))
    s = state_for(at, start, end)
    if d.get("readOnly") is not True:
        s = "missing"
    source = "AWS本番の読み取り専用切替前点検"
    sources["aws_preflight_single_point"] = source_status(s, at, source=source, proves_timeseries=False)
    if s != "available":
        return
    engine = d.get("engine")
    delivery = d.get("delivery")
    check = d.get("checkpoint")
    rows = d.get("strategies")
    if not all(isinstance(x, dict) for x in (engine, delivery, check)) or not isinstance(rows,list) or len(rows) != 6:
        sources["aws_preflight_single_point"]["status"] = "invalid"
        return
    if (any(not isinstance(x, dict) for x in rows) or
        {x.get("id") for x in rows} != STRATEGIES):
        sources["aws_preflight_single_point"]["status"] = "invalid"
        return
    expiries = [timestamp(x.get("expiresAt")) for x in rows]
    if not all(expiries):
        sources["aws_preflight_single_point"]["status"] = "invalid"
        return
    issued = timestamp(delivery.get("issuedAt"))
    received = timestamp(delivery.get("inboxFileModifiedAt"))
    accepted = timestamp(check.get("fileModifiedAt"))
    if not issued or not received or not accepted or not issued <= received <= accepted <= at:
        sources["aws_preflight_single_point"]["status"] = "invalid"
        return
    seq = delivery.get("sequence")
    mode = engine.get("gateModeInConfiguration")
    if (type(seq) is not int or not 0 <= seq < (1 << 53)
        or mode not in ("signed-file","legacy") or type(delivery.get("usableNow")) is not bool
        or any(type(x.get("runtimeVersionMatches")) is not bool for x in rows)):
        sources["aws_preflight_single_point"]["status"] = "invalid"
        return
    all_match = all(x["runtimeVersionMatches"] for x in rows)
    markers = engine.get("sourceContainsKnownUsageAuditMarker")
    coherent_checkpoint = check.get("matchesCurrentPayload") is True and check.get("sequence") == seq
    if issued >= min(expiries):
        sources["aws_preflight_single_point"]["status"] = "invalid"
        return
    findings.append(evidence("aws_signed_delivery_preflight", "observation", source, at,
        period(issued, at), None,
        "署名・戦略版・配信箱・チェックポイントを読み取り、時刻と期限を分離して照合。",
        {"signed_mode": mode == "signed-file", "signed_envelope_verified": delivery.get("signatureValid") is True,
         "all_six_runtime_versions_match": all_match, "inbox_sequence": seq,
         "inbox_received_jst": iso(received), "shortest_expiry_jst": iso(min(expiries)),
         "checkpoint_jst": iso(accepted), "checkpoint_matches_inbox": coherent_checkpoint,
         "checkpoint_after_every_row_expiry": coherent_checkpoint and accepted >= max(expiries),
         "decision_usable_at_preflight": delivery.get("usableNow"), "production_migration_complete": d.get("migrationComplete") is True,
         "engine_usage_confirmed_by_checkpoint": False},
        None, ["単発点検であり、期限内の戦略別利用や継続稼働を証明しない。"],
        ["AWS実エンジンの戦略別評価時系列は別の証拠が必要。"]))

    summarize_isolated_tests(folder,start,end,sources,findings,markers)


def summarize_isolated_tests(folder,start,end,sources,findings,markers=None):
    base = small_text(folder/"official-base-node20-tests.txt", 512 * 1024)
    cand = small_text(folder/"official-candidate-node20-tests.txt", 512 * 1024)
    extra = small_text(folder/"observation-invariance-node20-result.txt", 4096)
    counts = [re.search(r"(?m)^# pass (\d+)\s*$", x or "") for x in (base, cand)]
    failed = [re.search(r"(?m)^# fail (\d+)\s*$", x or "") for x in (base, cand)]
    if (all(counts) and all(m and m.group(1) == "0" for m in failed)
        and all(0 < int(m.group(1)) <= 5000 for m in counts)
        and extra and extra.startswith("PASS: archive-built candidate")):
        files = [folder/x for x in ("official-base-node20-tests.txt","official-candidate-node20-tests.txt",
                                   "observation-invariance-node20-result.txt")]
        # Packaging time is a bound on when copied test evidence was available, not test wall-clock.
        packed = datetime.fromtimestamp(max(x.stat().st_mtime for x in files), JST)
        if in_window(packed, start, end):
            src = "切替前のNode 20隔離テスト記録"
            sources["isolated_regression"] = source_status("available",packed,source=src,
                evidence_time_basis="local_evidence_packaging_mtime", test_exact_time_known=False)
            findings.append(evidence("audit_patch_isolated_regression","isolated_test",src,packed,
                period(None, None), "評価ログを追加しても売買条件・既存の安全ゲート・決済順序は変えない。",
                "本番と同じソース版から作った隔離コピーで、適用前後のNode 20回帰と署名・期限・版・例外時の不変性を比較。",
                {"base_passed": int(counts[0].group(1)), "candidate_passed": int(counts[1].group(1)),
                 "failures": 0, "invariance_fixture_passed": True,
                 "real_broker_orders_tested": False, "exact_test_time_known": False},
                False if markers is False else None,
                ["本番の期限内評価と連続配信は未検証。"],
                ["正確なテスト実行時刻は記録から未取得。取得時刻欄はエビデンス保存時刻。"]))


def parse_aws_export(d, now):
    if d is None or d.get("schema") != AWS_SCHEMA or set(d) != {"schema","retrieved_at_jst","coverage","observations"}:
        raise ValueError("schema")
    requested = timestamp(d.get("retrieved_at_jst"))
    c = d.get("coverage")
    if not isinstance(c, dict) or set(c) != {"start_jst","end_jst","complete","kind"}:
        raise ValueError("coverage")
    a, b = timestamp(c.get("start_jst")), timestamp(c.get("end_jst"))
    if (c.get("kind") != "engine_evaluation_log" or type(c.get("complete")) is not bool
        or not a or not b or not requested or not a < b <= requested <= now
        or b-a > timedelta(days=7)):
        raise ValueError("time")
    records = d.get("observations")
    if not isinstance(records, list) or len(records)>20000:
        raise ValueError("rows")
    keys = {"evaluated_at_jst","strategy_id","version","sequence","intent","expires_at_jst","allowed_by_dots"}
    unique=set()
    parsed=[]
    for x in records:
        if not isinstance(x, dict) or set(x)!=keys:
            raise ValueError("row")
        event, expiry = timestamp(x["evaluated_at_jst"]), timestamp(x["expires_at_jst"])
        st, v, seq, it, allowed = x["strategy_id"], x["version"],x["sequence"],x["intent"],x["allowed_by_dots"]
        if (not event or not expiry or not a <= event < b or expiry-event > timedelta(hours=6)
            or not isinstance(st, str) or st not in STRATEGIES
            or not isinstance(v, str) or not re.fullmatch("[a-f0-9]{8}",v)
            or type(seq) is not int or not 0 < seq < (1 << 53)
            or it not in ("BUY","SELL","BOTH","WAIT") or type(allowed) is not bool
            or (allowed and (it == "WAIT" or expiry <= event))):
            raise ValueError("row value")
        identity=(event,st,seq)
        if identity in unique:
            raise ValueError("duplicate")
        unique.add(identity)
        parsed.append((event, expiry, st, seq, it, allowed))
    return requested, a, b, c["complete"], parsed


def summarize_aws(file, start, end, now, sources, findings):
    label="AWS本番エンジンの評価ログ（検証済み形式の読取入力）"
    if file is None:
        sources["aws_engine_evaluation_series"] = source_status("missing",source=label,
            reason="sanitized_readonly_engine_series_unavailable")
        return
    try:
        acquired, a, b, complete, records = parse_aws_export(small_json(file), now)
    except (ValueError, TypeError, KeyError, OverflowError):
        sources["aws_engine_evaluation_series"] = source_status("invalid",source=label,
            reason="schema_or_evidence_window_invalid")
        return
    coverage=period(a,b)
    if not a < end or not b > start or now-acquired > timedelta(hours=24):
        sources["aws_engine_evaluation_series"] = source_status("stale",acquired,
            source=label, coverage=coverage, reason="outside_report_window_or_older_than_24h")
        return
    full=bool(complete and a <= start and end <= b)
    scoped=[r for r in records if in_window(r[0],start,end)]
    sources["aws_engine_evaluation_series"] = source_status("available" if full else "partial",acquired,
        source=label, coverage=coverage, completeness="full_window" if full else "partial_or_unknown",
        observed_records=len(scoped), empty_is_zero=full)
    if scoped or full:
        findings.append(evidence("aws_engine_gate_evaluations","observation",label,acquired,
            period(max(a,start),min(b,end)),None,"観測範囲・戦略・期限・ゲート可否を集計。",
            {"observed_evaluations":len(scoped),"allows_observed":sum(x[5] for x in scoped),
             "signed_wait_observations":sum(x[4]=="WAIT" for x in scoped),
             "expired_at_evaluation_observations":sum(x[1]<=x[0] for x in scoped),
             "coverage_complete":full, "not_order_or_fill_count":True},None,
            ["評価ログは発注や約定の証明ではない。"],[] if full else ["指定期間の評価ログを完全に覆っていない。"]))


def collect(day, now, reports, preflight, aws):
    start=datetime.combine(day,time.min,JST)
    end=min(start+timedelta(days=1),now)
    if start>=end:
        raise ValueError("report date cannot be in the future")
    findings=[]
    sources={}
    summarize_local(reports,start,end,sources,findings)
    summarize_preflight(preflight,start,end,sources,findings)
    if "isolated_regression" not in sources:
        summarize_isolated_tests(preflight,start,end,sources,findings)
    if "isolated_regression" not in sources:
        sources["isolated_regression"]=source_status("missing",source="切替前の隔離テスト記録")
    summarize_aws(aws,start,end,now,sources,findings)
    findings.sort(key=lambda x:(x["acquired_at_jst"] or "",x["id"]))
    sources_by_status={word:sorted(k for k,v in sources.items() if v["status"]==word)
                       for word in ("missing","stale","partial","invalid")}
    limits=["台帳・参考情報・署名受信・チェックポイント・戦略評価・注文は別の証拠。欠損をゼロにしない。",
            "仮説・隔離検証・本番反映・効果を区別し、Git履歴から動機や効果を補完しない。"]
    if sources["aws_engine_evaluation_series"]["status"]!="available":
        limits.append("AWSの実エンジン評価の完全な時系列は未取得。運用成功や評価ゼロとは扱わない。")
    return {"schema":SCHEMA,"report_date_jst":day.isoformat(),"window":period(start,end),
            "checked_at_jst":iso(now),"sources":sources,"findings":findings,
            "data_gaps":sources_by_status,"limitations":limits,
            "gate":{"publishable_facts":len([f for f in findings if f["publication_safe"]]),
                    "fresh_aws_timeseries_complete":sources["aws_engine_evaluation_series"]["status"]=="available",
                    "missing_aws_must_not_imply_zero":True}}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--date", type=date.fromisoformat, help="JST publication target; default today")
    p.add_argument("--as-of", help="timezone-aware replay/check time; default now JST")
    p.add_argument("--reports-root",type=Path,default=Path.home()/"src/trade-automate-gmo/reports")
    p.add_argument("--preflight-root",type=Path,help="specific evidence folder; default existing daily preflight folder")
    p.add_argument("--aws-input",type=Path,help="validated sanitized fx-aws-evidence-v1 read-only export")
    x=p.parse_args()
    now=timestamp(x.as_of) if x.as_of else datetime.now(JST)
    if not now:
        p.error("invalid --as-of: use an offset-bearing timestamp")
    day=x.date or now.date()
    preflight=x.preflight_root or PREFLIGHT_PARENT/f"preflight-{day.isoformat()}"
    try:
        data=collect(day,now,x.reports_root,preflight,x.aws_input)
    except ValueError as e:
        p.error(str(e))
    print(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
