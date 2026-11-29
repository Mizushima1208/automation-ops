"""Join article metrics and attributable affiliate evidence without I/O."""
import re
from datetime import datetime
from urllib.parse import urlsplit

AFFILIATE_IMPORT_SCHEMA = 'note-affiliate-import-v1'
METRICS = ('read_count','like_count','comment_count')
KEY = re.compile(r'n[0-9a-z]+')
def note_key(url):
    if not isinstance(url, str):
        return None
    u = urlsplit(url)
    m = re.fullmatch(r'/[^/]+/n/(n[0-9a-z]+)/?', u.path)
    return m[1] if m and u.scheme == 'https' and u.netloc == 'note.com' else None

def item_url(row):
    receipt = row.get('receipt')
    return row.get('articleUrl') or row.get('receiptUrl') or (receipt.get('url') if isinstance(receipt,dict) else None)

def item_key(row):
    url = item_url(row)
    explicit = row.get('noteKey')
    if url:
        key = note_key(url)
        return key if not explicit or explicit == key else None
    return explicit if isinstance(explicit,str) and KEY.fullmatch(explicit) else None

def records(data, name):
    if data is None:
        return []
    if isinstance(data, dict):
        data = data.get(name,[data])
    if not isinstance(data,list) or any(not isinstance(r,dict) for r in data):
        raise ValueError(f'{name} must be an array of objects')
    return data

def capture(snapshot):
    if snapshot is None:
        return {},None
    rows = records(snapshot,'articles')
    by_key = {}
    for row in rows:
        key = row.get('key')
        if not isinstance(key,str) or not KEY.fullmatch(key) or key in by_key:
            raise ValueError('invalid or duplicate article snapshot key')
        if any(type(row.get(m)) is not int or row[m] < 0 for m in METRICS):
            raise ValueError(f'invalid snapshot metrics: {key}')
        by_key[key] = row
    if not rows or (snapshot.get('total_articles',len(rows)) != len(rows)):
        raise ValueError('empty or invalid article snapshot')
    raw = snapshot['captured_at']
    time = datetime.fromisoformat(raw.replace('Z','+00:00'))
    if time.tzinfo is None:
        raise ValueError('snapshot requires timestamp with timezone')
    return by_key,time

LEGACY_TYPES={m:"note_stats_v1_"+("read_count_unverified_pv" if m=="read_count" else "all_"+m) for m in METRICS}
def types(snapshot):
    if snapshot is None: return {}
    # Untyped existing archives come from this already-verified identical API.
    # Do not X-link them to a new dashboard page_view export.
    explicit=snapshot.get('metric_types')
    if explicit is None:
        return LEGACY_TYPES if snapshot.get('source_series') in (None,'note_stats_v1_filter_all') else {}
    return explicit if isinstance(explicit,dict) else {}

def build(current,previous=None,manifest=None,affiliate=None):
    current_rows,current_at = capture(current)
    previous_rows,previous_at = capture(previous)
    if previous_at and previous_at >= current_at:
        raise ValueError('previous snapshot must precede current snapshot')
    placements, conflicts, unresolved = {},set(),0
    for row in records(manifest,'articles'):
        key = item_key(row)
        present, ad_key = row.get('adPresent'),row.get('adKey')
        if not key or type(present) is not bool or (ad_key is not None and (not isinstance(ad_key,str) or not ad_key.strip())) or (not present and ad_key):
            unresolved += 1
            continue
        if key in placements and (placements[key]['adPresent'],placements[key].get('adKey')) != (present,ad_key):
            conflicts.add(key)
        placements[key] = row
    for key in conflicts:
        placements.pop(key,None)
    article_rows,placement_rows,aggregate_rows,unattributed = {},{},[],[]
    imported = isinstance(affiliate,dict) and affiliate.get('schema') == AFFILIATE_IMPORT_SCHEMA
    for source in records(affiliate,'rows'):
        row = {k:source[k] for k in ('provider','periodStart','periodEnd','impressions','clicks','conversions','approvedConversions','rejectedConversions','cancelledConversions','accruedRevenue','revenue','currency','campaign','adKey','dateBasis','periodEndInclusive','sourceCapturedAt','linkType') if k in source}
        scope = source.get('scope')
        key = item_key(source)
        claims_article = any(source.get(k) for k in ('articleUrl','receiptUrl','noteKey'))
        ad_key = row.get('adKey')
        if scope == 'article' and key in current_rows:
            placement = placements.get(key)
            conflict = key in conflicts or not placement or not placement['adPresent'] or not ad_key or placement.get('adKey') != ad_key
            if imported and placement:
                # Only an actual local published receipt establishes the handle
                # and placement, not a title, inferred source, or matching key alone.
                pub_url = item_url(placement)
                source_url = item_url(source)
                conflict = (conflict or not placement.get('_receiptVerifiedByJoin') or
                    not pub_url or not source_url or pub_url.rstrip('/') != source_url.rstrip('/'))
            if not conflict:
                article_rows.setdefault(key,[]).append(row)
                continue
        if scope == 'placement' and not claims_article and isinstance(ad_key,str) and ad_key:
            placement_rows.setdefault(ad_key,[]).append(row)
        elif scope in ('campaign','program','account','site') and not claims_article:
            aggregate_rows.append({'scope':scope,**row})
        else:
            unattributed.append({'scope':scope,'reason':'attribution not established',**row})
    current_types,previous_types=types(current),types(previous)
    out = []
    for key,row in current_rows.items():
        placement = placements.get(key)
        baseline = previous_rows.get(key)
        current_counts = {m:row[m] for m in METRICS}
        if baseline and row.get('status', 'published')=='published' and baseline.get('status','published')=='published':
            deltas={m:row[m]-baseline[m] if current_types.get(m) and current_types.get(m)==previous_types.get(m) else None for m in METRICS}
        else:
            deltas=None
        out.append({'noteKey':key,'title':row.get('name') or (placement and placement.get('title')),
                    'publishAt':row.get('publish_at'),'cumulative':current_counts,'delta':deltas,
                    'deltaStatus':('mixed_or_unknown_metric_type' if any(n is None for n in deltas.values()) else 'counter_decreased' if any(n<0 for n in deltas.values()) else 'matched') if deltas is not None else ('missing_baseline' if previous_at else 'no_previous_snapshot'),
                    'adPresent':placement['adPresent'] if placement else None,'adKey':placement.get('adKey') if placement else None,
                    'hypothesisId':placement.get('hypothesisId') if placement else None,
                    'adFitReason':placement.get('adFitReason') if placement else None,
                    'adCtaVersion':placement.get('adCtaVersion') if placement else None,
                    'adConditionsCheckedAt':placement.get('adConditionsCheckedAt') if placement else None,
                    'adExperiment':placement.get('adExperiment') if placement else None,
                    'manifestStatus':'conflicting' if key in conflicts else ('matched' if placement else 'unknown'),
                    'status':row.get('status'),'affiliateArticleRows':article_rows.get(key,[]),'articleAffiliateMetrics':(article_rows.get(key) or None)})
    return {'metricTypes':current_types,'previousMetricTypes':previous_types,'aggregationAt':current.get('aggregation_at'),'previousAggregationAt':previous.get('aggregation_at') if previous else None,'provisional':current.get('provisional'), 'capturedAt':current_at.isoformat(),'previousCapturedAt':previous_at.isoformat() if previous_at else None,
            'articles':out,'missingFromCurrent':sorted(previous_rows.keys()-current_rows.keys()),
            'manifestUnresolvedRows':unresolved,'affiliateStatus':'not_provided' if affiliate is None else ('no_rows' if not records(affiliate,'rows') else 'provided'),
            'affiliateSourceCapturedAt':affiliate.get('sourceCapturedAt') if isinstance(affiliate,dict) else None,
            'affiliateSourceScopes':affiliate.get('sourceScopes',[]) if isinstance(affiliate,dict) else [],
            'affiliateNotes':{'notNotePv':True,'doNotSumAcrossOverlappingPeriodsOrScopes':True,'missingIsNotZero':True},
            'affiliatePlacementRows':placement_rows,'affiliateAggregateRows':aggregate_rows,'affiliateUnattributedRows':unattributed}
