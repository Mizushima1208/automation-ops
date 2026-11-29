"""Use case: collect and classify a single operational status report."""
from ...fx_review.domain.diary import recorded_in_slot
from .schedule_defaults import DOTS, MAC, MOVES
from ..domain.status import ISSUE, cache_config, display, is_completed_run, old_route, present, slot, when
from .ports import Evidence, Runtime

def review(system: Runtime, evidence: Evidence, now, cache, bindings=None):
    rows=[]
    add=lambda g,n,r:rows.append((g,n,*r))
    add('認証','AI認証',evidence.ai_health(now))
    for label,(title,target) in MOVES.items():
        loaded,disabled=system.old(label)
        token=('insights_analyze.sh' if target=='instagram' else 'note_quality_loop.sh' if target=='note' else 'stock')
        add('旧Mac経路',title,old_route(loaded,disabled,system.count(token)))
    for key,(title,h,m,days,first) in [(k,(('Instagram改善分析' if k=='instagram' else 'note週次改善' if k=='note' else '株レビュー・速報' if k=='stock' else 'FX検証日誌'),*v)) for k,v in DOTS.items()]:
        add('Dots設定（スナップショット）',title,cache_config(cache,key,now,bindings))
        due=slot(now,h,m,days); init=when(first,h,m)
        if key=='stock':
            concurrent=system.count('stock')
            rr=('二重起動','同じ株レビュー入口の独立プロセスを複数検出',None) if concurrent>1 else evidence.stock(due,now)
            add('Dots実行・下流','株レビュー（毎日07:00／月曜フル）',rr)
            flash_due=slot(now,7,0,(0,1,2,3,4))
            add('Dots実行・下流','株速報（平日のみ07:00）',evidence.stock(flash_due,now,True))
        elif now<init:
            add('Dots実行・下流',title,('初回待ち','移管後の最初の定例枠は未到来。手動テストとは別',init))
        elif key=='diary':
            d=due.date().isoformat(); t=recorded_in_slot(evidence.diary(d),due,now)
            r=('証跡確認','当該枠の日誌ファイル。投稿・取引成功ではない',t) if t else is_completed_run(cache,key,due,now,bindings) or present(('期限超過','当該枠の日誌/実行証跡なし',None),now,due,90)
            add('Dots実行・下流',title,r)
        else:
            # A matching artifact alone does not establish it came from a
            # scheduled Dots job, or that the consumer loaded it.
            d=due.date().isoformat()
            exists, updated_at = evidence.weekly_history(key, d); r=is_completed_run(cache,key,due,now,bindings)
            if exists and not r:r=('結果不明','日付付き履歴あり。無人実行・読込の照合は未確認',updated_at)
            add('Dots実行・下流',title,r or present(('期限超過','当該定例枠の無人実行・読込証跡未確認',None),now,due,90))
    for key,(label,title,h,m,days,grace) in MAC.items():
        due=slot(now,h,m,days); loaded,ec,running=system.params(label)
        if key=='note':r=evidence.note(due,now)
        elif key in ('ig-market','ig-daily','ig-week'):r=evidence.instagram(key,due,now)
        else:r=evidence.data(key,due,now)
        status,reason,at=r
        if loaded is False:
            status='未ロード';reason='期待するMacジョブが未ロード。'+reason
        elif loaded is None:
            if status not in ISSUE|{'結果不明'}:status='未確認'
            reason='Macジョブのロードを確認できない。'+reason
        elif running and status in ('期限超過','実行結果待ち','証跡なし'):
            status='実行中';reason='launchd起動中。結果は未確認'
        elif ec not in (None,0) and status not in ('失敗','結果不明','二重起動'):
            reason+='。launchd最終非0あり（当該枠との対応は未確認）'
        add('Mac下流',title,(status,'対象枠 '+display(due)+'。'+reason,at))
    if not getattr(system,'process_known',True):
        add('旧Mac経路','同時プロセス照合',('未確認','プロセス一覧を参照できない。旧ラベル再ロードとreceiptの重複は別判定',None))
    report_load,_,_=system.params('com.user.automation-report')
    report_state='未ロード' if report_load is False else '未確認' if report_load is None else '結果不明'
    add('Mac下流','運用サマリー（毎日08:00）',(report_state,'既存の送信入口を使用。着信確認用receiptはない',None))
    return rows
