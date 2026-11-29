"""Offline, allow-list affiliate export normalization. No authentication or I/O except one file read."""
from __future__ import annotations

import argparse
import csv
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import io
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

JST = timezone(timedelta(hours=9))
from ...domain.note_metrics import AFFILIATE_IMPORT_SCHEMA as SCHEMA
MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 10000
NUMBERS = ('impressions', 'clicks', 'conversions', 'approvedConversions', 'rejectedConversions', 'cancelledConversions', 'accruedRevenue', 'revenue')
BASIS = {'occurrence', 'approval', 'traffic'}
SCOPES = {'article', 'placement', 'program', 'campaign', 'site', 'account'}
LINKS = {'a8_note', 'a8_standard', 'unknown'}
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}')
NOTE = re.compile(r'/[A-Za-z0-9_-]+/n/(n[0-9a-z]+)/?')
KEYS = {'scope','periodStart','periodEnd','noteKey','articleUrl','adKey','campaign',
        'attributionEvidence',*NUMBERS}
HEADERS = {
 '日付':'day', '年月日':'day', '発生日':'occurrenceDay', '確定日':'approvalDay',
 '開始日':'periodStart', '期間開始日':'periodStart', '終了日':'periodEnd','期間終了日':'periodEnd',
 'インプレッション数':'impressions', 'クリック数':'clicks',
 '発生件数':'conversions', '確定件数':'approvedConversions', '否認件数':'rejectedConversions', 'キャンセル件数':'cancelledConversions',
 '発生金額':'accruedRevenue', '確定金額':'revenue',
 'プログラムID':'campaign', 'プログラムＩＤ':'campaign',
 'periodStart':'periodStart','periodEnd':'periodEnd', 'date':'day','programId':'campaign',
 **{m:m for m in NUMBERS},
}


def official_article_key(url):
    if not isinstance(url,str) or len(url)>250:
        return None
    try:
        u=urlsplit(url)
    except ValueError:
        return None
    match=NOTE.fullmatch(u.path)
    return match.group(1) if match and u.scheme=='https' and u.netloc=='note.com' and not u.query and not u.fragment else None


def day(value):
    if not isinstance(value,str):
        raise ValueError('expected a date')
    value=value.strip().replace('/','-')
    if not re.fullmatch(r'\d{4}-\d{1,2}-\d{1,2}',value):
        raise ValueError('expected a date in YYYY-MM-DD format')
    y,m,d=map(int,value.split('-'))
    return date(y,m,d)


def observed(value):
    if value is None:
        return None
    if not isinstance(value,str) or len(value)>60:
        raise ValueError('expected an offset-bearing capture timestamp')
    stamp=datetime.fromisoformat(value.replace('Z','+00:00'))
    if stamp.tzinfo is None:
        raise ValueError('expected an offset-bearing capture timestamp')
    return stamp.astimezone(JST)


def number(value, key, currency):
    if value is None:
        return None
    if isinstance(value,str):
        s=value.strip()
        if s in ('','-','—','―','–'):
            return None
        if key in ('accruedRevenue','revenue') and currency=='JPY':
            s=s.removeprefix('¥').removeprefix('￥').removesuffix('円').strip()
        # Validate grouping before stripping punctuation.
        if not re.fullmatch(r'[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?',s):
            raise ValueError('invalid numeric value')
        try:
            n=Decimal(s.replace(',',''))
        except InvalidOperation as exc:
            raise ValueError('invalid numeric value') from exc
    elif type(value) in (int,float,Decimal):
        n=Decimal(str(value))
    else:
        raise ValueError('invalid numeric value')
    if not n.is_finite() or abs(n)>Decimal('1000000000000'):
        raise ValueError('numeric value out of bounds')
    if key not in ('accruedRevenue','revenue'):
        if n<0 or n!=n.to_integral_value():
            raise ValueError('count must be a nonnegative integer')
        return int(n)
    if n!=n.quantize(Decimal('.01')):
        raise ValueError('money must use at most two decimal places')
    return int(n) if n==n.to_integral_value() else float(n)


def normal_row(r, provider, basis, currency, link_type, captured):
    if not isinstance(r,dict) or not set(r)<=KEYS:
        raise ValueError('unknown or invalid row fields')
    scope=r.get('scope')
    if scope not in SCOPES:
        raise ValueError('scope is invalid')
    start,end=day(r.get('periodStart')),day(r.get('periodEnd'))
    if start>end or (captured and end > captured.date()):
        raise ValueError('period is invalid')
    key,url,proof=r.get('noteKey'),r.get('articleUrl'),r.get('attributionEvidence')
    ad,camp=r.get('adKey'),r.get('campaign')
    if (ad is not None and (not isinstance(ad,str) or not NAME.fullmatch(ad))) or (camp is not None and (not isinstance(camp,str) or not NAME.fullmatch(camp))):
        raise ValueError('invalid dimension; use an opaque local alias or program id')
    if scope=='article':
        # An explicit curated/provider row is mandatory. Input provenance is not
        # authenticated here; the weekly join checks the matching live receipt.
        if (proof!='exact_article_metric_in_provider_export' or not ad or not key
            or official_article_key(url)!=key):
            raise ValueError('exact provider article attribution is missing')
    elif key is not None or url is not None or proof is not None:
        raise ValueError('aggregate scope cannot claim article attribution')
    if scope=='placement' and not ad:
        raise ValueError('placement requires adKey')
    if scope in ('campaign','program') and not camp:
        raise ValueError('program/campaign requires program id or campaign alias')
    values={k:number(r.get(k),k,currency) for k in NUMBERS}
    if provider=='a8' and link_type=='a8_note':
        # The supplier states SNS/note-issued links do not report impressions.
        values['impressions']=None
    if any(values[k] is not None for k in ('accruedRevenue','revenue')) and not currency:
        raise ValueError('currency required for monetary values')
    return {'provider':provider,'scope':scope,'periodStart':start.isoformat(),
            'periodEnd':end.isoformat(),'dateBasis':basis,'periodEndInclusive':True,
            'sourceCapturedAt':captured.isoformat() if captured else None,
            'currency':currency,'linkType':link_type,**values,
            **{k:r[k] for k in ('articleUrl','noteKey','adKey','campaign','attributionEvidence')
               if r.get(k) is not None}}


def normalize(data):
    allowed={'schema','provider','dateBasis','currency','linkType','capturedAt','rows'}
    if not isinstance(data,dict) or data.get('schema')!=SCHEMA or not set(data)<=allowed:
        raise ValueError('affiliate JSON schema is missing or invalid')
    provider,basis,currency=data.get('provider'),data.get('dateBasis'),data.get('currency')
    link_type=data.get('linkType','unknown')
    if not isinstance(provider,str) or not NAME.fullmatch(provider) or basis not in BASIS:
        raise ValueError('provider and dateBasis are required')
    provider={'a8.net':'a8'}.get(provider.lower(),provider.lower())
    if currency is not None and (not isinstance(currency,str) or not re.fullmatch('[A-Z]{3}',currency)):
        raise ValueError('currency must use an ISO three-letter code')
    if link_type not in LINKS or (link_type.startswith('a8_') and provider!='a8'):
        raise ValueError('linkType is invalid')
    captured=observed(data.get('capturedAt'))
    rows=data.get('rows')
    if not isinstance(rows,list) or len(rows)>MAX_ROWS:
        raise ValueError('affiliate rows invalid or too many')
    output=[]; identities=set()
    for i,r in enumerate(rows,1):
        try:
            x=normal_row(r,provider,basis,currency,link_type,captured)
        except (ValueError,TypeError,KeyError) as exc:
            raise ValueError(f'affiliate row {i}: {exc}') from None
        ident=tuple(x.get(k) for k in ('scope','periodStart','periodEnd','campaign','adKey','noteKey'))
        if ident in identities:
            raise ValueError(f'affiliate row {i}: duplicate aggregate dimension and period')
        identities.add(ident); output.append(x)
    return {'schema':SCHEMA,'sourceProvided':True,'sourceCapturedAt':captured.isoformat() if captured else None,
            'provider':provider,'dateBasis':basis,'currency':currency,'linkType':link_type,
            'sourceScopes':sorted({x['scope'] for x in output}),
            'attributionEvidenceVerifiedByProviderHere':False,'rows':output}


def canonical(report):
    # Write this schema to the weekly input store, not the output/report JSON.
    # A managed verified.json needs a real export capture time and stated scope.
    if report.get('sourceCapturedAt') is None or not report.get('rows'):
        raise ValueError('verified canonical export requires a capture time and at least one scoped row')
    return {'schema':SCHEMA,'provider':report['provider'],'dateBasis':report['dateBasis'],
            'currency':report['currency'],'linkType':report['linkType'],'capturedAt':report['sourceCapturedAt'],
            'rows':[{k:v for k,v in r.items() if k in KEYS} for r in report['rows']]}


def read_csv(text,*,scope,basis,period_start=None,period_end=None,captured=None,link_type='unknown',dimension=None):
    if scope not in ('program','campaign','site','account') or basis not in BASIS:
        raise ValueError('CSV needs explicit program/campaign/site/account scope and date basis; never article')
    if (period_start is None)!=(period_end is None):
        raise ValueError('both period endpoints are required together')
    try:
        rows=csv.reader(io.StringIO(text,newline=''),strict=True)
        raw_headers=next(rows, None)
        if not raw_headers or len(raw_headers)>128:
            raise ValueError('CSV header missing or too wide')
        named=[HEADERS.get(x.strip()) for x in raw_headers]
        used={x for x in named if x}
        if not used.intersection(NUMBERS) or sum(x is not None for x in named)!=len(used):
            raise ValueError('CSV requires recognized metrics without duplicate mapped headers')
        if ('occurrenceDay' in used and basis!='occurrence') or ('approvalDay' in used and basis!='approval'):
            raise ValueError('declared date basis conflicts with CSV header')
        normalized=[]
        for i,row in enumerate(rows,2):
            if not row or not any(v.strip() for v in row):
                continue
            if len(row)!=len(named) or len(normalized)>=MAX_ROWS:
                raise ValueError(f'CSV row {i}: invalid columns or too many rows')
            picked={k:x.strip() for k,x in zip(named,row) if k and x.strip()}
            # Report totals are not mixed with dated/program rows.
            if row and row[0].strip() in ('合計','総計','TOTAL','Total'):
                continue
            dates=[picked.pop(k) for k in ('day','occurrenceDay','approvalDay') if k in picked]
            if len(dates)>1:
                raise ValueError(f'CSV row {i}: conflicting day dimensions')
            a,b=picked.get('periodStart'),picked.get('periodEnd')
            if (a is None)!=(b is None) or (a and dates):
                raise ValueError(f'CSV row {i}: ambiguous period')
            if dates:
                a=b=dates[0]
            if a is None:
                a,b=period_start,period_end
            elif period_start and not (day(period_start)<=day(a)<=day(b)<=day(period_end)):
                raise ValueError(f'CSV row {i}: date outside declared bounds')
            if dimension:
                if picked.get('campaign') and picked['campaign']!=dimension:
                    raise ValueError(f'CSV row {i}: program conflicts with explicit dimension')
                picked['campaign']=dimension
            normalized.append({**picked,'scope':scope,'periodStart':a,'periodEnd':b})
    except csv.Error as exc:
        raise ValueError('invalid CSV syntax') from exc
    return normalize({'schema':SCHEMA,'provider':'a8','dateBasis':basis,'currency':'JPY',
                      'linkType':link_type,'capturedAt':captured,'rows':normalized})


def read_file(path, **kwargs):
    p=Path(path)
    if not p.is_file() or p.is_symlink():
        raise ValueError('affiliate export must be a regular file')
    with p.open('rb') as f:
        raw=f.read(MAX_BYTES+1)
    if not raw or len(raw)>MAX_BYTES:
        raise ValueError('affiliate export empty or too large')
    if p.suffix.lower()=='.json':
        def pairs(items):
            d={}
            for k,v in items:
                if k in d:
                    raise ValueError('duplicate JSON object key')
                d[k]=v
            return d
        return normalize(json.loads(raw.decode('utf-8-sig'),object_pairs_hook=pairs,parse_float=Decimal))
    if p.suffix.lower()=='.csv':
        try:
            source=raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            source=raw.decode('cp932')
        return read_csv(source,**kwargs)
    raise ValueError('affiliate export must be .json or .csv')


def cli_args(p, *, include_path=True):
    if include_path:
        p.add_argument('--input',required=True)
    p.add_argument('--csv-scope',choices=('program','campaign','site','account'))
    p.add_argument('--csv-date-basis',choices=sorted(BASIS))
    p.add_argument('--csv-period-start')
    p.add_argument('--csv-period-end')
    p.add_argument('--csv-captured-at')
    p.add_argument('--csv-link-type',choices=sorted(LINKS),default='unknown')
    p.add_argument('--csv-dimension',help='explicit safe program ID or alias, when validated against CSV')


def options(a):
    return dict(scope=a.csv_scope,basis=a.csv_date_basis,period_start=a.csv_period_start,
                period_end=a.csv_period_end,captured=a.csv_captured_at,link_type=a.csv_link_type,dimension=a.csv_dimension)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    cli_args(p)
    p.add_argument('--canonical',action='store_true',help='write revalidatable input JSON for managed verified.json')
    a=p.parse_args()
    try:
        output=read_file(a.input,**options(a))
        if a.canonical:
            output=canonical(output)
    except (ValueError,KeyError,TypeError,OSError,UnicodeError) as exc:
        p.error(str(exc))
    print(json.dumps(output,ensure_ascii=False,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
