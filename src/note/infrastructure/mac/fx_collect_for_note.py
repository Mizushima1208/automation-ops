#!/usr/bin/env python3
"""Collect dated evidence, atomically publish only to the note journal."""
import argparse,datetime as d,hashlib,json,os,pathlib,re,stat,subprocess,sys,tempfile
import fx_daily_evidence as collector
from note_feedback import load
JST=d.timezone(d.timedelta(hours=9))
TRIAL_BASENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}\.(?:txt|md|log|artifact)")
PRIVATE_TEXT = re.compile(r"https?://|/(?:home|Users|tmp|etc)/|api[_-]?key|secret|口座残高|認証情報|注文ID|建玉ID|-----BEGIN|bearer\s|(?<![0-9])\d{1,3}(?:\.\d{1,3}){3}(?![0-9])", re.I)
TRIAL_FIELDS = {"topic","hypothesis","test","outcome","unresolved","gaps"}
FIELDS = TRIAL_FIELDS | {"schema","occurredAt","status","productionApplied","sourceBasename","sourceSha256","publicationSafe"}
def validate_narrative(row):
    for k in ('topic','test'):
        if not isinstance(row[k],str) or not row[k].strip(): raise ValueError("missing trial description")
    if row['hypothesis'] is not None and not isinstance(row['hypothesis'],str): raise ValueError("bad hypothesis")
    for k in ('unresolved','gaps'):
        v=row[k]
        if v is not None and not isinstance(v,str) and (not isinstance(v,list) or any(not isinstance(x,str) for x in v)): raise ValueError("bad limitations")
    for k in ('topic','hypothesis','test','outcome','unresolved','gaps'):
        v=row[k]
        vals=[v] if not isinstance(v,list) else v
        if any(isinstance(x,str) and PRIVATE_TEXT.search(x) for x in vals):
            raise ValueError("restricted fragment")
    data=json.dumps({k:row[k] for k in sorted(TRIAL_FIELDS)},ensure_ascii=False)
    if len(data)>2000 or PRIVATE_TEXT.search(data): raise ValueError("restricted or oversize fields")
    if row['outcome'] is None and row['status'] in ('isolated_test','observation','failed_test'): raise ValueError("missing result")
    if row['outcome'] is not None and row['status']=='hypothesis': raise ValueError("untested hypothesis has no result")
    if type(row['publicationSafe']) is not bool or (row['productionApplied'] is not None and row['productionApplied'] is not False):
        raise ValueError("deployment or publication claim invalid")

def read_attachment(folder, name):
    if not isinstance(name,str) or not TRIAL_BASENAME.fullmatch(name) or '..' in name:
        raise ValueError("invalid attachment basename")
    fd=os.open(folder/name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size>2_000_000: raise ValueError("invalid attachment type")
        b=f.read(2_000_001)
    if not b or len(b)>2_000_000 or PRIVATE_TEXT.search(b.decode('utf-8')):
        raise ValueError("unsafe attachment")
    return b

def documented_trials(base, day, earliest, now):
    folder=base/'fx-daily-evidence'
    status={"status":"missing","accepted":0,"rejected":0,"coverage_complete":False}
    found=[]
    if not folder.is_dir() or folder.is_symlink():return found,status
    for pointer in sorted(folder.glob(str(day)+'-*.json'))[:40]:
        try:
            row=load(pointer)
            if set(row)!=FIELDS or row['schema']!='fx-notebook-trial-v1':raise ValueError()
            ob=collector.timestamp(row['occurredAt'])
            if not ob or not earliest<=ob<=now or row['status'] not in ('isolated_test','observation','failed_test','hypothesis'):raise ValueError()
            name=row['sourceBasename']
            validate_narrative(row)
            if hashlib.sha256(read_attachment(folder,name)).hexdigest()!=row['sourceSha256']:raise ValueError()
            deployed=row['productionApplied']
            f=collector.evidence('documented_local_trial:'+row['topic'],row['status'],'保存済み検証記録',ob,
                 {'start_jst':collector.iso(ob),'end_jst':collector.iso(ob)},row['hypothesis'],row['test'],
                 row['outcome'],deployed,row['unresolved'],row['gaps'],row['publicationSafe'] is True and row['status']!='hypothesis')
            f['sourceArtifact']=name;f['sourceSha256']=row['sourceSha256'];found.append(f)
            status['accepted']+=1
        except (ValueError,OSError,TypeError,KeyError,AttributeError):status['rejected']+=1
    status['status']='available' if found else 'invalid' if status['rejected'] else 'missing'
    return found,status

def git_metadata(repo, earliest, now):
    # No commit subjects, diffs, identities or repo URL are journalled.
    try:
        proc=subprocess.run(['/usr/bin/git','log','--format=%h','--since='+earliest.isoformat(),
             '--until='+now.isoformat(),'-n','100','--','backend'],cwd=repo,text=True,
             capture_output=True,timeout=6)
        if proc.returncode: raise ValueError()
        return {"status":"metadata_only","localCommitCountUpTo100":len(proc.stdout.splitlines()),
                "reason":"local commit activity only; deployment, motivation and outcome unknown","coverage_complete":False}
    except (ValueError,OSError,subprocess.TimeoutExpired):
        return {"status":"missing","coverage_complete":False}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--root",type=pathlib.Path,required=True);p.add_argument("--date",type=d.date.fromisoformat,required=True)
    p.add_argument("--mcp-summary",type=pathlib.Path);p.add_argument("--dry-run",action="store_true")
    p.add_argument("--preflight-root",type=pathlib.Path);a=p.parse_args()
    now=d.datetime.now(JST)
    if a.date!=now.date(): p.error("current JST date only; no retroactive/relabelled capture")
    base=a.root/'reports'
    final=base/'fx-daily-diary'/f'{a.date}.json'
    if not a.dry_run and final.exists():
        old=load(final)
        if old.get('schema')!='fx-daily-evidence-v1' or old.get('report_date_jst')!=str(a.date):
            p.error("invalid existing diary retained")
        print(json.dumps({"status":"already_present","date":str(a.date),"numberOfFindings":len(old.get('findings',[]))}));return
    folder=a.preflight_root or base/"fx-preflight"
    data=collector.collect(a.date,now,base,folder,None)
    earliest=d.datetime.combine(a.date,d.time(0),tzinfo=JST)
    trials,provided=documented_trials(base,a.date,earliest,now)
    data['findings'].extend(trials)
    data['sources']['documented_local_trials']=provided
    data['sources']['local_git_metadata']=git_metadata(a.root,earliest,now)
    s={"status":"missing","reason":"not retrieved","coverage_complete":False}
    if a.mcp_summary:
        raw=load(a.mcp_summary); stamps={}
        def when(x):
            if x is None:return None
            z=d.datetime.fromisoformat(x.replace('Z','+00:00'))
            if z.tzinfo is None or z>now+d.timedelta(seconds=30):raise ValueError("not time aware or in future")
            return z.astimezone(JST).isoformat()
        for k in ('retrievedAt','liveUpdatedAt','versionsUpdatedAt','latestCloseAt'):
            stamps[k]=when(raw.get(k))
        if not stamps['retrievedAt'] or stamps['retrievedAt'][:10]!=str(a.date):raise ValueError("same-day MCP read required")
        counts={k:raw.get(k) for k in ('liveTotal','versionTotal')}
        if any(v is not None and (type(v) is not int or v<0) for v in counts.values()):raise ValueError("invalid counts")
        s={**stamps,**counts,"status":"ledger_read_not_continuity_proof","coverage_complete":False,
           "reason":"read-only trade and version ledger status; no engine-evaluation or no-trade inference"}
        if stamps['liveUpdatedAt'] and stamps['liveUpdatedAt'][:10]!=str(a.date):s['liveFreshness']='older_than_report_day'
    data['sources']['fx_review_mcp']=s
    data['limitations'].append("チャット内の未保存試行、出典のない変更動機や効果は収集対象外。")
    if a.dry_run:
        print(json.dumps(data,ensure_ascii=False,indent=2));return
    final.parent.mkdir(parents=True,exist_ok=True)
    fd, tmp=tempfile.mkstemp(dir=final.parent,prefix=".diary.")
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(data,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
        try: os.link(tmp,final)
        except FileExistsError:
            o=load(final)
            if o.get('schema')!='fx-daily-evidence-v1' or o.get('report_date_jst')!=str(a.date):raise ValueError("existing invalid")
            print(json.dumps({"status":"already_present","date":str(a.date),"numberOfFindings":len(o.get('findings',[]))}));return
    finally: os.unlink(tmp)
    print(json.dumps({"status":"saved","date":str(a.date),"numberOfFindings":len(data.get("findings",[])),
         "sourceStatus":{k:v.get('status') for k,v in data['sources'].items()}},ensure_ascii=False))
if __name__=="__main__":main()
