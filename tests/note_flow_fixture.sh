#!/bin/bash
set -euo pipefail
R="$(cd -- "$(dirname -- "$0")/../src/note" && pwd)"
SRC="$(cd -- "$R/.." && pwd)"
W="$(mktemp -d /tmp/note-feedback-fixture.XXXXXX)"
trap 'rm -rf -- "$W"' EXIT
export HOME="$W/home"
export PYTHONDONTWRITEBYTECODE=1
T="$HOME/src/trade-automate-gmo"
N="$HOME/src/note-mcp-server"
F="$HOME/fixture"
D=2026-11-29
export NOTE_FIXTURE_DATE="$D"
mkdir -p "$T/reports/fx-daily-diary" "$T/prompts" "$N/config" "$N/src" "$F"
cp "$R/infrastructure/image/note_affiliate_policy.py" "$N/src/"
touch "$F/ENABLE_NO_NETWORK" "$F/cover.png"
echo 'NOTE_NEXT_HYPOTHESIS_JSON: {"id":"fixture-one","text":"観測と本番を明示する。"}' > "$T/prompts/note_winning_patterns.md"
python3 - "$F" "$N/config/affiliates.json" "$T/reports/fx-daily-diary/$D.json" "$R/infrastructure/image" <<'PY'
from pathlib import Path
import json
import sys
f, catalog, diary, image = map(Path, sys.argv[1:])
sys.path.insert(0, str(image))
from note_affiliate_policy import decide_rotated
title = "隔離テストの題名"
body = "架空データによる隔離検証。"
decision, _ = decide_rotated({}, None)
def put(file, value):
    file.write_text(json.dumps(value, ensure_ascii=False))
put(catalog, {})
put(diary, {'schema':'fx-daily-evidence-v1','report_date_jst':'2026-11-29','findings':[
    {'id':'fixture-test','status':'isolated_test','source':'fixture', 'test':'架空試験',
     'outcome':'fixture passed','production_applied':False,'publication_safe':True}]})
put(f/'note_existing_posts.json', {'ok':True,'count':1,'notes':[{'name':'既存の題名'}]})
put(f/'note_writer_result.json', {'markdown':f'# {title}\n\n{body}','evidenceIds':['fixture-test'],'adKey':None})
put(f/'article.json', {'title':title,'body':body,'eyecatch_image':str(f/'cover.png'),
    'publish':True,'affiliate_selection':decision})
PY
S="${NOTE_EDITORIAL_ENTRY:-$R/application/publish_article.sh}"
if ! /bin/bash "$S" --feedback-fixture; then cat "$T/logs/"*.log; exit 1; fi
A="$T/reports/note-articles/$D-progress"
test -s "$A/manifest.json"
test ! -d "$T/reports/note-publications"
python3 - "$A/manifest.json" "$F/actual-writer-prompt.txt" "$F" "$R/../../data/note/input/templates/fx_experiment.md" <<'PY'
from pathlib import Path
import json
import hashlib
import sys
manifest, prompt, fixture, template = map(Path, sys.argv[1:])
m=json.loads(manifest.read_text())
assert not m["adPresent"] and m["adKey"] is None and m["hypothesisId"]=="fixture-one" and m["editorialSeries"]=="experiment"
assert m["instagramUrl"]=="https://www.instagram.com/fx_auto_trade_ponchan/" and m["requestedAdCoverage"]=="unavailable"
a=json.loads(manifest.with_name("article.json").read_text())
assert a["required_editor_links"]==[m["instagramUrl"]] and a["body"].count(m["instagramUrl"])==1
assert m["evidence"][0]["finding"]["source"]=="fixture"
assert m["writerPromptSha256"]==hashlib.sha256(prompt.read_bytes()).hexdigest()
assert m["articleFormat"]==template.name and m["articleFormatSha256"]==hashlib.sha256(template.read_bytes()).hexdigest()
assert template.read_text().strip() in prompt.read_text()
receipt=Path(m['receiptPath']); receipt.parent.mkdir()
receipt.write_text(json.dumps({'status':'published','title':m['title'],'noteKey':'nfixture1234',
    'url':'https://note.com/example/n/nfixture1234'}))
article=dict(key='nfixture1234', name=m['title'], status='published', read_count=7,like_count=1,comment_count=0)
for file,day,reads in [('previous.json','2026-11-21',0),('current.json','2026-11-29',7)]:
    (fixture/file).write_text(json.dumps({'captured_at':day+'T23:00:00+09:00','articles':[{**article,'read_count':reads}]}))
PY
rc=0
/bin/bash "$S" --feedback-fixture || rc=$?
test "$rc" = 3
receipt="$T/reports/note-publications/$D-progress.json"
test -f "$receipt"
# Synthetic stats and simulated receipt enter the same weekly join as the Mac routine.
bash "$SRC/content_improvement/application/review.sh" note-weekly --current "$F/current.json" --previous "$F/previous.json" > "$F/weekly.json"
python3 - "$F/weekly.json" <<'PY'
import json,sys
a=json.load(open(sys.argv[1]))['articles'][0]
assert a['delta']['read_count']==7 and a['hypothesisId']=='fixture-one' and a['articleAffiliateMetrics'] is None
PY
# Existing receipt blocks replay. If the next run has no fresh diary
# evidence, prepare a clearly labelled editorial fallback using a staged writer.
rm -- "$receipt" "$T/reports/fx-daily-diary/$D.json"
mv "$T/reports/note-articles" "$T/reports/fixture-prior-articles"
python3 - "$F" <<'PY2'
from pathlib import Path
import json,sys
f=Path(sys.argv[1])
p=f/'note_writer_result.json'
w=json.loads(p.read_text());w['evidenceIds']=['method-slippage']
(f/'note_writer_result_3.json').write_text(json.dumps(w))
PY2
/bin/bash "$S" --feedback-fixture
grep -q 'prepared_no_publish' "$T/reports/note-feedback/health/$D.json"
grep -q '"editorialMode": "methodology_fallback"' "$A/manifest.json"
grep -q '"articleFormat": "methodology_fallback.md"' "$A/manifest.json"
grep -q '例は架空' "$A/article.json"
rm -- "$F/note_writer_result_3.json"
/bin/bash "$SRC/fx_review/application/collect_diary.sh" > "$F/diary-preview.json"
test -s "$F/diary-preview.json"
test -z "$(find "$T/reports/fx-daily-diary" -type f -print -quit)"
echo 'PASS: journal → actual prompt → manifest → weekly metrics; no publish or replay'
# Diary findings do not stand in for official release evidence on AI days.
NOTE_FIXTURE_DATE=2026-11-30 /bin/bash "$S" --feedback-fixture
grep -q skipped_editorial "$T/reports/note-feedback/health/2026-11-30.json"
grep -q "補欠題材" "$F/actual-writer-prompt.txt"
grep -q '"editorialSeries": "ai_updates"' "$T/reports/note-feedback/health/2026-11-30.json"
test ! -e "$T/reports/note-articles/2026-11-30-education"
python3 - "$T" "$F" <<'PY'
from pathlib import Path
import hashlib,json,sys
root,f=map(Path,sys.argv[1:])
p=root/'reports/note-feedback/ai-updates/2026-11-29.json'
p.parent.mkdir()
item=dict(product='Devin', releasedOn='2026-11-27', title='架空の更新', change='架空の変更', availability='対象未公表',url='https://docs.devin.ai/release-notes/overview#fixture')
snapshot=dict(schema='note-ai-updates-v1', checkedAt='2026-11-29T00:00:00+09:00', items=[dict(item,url='https://example.com/fake'), item])
p.write_text(json.dumps(snapshot))
spot='https://github.blog/engineering/fixture'
(p.parent/'2026-11-29.spotlight.json').write_text(json.dumps(dict(schema='note-ai-spotlight-v1',
 checkedAt='2026-11-29T00:00:00+09:00',items=[dict(publisher='GitHub',publishedOn='2026-11-26',
 title='架空の技術事例',takeaway='比較方法',limitations='標本が少ない',fxRelevance='ログ照合',url=spot)])))
path=f/'note_writer_result.json'
w=json.loads(path.read_text())
w['evidenceIds']=['ai-release-'+hashlib.sha256(b'Devin|2026-11-27|docs.devin.ai/release-notes/overview').hexdigest()[:24], 'ai-spotlight-'+hashlib.sha256(spot.encode()).hexdigest()[:24]]
path.write_text(json.dumps(w))
PY
NOTE_FIXTURE_DATE=2026-11-30 /bin/bash "$S" --feedback-fixture
A="$T/reports/note-articles/2026-11-30-education"
grep -q '"editorialSeries": "ai_updates"' "$A/manifest.json"
grep -q '"articleFormat": "ai_updates.md"' "$A/manifest.json"
python3 - "$A/manifest.json" "$F/actual-writer-prompt.txt" "$R/../../data/note/input/templates/ai_updates.md" <<'PYAI'
from pathlib import Path
import hashlib, json, sys
manifest, prompt, template = map(Path, sys.argv[1:])
d = json.loads(manifest.read_text())
assert d["articleFormatSha256"] == hashlib.sha256(template.read_bytes()).hexdigest()
actual = prompt.read_text()
headings = ("何が変わった？", "何に使えそう？", "おすすめと注意点", "まずこれから")
positions = [actual.index(heading) for heading in headings]
assert positions == sorted(positions)
PYAI
grep -q '## 公式資料' "$A/article.json"
grep -q 'https://docs.devin.ai/release-notes/overview#fixture' "$A/article.json"
grep -q '## 参考にした技術記事' "$A/article.json"
! grep -q 'example.com/fake' "$A/manifest.json"
test -z "$(find "$T/reports/note-publications" -type f -print -quit)"
echo 'PASS: alternating routes, no-source skip, official-source validation and citation'
# First title duplicates an existing article. Only the second evidence ID may
# reach the new article manifest, and there is still no publication call.
python3 - "$T" "$F" <<'PY'
from pathlib import Path
import json,sys
root,f=map(Path,sys.argv[1:])
p=root/'reports/fx-daily-diary/2026-12-03.json'
first=dict(id='fixture-first',status='isolated_test',source='fixture',test='同じ題名の候補',outcome='架空の結果',publication_safe=True)
second=dict(first,id='fixture-second',test='別の題材')
p.write_text(json.dumps(dict(schema='fx-daily-evidence-v1',report_date_jst='2026-12-03',findings=[first,second])))
body=json.loads((f/'note_writer_result.json').read_text())
first_writer={**body,'markdown':'# 既存の題名\n\nこの原稿は重複。','evidenceIds':['fixture-first']}
second_writer={**body,'evidenceIds':['fixture-second']}
(f/'note_writer_result_1.json').write_text(json.dumps(first_writer))
(f/'note_writer_result_2.json').write_text(json.dumps(second_writer))
PY
if ! NOTE_FIXTURE_DATE=2026-12-03 /bin/bash "$S" --feedback-fixture; then cat "$T/logs/note-daily-2026-12-03.log"; exit 1; fi
A="$T/reports/note-articles/2026-12-03-progress"
grep -q 'fixture-second' "$A/manifest.json"
! grep -q 'fixture-first' "$A/manifest.json"
test -z "$(find "$T/reports/note-publications" -type f -print -quit)"
echo 'PASS: duplicate title switches to an independent topic without a publication attempt'
