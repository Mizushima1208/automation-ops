#!/usr/bin/env python3
"""Fail-closed offline affiliate policy; never opens or modifies link URLs."""
import argparse, datetime as dt, hashlib, json, pathlib, re, sys, unicodedata
from urllib.parse import urlsplit
JST=dt.timezone(dt.timedelta(hours=9))
PROFILE_FILE=pathlib.Path(__file__).resolve().parents[2]/"domain/affiliate_profiles.json"
_PROFILE_CONFIG=json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
RULES=_PROFILE_CONFIG["profiles"]
SERIES_PROFILES=_PROFILE_CONFIG["seriesProfiles"]
AI_PROFILES=frozenset(SERIES_PROFILES["ai_updates"])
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
    if d['fitProfile'] in AI_PROFILES:
        terms=d.get("productTerms")
        if not isinstance(terms,list) or not 1<=len(terms)<=6 or any(
            not isinstance(term,str) or not 3<=len(term.strip())<=60 or '://' in term
            or term.strip().casefold() in {"生成ai","aiエージェント","saas","その他","生成ai saas"}
            for term in terms):
            return 'product_identity_unverified',None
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
def decide(catalog, proposed, title, body, slot, now=None, series=None):
    now=now or dt.datetime.now(JST)
    d={"selectedKey":None,"reason":"no_selection","fitReason":None,"ctaVersion":None,"conditionsCheckedAt":None,
       "experiment":None}
    if slot not in range(1,8):
        d['reason']='outside_ad_slot';return d,None
    if proposed is None or proposed=="":return d,None
    if not isinstance(proposed,str) or not KEY.fullmatch(proposed) or proposed not in catalog:
        d['reason']='unknown_or_multiple_keys';return d,None
    offer=catalog[proposed]
    reason, link=eligibility(offer,now); d['reason']=reason
    if not link:return d,None
    m=offer['eligibility']
    profile=m['fitProfile']
    if series is not None and profile not in SERIES_PROFILES.get(series,()):
        d['reason']='series_profile_mismatch';return d,None
    fit,p1,p2,opposite=RULES[profile]
    headline=unicodedata.normalize('NFKC',title).casefold()
    # Scope guard: the main search intent must already be visible in the
    # title, and required environment evidence must be present in the article.
    corpus=unicodedata.normalize('NFKC',title+"\n"+body[:15000]).casefold()
    if profile in AI_PROFILES:
        # The named service must be a main subject, not only a passing mention.
        terms=[unicodedata.normalize("NFKC", term.strip()).casefold() for term in m["productTerms"]]
        if not any(re.search(r"(?<![a-z0-9])"+re.escape(term)+r"(?![a-z0-9])",headline) for term in terms):
            d['reason']='advertised_product_not_in_scope';return d,None
    if not ((re.search(p1,headline) or re.search(p2,headline)) and
            re.search(p1,corpus) and re.search(p2,corpus) and not re.search(opposite,corpus)):
        d['reason']='article_intent_or_environment_mismatch';return d,None
    d.update(selectedKey=proposed,reason='matched',fitReason=fit,ctaVersion=m['ctaVersion'],conditionsCheckedAt=m['checkedAt'],
             experiment={"id":"single-neutral-cta-"+m['ctaVersion'],"text":"同じ種別の記事で末尾の短い中立CTAを1件だけ試し、取得可能な広告成果を比較。"})
    # One exact approved URL. No implicit second link, banner or altered query.
    return d,{**offer,"urls":[link],"banner_image":""}
def rotation_bucket(offer):
    e=offer.get('eligibility') or {}
    configured=e.get('rotationBucket')
    if configured in ('ai','fx'):
        return configured
    return 'ai' if e.get('fitProfile') in AI_PROFILES else 'fx'

def decide_rotated(catalog, key, now=None):
    now=now or dt.datetime.now(JST)
    d={"selectedKey":None,"reason":"no_eligible_rotation_offer","fitReason":None,
       "ctaVersion":None,"conditionsCheckedAt":None,"experiment":None}
    if not key or key not in catalog:return d,None
    offer=catalog[key]; status,verified=eligibility(offer,now)
    if not verified:return {**d,"reason":status},None
    meta=offer['eligibility']
    d.update(selectedKey=key,reason="category_rotation",fitReason="登録カテゴリ内の順番",
             ctaVersion=meta['ctaVersion'],conditionsCheckedAt=meta['checkedAt'])
    return d,{**offer,"headline":"PR・協賛のご案内","urls":[verified],"banner_image":""}

def rotate(catalog, series, day, articles_root, receipts_root, now=None):
    now=now or dt.datetime.now(JST)
    if series not in ('ai_updates','experiment'):raise ValueError("unknown rotation series")
    bucket='ai' if series=='ai_updates' else 'fx'
    candidates=[]
    fallback=[]
    for key,offer in catalog.items():
        if not KEY.fullmatch(key) or not eligibility(offer,now)[1]:continue
        meta=offer['eligibility']
        if rotation_bucket(offer)==bucket:candidates.append(key)
        elif meta.get('standingFooterAllowed') is True and isinstance(meta.get('standingFooterEvidenceRef'),str) and meta['standingFooterEvidenceRef'].strip():
            fallback.append(key)
    pool=candidates or fallback
    if not pool:return None
    def order(key):
        value=catalog[key]['eligibility'].get('rotationOrder')
        return value if type(value) is int else 9999,key
    pool.sort(key=order)
    history=[]
    root=receipts_root.resolve()
    for p in articles_root.glob('*/manifest.json'):
        try:
            m=json.loads(p.read_text())
            key=m.get('adKey')
            if key not in pool or m.get('editorialSeries')!=series or not m.get('adPresent'):continue
            used=dt.date.fromisoformat(m['date'])
            if used>=day:continue
            rp=pathlib.Path(m['receiptPath']).resolve()
            if rp.parent!=root or not re.fullmatch(re.escape(used.isoformat())+r'-(progress|education)\.json',rp.name):continue
            rr=json.loads(rp.read_text())
            if (rr.get('status')!='published' or rr.get('title')!=m.get('title') or not
                re.fullmatch(r'https://note\.com/[A-Za-z0-9_]+/n/'+re.escape(str(rr.get('noteKey') or '!')),str(rr.get('url')))):continue
            history.append((used,key))
        except (OSError,ValueError,KeyError,TypeError):continue
    if not history:return pool[0]
    return pool[(pool.index(max(history)[1])+1)%len(pool)]

def read_proposal(path):
    try:
        if path.is_symlink() or path.stat().st_size>1024:return "__invalid__"
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:return None
    except (ValueError,OSError):return "__invalid__"
def main():
    p=argparse.ArgumentParser();p.add_argument('operation',choices=('catalog','audit','rotate'));p.add_argument('file',type=pathlib.Path)
    p.add_argument('--series',choices=tuple(SERIES_PROFILES));p.add_argument('--day',type=dt.date.fromisoformat);p.add_argument('--articles-root',type=pathlib.Path)
    p.add_argument('--receipts-root',type=pathlib.Path);p.add_argument('--out',type=pathlib.Path)
    a=p.parse_args(); cfg=read_catalog(a.file); now=dt.datetime.now(JST)
    if a.operation=='rotate':
        if not all([a.series,a.day,a.articles_root,a.receipts_root,a.out]):p.error("rotate requires series/day/roots/out")
        key=rotate(cfg,a.series,a.day,a.articles_root,a.receipts_root,now=now)
        a.out.write_text((key or '')+'\n',encoding='utf-8')
        print('affiliate rotation: '+('selected' if key else 'eligible offer unavailable; publishing continues'))
        return
    out=[]
    for k,v in cfg.items():
        status,_=eligibility(v,now)
        if a.operation=='audit':
            out.append({'key':k,'status':status})
        elif status=='eligible':
            e=v['eligibility']
            if a.series is not None and e['fitProfile'] not in SERIES_PROFILES[a.series]:continue
            out.append(f"- {k}: {v['description_short']} ・{RULES[e['fitProfile']][0]}。成果条件: {e['conversionCondition']}。対象外条件: {e['rejectionCondition']}。")
    if a.operation=='audit':
        print(json.dumps(out,ensure_ascii=False,indent=2))
    else:
        print('\n'.join(out) or '(適格案件なし。adKey は null)')
if __name__=='__main__':main()
