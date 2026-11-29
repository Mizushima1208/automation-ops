#!/usr/bin/env python3
"""Read-only inspection, apart from publisher confirmation of its own receipt."""
import argparse, datetime as d, json, pathlib as p, subprocess, sys
from note_feedback import load,save
JST=d.timezone(d.timedelta(hours=9))
def same_path(raw, expected):
    if not isinstance(raw,str) or not raw:
        return False
    candidate=p.Path(raw)
    return candidate.is_absolute() and candidate.resolve()==expected.resolve()

def main():
    x=argparse.ArgumentParser()
    x.add_argument('--root',type=p.Path,required=True);x.add_argument('--note-root',type=p.Path,required=True)
    x.add_argument('--date',type=d.date.fromisoformat,required=True)
    x.add_argument('--reports-root',type=p.Path);x.add_argument('--lock-path',type=p.Path)
    x.add_argument('--inspect',action='store_true')
    x.add_argument('--publisher',type=p.Path)
    x.add_argument('--node',default='node')
    a=x.parse_args(); at=a.date.isoformat(); base=a.reports_root or a.root/'reports'; receipts=base/'note-publications'
    lock=a.lock_path or a.root/'logs'/'.note-daily.lock'
    articles=[base/'note-articles'/f'{at}-{t}'/'article.json' for t in ('progress','education')]
    files=[q for q in articles if q.is_file() and not q.is_symlink()]
    marker=receipts/f'{at}-publish-attempt'
    row={'date':at,'readOnlyNetwork':True,'state':'no_record','requiresAction':False,'publishedVerified':False}
    try:
        if marker.exists() and len(files)==1:
            m=load(marker)
            if m.get('date')!=at or not same_path(m.get('articlePath'),files[0]):
                raise ValueError("attempt mismatch")
        if len(files)==1:
            article=load(files[0]); expected=receipts/(files[0].parent.name+'.json')
            if not same_path(article.get('receipt_path'),expected):
                raise ValueError("receipt pointer mismatch")
            if expected.is_file() and not expected.is_symlink():
                if a.inspect:
                    if not a.publisher: raise ValueError('publisher path required for reconciliation')
                    rc=subprocess.run([a.node,str(a.publisher),'--reconcile',str(files[0])],
                         cwd=a.note_root,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,timeout=38)
                    try: out=json.loads(rc.stdout)
                    except ValueError: out={}
                    if rc.returncode==0 and out.get('status')=='public_confirmed':
                        row.update(state='published_verified',publishedVerified=True,url=out.get('url'))
                        manifest=files[0].parent/'manifest.json'
                        if manifest.is_file() and not manifest.is_symlink():
                            doc=load(manifest)
                            if doc.get('title')==article.get('title') and same_path(doc.get('receiptPath'),expected):
                                doc.update(articleUrl=out.get('url'),publicationState='published_verified')
                                save(manifest,doc)
                        print(json.dumps(row,ensure_ascii=False));return 0
                row.update(state='publication_unknown',requiresAction=True)
            else:
                row.update(state='publication_unknown' if marker.exists() or not (files[0].parent/'manifest.json').exists()
                           else 'prepared_not_confirmed',requiresAction=True)
        elif len(files)>1 or marker.exists() or any(receipts.glob(f'{at}-*.json')):
            row.update(state='publication_unknown',requiresAction=True)
        else:
            health=base/'note-feedback'/'health'/f'{at}.json'
            if health.is_file():
                state=load(health).get('state','no_record')
                row.update(state=state,requiresAction=not state.startswith('skipped_') or state=='skipped_title_unverified')
            elif a.date < d.datetime.now(JST).date():
                row.update(state='scheduled_run_unconfirmed',requiresAction=True)
    except (ValueError,OSError,TypeError,AttributeError,subprocess.TimeoutExpired):
        # Preserve attempt and lock; uncertain is never treated as not published.
        row.update(state='publication_unknown',requiresAction=True)
    if lock.exists(): row['sharedLockExists']=True
    print(json.dumps(row,ensure_ascii=False))
    return 3 if row['requiresAction'] else 4
if __name__=='__main__':sys.exit(main())
