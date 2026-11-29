#!/usr/bin/env python3
"""Read-only local automation status. Only allowlisted signals leave the process."""
import argparse, datetime as dt, json, os, pathlib, re, shlex, subprocess, sys
from urllib.parse import urlsplit
JST=dt.timezone(dt.timedelta(hours=9))
P=pathlib.Path
MOVES={
"com.fx.insights-analyze":("Instagram改善分析","instagram"),
"com.fx.note-quality-loop":("note週次改善","note"),
"com.user.stock-review":("株レビュー・速報","stock")}
DOTS={
"instagram":(23,0,(6,),dt.date(2026,11,29)),
"note":(23,0,(6,),dt.date(2026,11,29)),
"stock":(7,0,None,dt.date(2026,11,29)),
"diary":(20,0,None,dt.date(2026,11,28))}
MAC={
"note":("com.fx.note-daily","note記事投稿（毎日21:00）",21,0,None,90),
"ig-market":("com.fx.market-post","Instagram市場投稿（毎日07:30）",7,30,None,90),
"ig-daily":("com.fx.daily-post","Instagramデイリー投稿（毎日10:00）",10,0,None,60),
"ig-week":("com.fx.weekly-post","Instagram週次投稿（日11:00）",11,0,(6,),90),
"ig-data":("com.fx.daily-report","Instagram用日報（毎日07:00）",7,0,None,60),
"ig-insights":("com.fx.insights-fetch","Instagram実績取得（毎日11:30）",11,30,None,60),
"fx-strats":("com.fx.dump-strategies","FX戦略データ（毎日06:30）",6,30,None,45),
"fx-regime":("com.fx.regime-triggers","FX相場トリガー計算（毎日06:40）",6,40,None,45),
}
ISSUE={'失敗','期限超過','旧経路再有効','二重起動','未ロード','停止設定','障害'}
OK={'証跡確認','対象外','移管済み','安全見送り'}
ENROLL_DATE=dt.date(2026,11,28)
def attempt(f,*args):
    try:return f(*args)
    except (OSError,ValueError,TypeError,KeyError,OverflowError):return None
def timeval(x):
    if not isinstance(x,str):return None
    try:
        a=dt.datetime.fromisoformat(x.replace("Z","+00:00"))
        return a.astimezone(JST) if a.tzinfo else a.replace(tzinfo=JST)
    except ValueError:return None
def limited(path,n=256000,tail=False):
    try:
        if path.is_symlink() or not path.is_file():return None
        with path.open("rb") as f:
            size=path.stat().st_size
            if size>n and not tail:return None
            if size>n:f.seek(size-n)
            return f.read(n).decode("utf-8",errors="replace")
    except OSError:return None
def doc(p):
    try:
        s=limited(p,n=2*1024*1024)
        x=json.loads(s) if s else None
        return x if isinstance(x,dict) else None
    except ValueError:return None
def mtime(path):
    return attempt(lambda p:dt.datetime.fromtimestamp(p.stat().st_mtime,JST),path)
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

def run_binary(*args,timeout=6):
    try:
        p=subprocess.run(args,capture_output=True,text=True,timeout=timeout)
        return p.returncode,p.stdout
    except (OSError,subprocess.TimeoutExpired):return -1,''
class System:
    def __init__(self,home):
        self.home=home
        self.uid=os.getuid()
        rc,out=run_binary('/bin/launchctl','print-disabled',f'gui/{self.uid}')
        self.disable_known=rc==0
        self.disabled=dict(re.findall(r'"([^"]+)"\s*=>\s*(disabled|enabled)\b',out))
        rc,self.ps=run_binary('/bin/ps','-axo','pid=,ppid=,command=')
        self.process_known=rc==0
        self._params={}
    def old(self,label):
        loaded,_,_=self.params(label)
        return loaded,self.disabled.get(label) if self.disable_known else None
    def params(self,label):
        if label in self._params:return self._params[label]
        try:
            proc=subprocess.run(['/bin/launchctl','print',f'gui/{self.uid}/{label}'],text=True,capture_output=True,timeout=6)
        except (OSError,subprocess.TimeoutExpired):
            return (None,None,False)
        if proc.returncode!=0:
            found_not=(f'Could not find service "{label}" in domain' in proc.stderr)
            v=(False if found_not else None,None,False)
        else:
            m=re.search(r'(?m)^\s*last exit code = (-?\d+)\s*$',proc.stdout)
            n=re.search(r'(?m)^\s*state = (\S+).*$',proc.stdout)
            v=(True,int(m[1]) if m else None,bool(n and n[1]=='running'))
        self._params[label]=v
        return v
    def count(self,token):
        # Collapse parent/child wrappers that share the same command path.
        parents={}; matching=set()
        for l in self.ps.splitlines():
            cells=l.strip().split(maxsplit=2)
            if len(cells)!=3 or not cells[0].isdigit() or not cells[1].isdigit():continue
            pid,ppid=int(cells[0]),int(cells[1]);parents[pid]=ppid
            try:
                args=shlex.split(cells[2])
            except ValueError:
                continue
            exe=P(args[0]).name if args else ''
            # Only an executed shell / interpreter / script counts, never
            # strings in the editor, tooling commands, or this status process.
            eligible=args and (re.fullmatch(r'(ba|z|da)?sh|python(?:3(?:\.\d+)?)?',exe) or args[0].endswith(token))
            if not eligible:continue
            if token=='stock':
                match=any((i.endswith('/scripts/dispatch.sh') and 'stock-trade-system/' in i) or i.endswith('stock_dots_entry.py') for i in args[:5])
            else:
                match=any(i==token or i.endswith('/'+token) for i in args[:5])
            if match:matching.add(pid)
        def nested(pid):
            seen=set()
            while pid in parents and pid not in seen:
                seen.add(pid);pid=parents[pid]
                if pid in matching:return True
            return False
        return sum(not nested(pid) for pid in matching)
    def ai(self):
        rc,v=run_binary(str(self.home/'.local/bin/automation-ai'),'--provider')
        return v.strip() if rc==0 and v.strip() in ('claude','chatgpt') else None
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
def note_receipt(path,day,now):
    x=doc(path) or {}
    if x.get('status')!='published':return None
    at=timeval(x.get('checkedAt'))
    try:
        u=urlsplit(x.get('url','')); k=u.path.rstrip('/').split('/')[-1]
        if u.scheme!='https' or u.netloc!='note.com' or u.query or u.fragment or not re.fullmatch(r'/[A-Za-z0-9_]+/n/n[a-z0-9]+/?',u.path) or x.get('noteKey')!=k:return None
    except (ValueError,TypeError):return None
    return at if at and day<=at.date() and at<=now else None
def date_files(path,limit=120):
    try:
        return sorted(path.glob('*.json'),reverse=True)[:limit]
    except OSError:return []
def note_result(root,due,now):
    base=root/'reports'; p=base/'note-publications'; d=due.date().isoformat(); health=doc(base/'note-feedback'/'health'/(d+'.json')) or {}
    state=health.get('state') if health.get('date')==d and health.get('schema')=='note-daily-health-v1' else None
    when_state=timeval(health.get('at'))
    if not when_state or not due<=when_state<=now:state=None
    dates=[]
    for tag in ('education','progress'):
        at=note_receipt(p/(d+'-'+tag+'.json'),due.date(),now)
        if at:dates.append(at)
    if len(dates)>1:return '二重起動','同じ日付に複数の公開確認記録',max(dates)
    if dates:return '証跡確認','ローカルに公開確認receiptあり。現在の公開状態は照会していない',dates[0]
    if state in ('publication_unknown','prepared_requires_review','prepared_no_publish','published_verified') or (p/(d+'-publish-attempt')).exists() or any((base/'note-articles'/(d+'-'+t)/'article.json').is_file() for t in ('education','progress')):
        legacy=limited(root/'logs'/f'note-daily-{d}.log',tail=True) or ''
        previous_failure=bool(re.search(r'note-daily end \(rc=[1-9]\d*\)',legacy))
        suffix='。処理の非0終了記録あり' if previous_failure else ''
        return '結果不明','公開確認receiptがない。自動再投稿しない'+suffix,when_state
    if state in {'skipped_editorial','skipped_insufficient_evidence'}:
        return '安全見送り','根拠または題材不足による見送り。未公開',when_state
    if state=='skipped_title_unverified':return '結果不明','記事一覧または重複照合が確認できない',when_state
    if state in {'preflight_failed','network_unavailable','strategy_source_unavailable','text_generation_failed','image_generation_failed','manifest_preflight_failed'}:
        return '失敗','当該枠で準備/生成処理の失敗記録。公開成功ではない',when_state
    for p0 in date_files(p):
        q=re.match(r'^(\d{4}-\d{2}-\d{2})-(?:progress|education)\.json$',p0.name)
        if q and q[1]<d:
            y=dt.date.fromisoformat(q[1]);at=note_receipt(p0,y,now)
            if at:return present(('期限超過','当該枠の証跡なし。最終公開確認receiptは過去枠',at),now,due,90)
    return present(('証跡なし','当該枠の公開確認・見送り記録なし',None),now,due,90)
def stock_result(root,due,now,flash=False):
    if flash and now.date().weekday()>=5:return ('対象外','土日は速報なし。保有/フルレビューとは別枠',None)
    d=due.date().isoformat(); name='flash' if flash else 'review'
    base=root/'data/.stocks-dots/delivery'; file=base/(d+'-'+name+'.json')
    x=doc(file); at=mtime(file)
    if x and x.get('date')==d and x.get('slot')==name and at and due<=at<=now and at.date()==due.date():
        state=x.get('state')
        if state=='accepted' and isinstance(x.get('accepted'),list) and len(x['accepted'])>0:
            return ('証跡確認','SMTP受理記録。受信箱への着信や株発注は未確認',at)
        if state=='in-flight':return ('結果不明','送信意図が残り、全件受理は未確認。再送しない',at)
        return ('結果不明','配信記録の状態を照合できない',at)
    if file.exists():return ('結果不明','配信記録の日付・対象枠・時刻を照合できない',at)
    if due.date()<DOTS['stock'][3]:
        return ('初回待ち','Dotsへ移管後の定例枠は未到来。過去の配信と別',None)
    return present(('期限超過','当該枠の配信receiptなし。候補なし/未実行/実行失敗は区別不能',None),now,due,120)
def instagram_result(repo,key,due,now):
    d=due.date().isoformat();stem={'ig-market':'market','ig-daily':'daily','ig-week':'weekly'}[key]
    path=repo/'logs'/(stem+'-story-'+d+'.log'); s=limited(path,tail=True) or ''; at=mtime(path) if s else None
    # Accept a media ID only via exact existing publisher receipt markers.
    reels=len(re.findall(r'(?m)^\[post_story\] Reels DONE media_id=\d+\s*$',s))
    story=len(re.findall(r'(?m)^\[post_story\] Story DONE(?: media_id=\d+)?\s*$',s))
    if reels>1 or story>1:return ('二重起動','同日ログに複数の投稿完了マーカー',at)
    if reels and story:return ('証跡確認','既存処理のReels・Story両方の投稿マーカー',at)
    if reels or story:return ('結果不明','一方のみ投稿証跡。両方完了は未確認',at)
    if re.search(r'SKIPPED: ネット不通|UND_ERR_CONNECT_TIMEOUT|^Traceback \(most recent call last\):|^\[post_story\].*(?:FAIL|ERROR)',s,re.M):
        return ('失敗','当該枠に接続または投稿処理のエラー。生ログは記載しない',at)
    if 'did not signal ready' in s:return ('結果不明','公開準備完了の合図なし。公開成功は未確認',at)
    if s:return ('結果不明','当該枠に処理ログあり。投稿証跡なし',at)
    return present(('期限超過','当該枠の投稿証跡なし',None),now,due,MAC[key][5])
def data_result(root,ig,key,due,now):
    iso=due.date().isoformat()
    if key in ('fx-strats','fx-regime'):
        fn='active-strategies.json' if key=='fx-strats' else 'regime-triggers.json'
        path=root/'reports'/fn; x=doc(path) or {}
        at=next((a for k in ('as_of','generatedAt','generated_at','checked_at','timestamp') if (a:=timeval(x.get(k)))),None)
        if not at and x:at=mtime(path)
        if x and at and due<=at<=now and due.date()==at.date():return ('証跡確認','当該日付のデータ成果物。売買や約定の証明ではない',at)
        return present(('期限超過','当該日付のデータ成果物未確認',at),now,due,MAC[key][5])
    if key=='ig-data':
        path=ig/'logs'/('report-'+iso+'.log'); s=limited(path,tail=True) or ''
        if s:return ('結果不明','日報処理ログあり。成果物の照合は未確認',mtime(path))
    if key=='ig-insights':
        path=ig/'logs'/('insights-'+iso.replace('-','')+'.log'); s=limited(path,tail=True) or ''
        if re.search(r'Timeout|timed out|gaierror|Error|Traceback',s,re.I):
            return ('失敗','実績取得処理に当該日のエラー。取得完了は未確認',mtime(path))
        if s:return ('結果不明','実績取得処理ログあり。全件の取得は未確認',mtime(path))
    return present(('期限超過','当該枠のデータ処理成果未確認',None),now,due,MAC[key][5])
def ai_result(home,system,now):
    v=system.ai(); at=None
    info=limited(home/'.config/automation-ai/healthcheck-status.txt',n=300) or ''
    m=re.fullmatch(r'(GREEN|RED) (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) provider=(claude|chatgpt)\s*',info)
    if m:at=timeval(m[2])
    desc='実行provider '+(v or '未確認')+'／対応ログ healthcheck.log'
    if not m or not v or m[3]!=v or not at or at>now:
        return ('未確認',desc+'。認証チェック証跡なし/別provider',at)
    due=max(slot(now,h,0) for h in (6,12,21))
    if at<due and now>due+dt.timedelta(minutes=20):
        return ('期限超過',desc+'。最新枠の認証証跡が古い'+('（前回は失敗）' if m[1]=='RED' else ''),at)
    if m[1]=='RED':return ('失敗',desc+'。対応providerの認証チェック失敗',at)
    return ('証跡確認',desc+'。対応providerの応答チェックのみ',at)

def review(home,system,now,cache,bindings=None):
    root=home/'src/trade-automate-gmo'; ig=home/'src/fx-instagram-bot'; st=home/'src/stock-trade-system'
    rows=[]
    add=lambda g,n,r:rows.append((g,n,*r))
    add('認証','AI認証',ai_result(home,system,now))
    for label,(title,target) in MOVES.items():
        loaded,disabled=system.old(label)
        token=('insights_analyze.sh' if target=='instagram' else 'note_quality_loop.sh' if target=='note' else 'stock')
        add('旧Mac経路',title,old_route(loaded,disabled,system.count(token)))
    for key,(title,h,m,days,first) in [(k,(('Instagram改善分析' if k=='instagram' else 'note週次改善' if k=='note' else '株レビュー・速報' if k=='stock' else 'FX検証日誌'),*v)) for k,v in DOTS.items()]:
        add('Dots設定（スナップショット）',title,cache_config(cache,key,now,bindings))
        due=slot(now,h,m,days); init=when(first,h,m)
        if key=='stock':
            concurrent=system.count('stock')
            rr=('二重起動','同じ株レビュー入口の独立プロセスを複数検出',None) if concurrent>1 else stock_result(st,due,now)
            add('Dots実行・下流','株レビュー（毎日07:00／月曜フル）',rr)
            flash_due=slot(now,7,0,(0,1,2,3,4))
            add('Dots実行・下流','株速報（平日のみ07:00）',stock_result(st,flash_due,now,True))
        elif now<init:
            add('Dots実行・下流',title,('初回待ち','移管後の最初の定例枠は未到来。手動テストとは別',init))
        elif key=='diary':
            d=due.date().isoformat(); f=root/'reports/fx-daily-diary'/(d+'.json'); x=doc(f) or {}; t=timeval(x.get('checked_at_jst'))
            r=('証跡確認','当該枠の日誌ファイル。投稿・取引成功ではない',t) if x.get('schema')=='fx-daily-evidence-v1' and x.get('report_date_jst')==d and t and due<=t<=now else is_completed_run(cache,key,due,now,bindings) or present(('期限超過','当該枠の日誌/実行証跡なし',None),now,due,90)
            add('Dots実行・下流',title,r)
        else:
            # A matching artifact alone does not establish it came from a
            # scheduled Dots job, or that the consumer loaded it.
            d=due.date().isoformat()
            f=(ig/'prompts/history'/('winning_patterns-'+d+'.md') if key=='instagram' else root/'prompts/history'/('note_winning_patterns-'+d+'.md'))
            exists=f.is_file(); r=is_completed_run(cache,key,due,now,bindings)
            if exists and not r:r=('結果不明','日付付き履歴あり。無人実行・読込の照合は未確認',mtime(f))
            add('Dots実行・下流',title,r or present(('期限超過','当該定例枠の無人実行・読込証跡未確認',None),now,due,90))
    for key,(label,title,h,m,days,grace) in MAC.items():
        due=slot(now,h,m,days); loaded,ec,running=system.params(label)
        if key=='note':r=note_result(root,due,now)
        elif key in ('ig-market','ig-daily','ig-week'):r=instagram_result(ig,key,due,now)
        else:r=data_result(root,ig,key,due,now)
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
def render(rows,now):
    issues=sum(x[2] in ISSUE for x in rows)
    pending=sum(x[2] not in ISSUE|OK|{'設定確認'} for x in rows)
    summary=f'要確認 {issues}件・未確認/待ち {pending}件'
    if not issues and not pending:summary='確認範囲の証跡あり'
    lines=[f'自動処理の状態（{now.strftime("%Y-%m-%d %H:%M")} JST）',summary,
           'ローカルの許可された証跡とDots設定スナップショットの範囲。exit 0・設定済みだけでは下流成功としません。',
           'Dots設定の表示時刻＝取得時刻。表示外のDots/Codex/AWS実行・受信・注文は未照会。']
    current=None
    # Group rows without depending on their original insertion order.
    for group in dict.fromkeys(x[0] for x in rows):
        lines+=['','【'+group+'】']
        for g,n,state,detail,t in rows:
            if g==group: lines.append(f'  {n}｜{state}｜{detail}｜基準時刻 {display(t)}')
    return f'PC自動実行 {now.strftime("%m/%d")} — {summary}','\n'.join(lines)
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--header',action='store_true');a=ap.parse_args()
    home=P.home()
    now=dt.datetime.now(JST)
    config=home/'.config/automation-ai'
    rows=review(home,System(home),now,doc(config/'dots-config-snapshot.json'),doc(config/'dots-task-bindings.json'))
    subject,body=render(rows,now)
    if a.header:print('件名: '+subject)
    print(body)
if __name__=='__main__': main()
