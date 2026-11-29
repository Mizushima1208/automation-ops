"""Offline weekly note snapshot/manifest join. No network or writes."""
import argparse
import json
from pathlib import Path
from ...domain.note_metrics import build, note_key, records
from . import note_affiliate_import as affiliate_import

def manifests(articles_root, receipts_root):
    if not articles_root or not receipts_root:
        return []
    articles_root,receipts_root=Path(articles_root).resolve(),Path(receipts_root).resolve()
    found=[]
    for path in sorted(articles_root.glob('*/manifest.json')):
        if not path.resolve().is_relative_to(articles_root):
            continue
        try:
            manifest=load(path)
            receipt_path=Path(manifest['receiptPath'])
            if not receipt_path.is_absolute():
                receipt_path=receipts_root/receipt_path
            receipt_path=receipt_path.resolve()
            if not receipt_path.is_relative_to(receipts_root):
                continue
            receipt=load(receipt_path)
            if receipt.get('status') != 'published' or not manifest.get('title') or receipt.get('title') != manifest['title']:
                continue
            key=note_key(receipt.get('url'))
            if not key or receipt.get('noteKey') != key:
                continue
            found.append({**manifest,'articleUrl':receipt['url'],'noteKey':key,'_receiptVerifiedByJoin':True})
        except (ValueError,TypeError,KeyError,AttributeError,OSError):
            continue
    return found

def load(path):
    if not path:
        return None
    raw = Path(path).read_text(encoding='utf-8-sig')
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return [json.loads(line) for line in raw.splitlines() if line.strip()]

if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--current',required=True)
    for flag in ('previous','manifest','affiliate'):
        p.add_argument('--'+flag)
    p.add_argument('--articles-root')
    p.add_argument('--receipts-root')
    affiliate_import.cli_args(p,include_path=False)
    a=p.parse_args()
    try:
        result=build(load(a.current),load(a.previous),[{k:v for k,v in row.items() if k!='_receiptVerifiedByJoin'} for row in records(load(a.manifest),'articles')]+manifests(a.articles_root,a.receipts_root),affiliate_import.read_file(a.affiliate,**affiliate_import.options(a)) if a.affiliate else None)
    except (ValueError,KeyError,OSError) as e:
        p.error(str(e))
    print(json.dumps(result,ensure_ascii=False,indent=2))
