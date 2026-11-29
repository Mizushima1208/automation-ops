#!/usr/bin/env python3
"""Save only the completed review's sanitized evidence; never reads external services."""
import argparse,datetime as dt,hashlib,json,os,pathlib,sys,tempfile
from fx_collect_for_note import PRIVATE_TEXT, TRIAL_FIELDS, validate_narrative, read_attachment
JST=dt.timezone(dt.timedelta(hours=9))
REVIEWS=('execution','strategy','maintenance')
def publish_once(dest,data):
    fd,tmp=tempfile.mkstemp(prefix='.fx-trial.',dir=dest.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        try: os.link(tmp,dest);return True
        except FileExistsError: return False
    finally: os.unlink(tmp)
def encode(x):
    return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=pathlib.Path,required=True)
    p.add_argument('--review',choices=REVIEWS,required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    a=p.parse_args()
    now=dt.datetime.now(JST)
    if now.date()!=a.date:p.error('only the current JST review slot can be saved')
    try:
        payload=sys.stdin.buffer.read(10001)
        if len(payload)>10000:raise ValueError('input too large')
        x=json.loads(payload)
        if not isinstance(x,dict) or set(x)!=TRIAL_FIELDS|{'status','productionApplied','publicationSafe','sourceBasis'}:raise ValueError('invalid input fields')
        if x['status'] not in ('isolated_test','observation','failed_test','hypothesis'):raise ValueError('invalid status')
        validate_narrative(x)
        basis=x['sourceBasis']
        if not isinstance(basis,str) or not 0<len(basis.strip())<=600 or PRIVATE_TEXT.search(basis):raise ValueError('invalid source basis')
        # No private URLs, IDs, logs or chat are copied, only the completed review summary.
        # Do not change the attachment on retries; exclude wall clock from its digest.
        artifact=encode({"review":a.review,"reviewDateJst":str(a.date),**x})
        digest=hashlib.sha256(artifact).hexdigest()
        reports=a.root/'reports'
        if reports.is_symlink():raise ValueError('reports symlink')
        dest=reports/'fx-daily-evidence'
        dest.mkdir(parents=True,exist_ok=True)
        if dest.is_symlink():raise ValueError('evidence directory symlink')
        key=f'{a.date}-{a.review}'
        pointer=dest/(key+'.json')
        attachment=f'{key}-{digest[:16]}.txt'
        if pointer.exists() or pointer.is_symlink():
            # Validate existing slot, never follow a link or overwrite conflicting evidence.
            if pointer.is_symlink() or not pointer.is_file() or pointer.stat().st_size>10000:raise ValueError('unsafe existing pointer')
            previous=json.loads(pointer.read_bytes())
            if previous.get('sourceSha256')!=digest or previous.get('sourceBasename')!=attachment:
                print('existing_slot_retained');return 3
            if hashlib.sha256(read_attachment(dest,attachment)).hexdigest()!=digest:raise ValueError('existing attachment differs')
            print('already_saved');return 0
        publish_once(dest/attachment,artifact)
        if hashlib.sha256(read_attachment(dest,attachment)).hexdigest()!=digest:raise ValueError('unsafe attachment')
        row={'schema':'fx-notebook-trial-v1','occurredAt':now.isoformat(timespec='microseconds'),
             **{k:v for k,v in x.items() if k!='sourceBasis'},'sourceBasename':attachment,'sourceSha256':digest}
        result=publish_once(pointer,encode(row))
        if not result:
            print('concurrent_slot_retained');return 3
        print(f'saved {key}.json and verified attachment SHA-256');return 0
    except (OSError,ValueError,TypeError,KeyError) as e:
        print('review evidence not saved: '+type(e).__name__,file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
