"""Pure status and time-slot policies. No local I/O."""
import datetime as dt

JST=dt.timezone(dt.timedelta(hours=9))
ISSUE={'失敗','期限超過','旧経路再有効','二重起動','未ロード','停止設定','障害'}
OK={'証跡確認','対象外','移管済み','安全見送り'}
def timeval(x):
    if not isinstance(x,str):return None
    try:
        a=dt.datetime.fromisoformat(x.replace("Z","+00:00"))
        return a.astimezone(JST) if a.tzinfo else a.replace(tzinfo=JST)
    except ValueError:return None
def display(t):
    return t.strftime('%m/%d %H:%M') if isinstance(t,dt.datetime) else '—'
def when(day,h,m):
    return dt.datetime.combine(day,dt.time(h,m),JST)
def slot(now,h,m,days=None):
    d=now.date()
    for _ in range(8):
        if (days is None or d.weekday() in days) and when(d,h,m)<=now:return when(d,h,m)
        d-=dt.timedelta(days=1)
def present(row,now,due,grace):
    if now<due+dt.timedelta(minutes=grace):return ('実行結果待ち','予定枠の確認猶予内',due)
    return row

def old_route(loaded,disabled,count):
    if count>1:return '二重起動','同じ入口の独立プロセスを複数検出',None
    if loaded is True:return '旧経路再有効','旧launchdがロード済み。移管先との重複リスク',None
    if disabled=='enabled':return '旧経路再有効','旧launchdが再有効化されている',None
    if loaded is False and disabled=='disabled':return '移管済み','意図どおり未ロード・disabled。移管先の実行証明とは別',None
    return '未確認','旧launchdの未ロード・disabledの両方を確認できない',None

def as_object(value):
    """Treat malformed or partial snapshots as unverified, not an outage."""
    return value if isinstance(value,dict) else {}

def snapshot_task(blob,key,bindings):
    blob=as_object(blob)
    if blob.get('schema')!='dots-config-snapshot-v1':return {}
    expected=as_object(bindings).get(key)
    task=as_object(as_object(blob.get('tasks')).get(key))
    if not isinstance(expected,str) or not expected or task.get('id')!=expected:return {}
    return task

def cache_config(blob,key,now,bindings=None):
    v=snapshot_task(blob,key,bindings)
    checked=timeval(as_object(blob).get('checkedAt'))
    if not v or not checked or checked>now:
        return ('未確認','Dots設定未確認・遠隔の実行ログは未照合',None if checked and checked>now else checked)
    nxt=timeval(v.get('next'))
    if now-checked>dt.timedelta(hours=24) or (nxt and now>=nxt):
        return ('未確認','Dots設定は古いキャッシュのみ。次回・発火・実行は未確認',checked)
    if v.get('enabled') is False:return ('停止設定','確認時点のDots設定は無効。遠隔の実行証跡とは別',checked)
    if v.get('enabled') is not True or not nxt:
        return ('未確認','有効設定または次回を確認できない',checked)
    return ('設定確認','Dots有効設定・次回 '+display(nxt)+'。実行成功とは別',checked)
def is_completed_run(blob,key,due,now,bindings=None):
    checked=timeval(as_object(blob).get('checkedAt'))
    if not checked or checked>now:return None
    record=snapshot_task(blob,key,bindings).get('lastRun')
    if not isinstance(record,dict):return None
    due2=timeval(record.get('scheduledFor'));at=timeval(record.get('completedAt'))
    if due2!=due or not at or not due<=at<=checked<=now:return None
    state=record.get('state')
    if state=='failed':return ('失敗','Dots実行履歴に当該枠の失敗',at)
    if state in ('completed','no_update'):return ('結果不明','Dots実行履歴あり。下流成果は未確認',at)
    return None
