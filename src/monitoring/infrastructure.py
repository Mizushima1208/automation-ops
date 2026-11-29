"""Read-only filesystem and macOS command adapters."""
import datetime as dt
import json
import os
from pathlib import Path as P
import re
import shlex
import subprocess
from ..instagram.domain import publication_counts
from ..note.domain import published_at
from ..stock_review.domain import receipt_state

from .config import DOTS, MAC
from .domain import JST, present, slot, timeval

def attempt(f,*args):
    try:return f(*args)
    except (OSError,ValueError,TypeError,KeyError,OverflowError):return None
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
def note_receipt(path,day,now):
    return published_at(doc(path) or {},day,now)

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
    state = receipt_state(x, d, name) if x else None
    if state and at and due<=at<=now and at.date()==due.date():
        if state=='accepted':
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
    reels, story = publication_counts(s)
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


class MacEvidence:
    def __init__(self, home, system):
        self.home = home
        self.system = system
        self.fx = home / 'src/trade-automate-gmo'
        self.ig = home / 'src/fx-instagram-bot'
        self.stocks = home / 'src/stock-trade-system'

    def ai_health(self, now):
        return ai_result(self.home, self.system, now)

    def note(self, due, now):
        return note_result(self.fx, due, now)

    def stock(self, due, now, flash=False):
        return stock_result(self.stocks, due, now, flash)

    def instagram(self, key, due, now):
        return instagram_result(self.ig, key, due, now)

    def data(self, key, due, now):
        return data_result(self.fx, self.ig, key, due, now)

    def diary(self, date):
        return doc(self.fx / 'reports/fx-daily-diary' / (date + '.json')) or {}

    def weekly_history(self, key, date):
        root, name = (self.ig, 'winning_patterns-') if key == 'instagram' else (self.fx, 'note_winning_patterns-')
        path = root / 'prompts/history' / (name + date + '.md')
        return path.is_file(), mtime(path)
