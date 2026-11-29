#!/usr/bin/env python3
"""Fail-closed offline affiliate policy; never opens or modifies link URLs."""
import argparse, datetime as dt, hashlib, json, pathlib, re, sys, unicodedata
from urllib.parse import urlsplit
JST=dt.timezone(dt.timedelta(hours=9))
RULES={
    "linux_api_vps": ("Linux/Node.jsとVPS・EC2比較を扱う記事", r"linux|node\.?js",r"vps|ec2|サーバ",r"windows|mt[45]|metatrader"),
    "windows_mt_vps": ("Windows上のMT4/MT5用VPSの比較記事",r"windows|ウィンドウズ",r"(?<![a-z0-9])mt[45](?![a-z0-9])|metatrader",r"gmo|node\.?js|linux"),
    "matsui_repeat": ("松井FXのリピート注文自体を説明する記事",r"松井",r"リピート注文",r"gmo|node\.?js|linux|mt[45]"),
    "fpo_information": ("FPOの公開情報サービス自体を説明する記事",r"fpo|エフピーオー",r"メルマガ|メールマガジン",r"gmo|node\.?js|linux|mt[45]"),
    "book_reference": ("記事の主題に対応する参考書を紹介する記事",r"書籍|参考書|本の選び方",r"入門|学習|参考資料",r"投資必勝|利益保証"),
}
KEY=re.compile(r"[a-zA-Z0-9_-]{1,64}")
HOST=re.compile(r'[a-zA-Z0-9.-]{3,200}')
CTA_BAD=re.compile(r"個人的に使用|愛用|を使ってい[るま]|実際に使|必ず儲|利益保証|絶対|必ず稼|無停止")
REPORT_ISO="%Y-%m-%d"
def read_catalog(path):
    try:
        if path.is_symlink() or path.stat().st_size>1_000_000:return {}
        v=json.loads(path.read_text(encoding='utf-8'))
        return v if isinstance(v,dict) else {}
    except (OSError,ValueError,TypeError):
        return {}
def links(offer):
    raw=offer.get("urls")
    return [x for x in raw if isinstance(x,dict)] if isinstance(raw,list) else []
def eligibility(offer, now):
    if not isinstance(offer,dict):return 'unknown_key',None
    d=offer.get('eligibility')
    if offer.get("active") is not True or not isinstance(d,dict) or d.get("state")!="verified":
        return 'approval_or_conditions_unverified',None
    checks=('approved','noteAllowed','noteLinkVerified','conditionsVerified','copyAllowed','enrollmentOpen')
    if any(d.get(x) is not True for x in checks):return 'approval_or_conditions_unverified',None
    if not isinstance(d.get('evidenceRef'),str) or not d['evidenceRef'].strip() or d.get('fitProfile') not in RULES:
        return 'approval_or_conditions_unverified',None
    for k in ('conversionCondition','rejectionCondition'):
        val=d.get(k)
        if not isinstance(val,str) or not val.strip() or len(val)>420 or '://' in val:
            return 'approval_or_conditions_unverified',None
    if not isinstance(d.get('ctaVersion'),str) or not KEY.fullmatch(d['ctaVersion']):
        return 'copy_unverified',None
    texts=[offer.get(x) for x in ('headline','description','description_short','disclosure')]
    if any(not isinstance(x,str) or not x.strip() or CTA_BAD.search(x) or '://' in x for x in texts):
        return 'copy_unverified',None
    try:
        checked=dt.datetime.fromisoformat(d['checkedAt'].replace("Z","+00:00"))
        until=dt.datetime.fromisoformat(d['validUntil'].replace("Z","+00:00"))
        if not checked.tzinfo or not until.tzinfo or not (checked<=now<until) or now-checked>dt.timedelta(days=30):
            return 'stale_or_expired_conditions',None
    except (ValueError,TypeError,KeyError,AttributeError):
        return 'stale_or_expired_conditions',None
    candidates=[]
    for entry in links(offer):
        url,label=entry.get('url'),entry.get('label')
        if not isinstance(url,str) or not isinstance(label,str) or not label.strip() or CTA_BAD.search(label) or '://' in label:
            continue
        if len(url)>3000 or re.search(r'[\s<>"\x27]',url):continue
        try:
            u=urlsplit(url)
            host=d.get('approvedHost')
            if u.scheme!='https' or not u.hostname or not HOST.fullmatch(u.hostname) or u.netloc!=u.hostname or u.hostname!=host or u.fragment:continue
        except ValueError:
            continue
        if hashlib.sha256(url.encode()).hexdigest()==d.get('approvedLinkSha256'):
            candidates.append({"url":url,"label":label})
    return ('eligible',candidates[0]) if len(candidates)==1 else ('link_missing_or_not_verified',None)
def decide(catalog, proposed, title, body, slot, now=None):
    now=now or dt.datetime.now(JST)
    d={"selectedKey":None,"reason":"no_selection","fitReason":None,"ctaVersion":None,"conditionsCheckedAt":None,
       "experiment":None}
    if slot not in (2,5):
        d['reason']='outside_ad_slot';return d,None
    if proposed is None or proposed=="":return d,None
    if not isinstance(proposed,str) or not KEY.fullmatch(proposed) or proposed not in catalog:
        d['reason']='unknown_or_multiple_keys';return d,None
    offer=catalog[proposed]
    reason, link=eligibility(offer,now); d['reason']=reason
    if not link:return d,None
    m=offer['eligibility']
    fit,p1,p2,opposite=RULES[m['fitProfile']]
    headline=unicodedata.normalize('NFKC',title).casefold()
    # Scope guard: the main search intent must already be visible in the
    # title, and required environment evidence must be present in the article.
    corpus=unicodedata.normalize('NFKC',title+"\n"+body[:15000]).casefold()
    if not ((re.search(p1,headline) or re.search(p2,headline)) and
            re.search(p1,corpus) and re.search(p2,corpus) and not re.search(opposite,corpus)):
        d['reason']='article_intent_or_environment_mismatch';return d,None
    d.update(selectedKey=proposed,reason='matched',fitReason=fit,ctaVersion=m['ctaVersion'],conditionsCheckedAt=m['checkedAt'],
             experiment={"id":"single-neutral-cta-"+m['ctaVersion'],"text":"同じ種別の記事で末尾の短い中立CTAを1件だけ試し、取得可能な広告成果を比較。"})
    # One exact approved URL. No implicit second link, banner or altered query.
    return d,{**offer,"urls":[link],"banner_image":""}
def read_proposal(path):
    try:
        if path.is_symlink() or path.stat().st_size>1024:return "__invalid__"
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:return None
    except (ValueError,OSError):return "__invalid__"
def main():
    p=argparse.ArgumentParser();p.add_argument('operation',choices=('catalog','audit'));p.add_argument('file',type=pathlib.Path)
    a=p.parse_args(); cfg=read_catalog(a.file); now=dt.datetime.now(JST)
    out=[]
    for k,v in cfg.items():
        status,_=eligibility(v,now)
        if a.operation=='audit':
            out.append({'key':k,'status':status})
        elif status=='eligible':
            e=v['eligibility']
            out.append(f"- {k}: {v['description_short']} ・{RULES[e['fitProfile']][0]}。成果条件: {e['conversionCondition']}。対象外条件: {e['rejectionCondition']}。")
    if a.operation=='audit':
        print(json.dumps(out,ensure_ascii=False,indent=2))
    else:
        print('\n'.join(out) or '(適格案件なし。adKey は null)')
if __name__=='__main__':main()
