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
D=2026-11-28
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
from note_affiliate_policy import decide
title = "隔離テストの題名"
body = "架空データによる隔離検証。"
decision, _ = decide({}, None, title, body, 6)
def put(file, value):
    file.write_text(json.dumps(value, ensure_ascii=False))
put(catalog, {})
put(diary, {'schema':'fx-daily-evidence-v1','report_date_jst':'2026-11-28','findings':[
    {'id':'fixture-test','status':'isolated_test','source':'fixture', 'test':'架空試験',
     'outcome':'fixture passed','production_applied':False,'publication_safe':True}]})
put(f/'note_existing_posts.json', {'ok':True,'count':1,'notes':[{'name':'既存の題名'}]})
put(f/'note_writer_result.json', {'markdown':f'# {title}\n\n{body}','evidenceIds':['fixture-test'],'adKey':None})
put(f/'article.json', {'title':title,'body':body,'eyecatch_image':str(f/'cover.png'),
    'publish':True,'affiliate_selection':decision})
PY
S="${NOTE_EDITORIAL_ENTRY:-$R/application/publish_article.sh}"
if ! /bin/bash "$S" --feedback-fixture; then cat "$T/logs/"*.log; exit 1; fi
A="$T/reports/note-articles/$D-education"
test -s "$A/manifest.json"
test ! -d "$T/reports/note-publications"
python3 - "$A/manifest.json" "$F/actual-writer-prompt.txt" "$F" <<'PY'
from pathlib import Path
import json
import hashlib
import sys
manifest, prompt, fixture = map(Path, sys.argv[1:])
m=json.loads(manifest.read_text())
assert not m["adPresent"] and m["adKey"] is None and m["hypothesisId"]=="fixture-one" and m["editorialSeries"]=="methodology"
assert m["evidence"][0]["finding"]["source"]=="fixture"
assert m["writerPromptSha256"]==hashlib.sha256(prompt.read_bytes()).hexdigest()
receipt=Path(m['receiptPath']); receipt.parent.mkdir()
receipt.write_text(json.dumps({'status':'published','title':m['title'],'noteKey':'nfixture1234',
    'url':'https://note.com/example/n/nfixture1234'}))
article=dict(key='nfixture1234', name=m['title'], status='published', read_count=7,like_count=1,comment_count=0)
for file,day,reads in [('previous.json','2026-11-21',0),('current.json','2026-11-28',7)]:
    (fixture/file).write_text(json.dumps({'captured_at':day+'T23:00:00+09:00','articles':[{**article,'read_count':reads}]}))
PY
rc=0
/bin/bash "$S" --feedback-fixture || rc=$?
test "$rc" = 3
receipt="$T/reports/note-publications/$D-education.json"
test -f "$receipt"
# Synthetic stats and simulated receipt enter the same weekly join as the Mac routine.
bash "$SRC/content_improvement/application/review.sh" note-weekly --current "$F/current.json" --previous "$F/previous.json" > "$F/weekly.json"
python3 - "$F/weekly.json" <<'PY'
import json,sys
a=json.load(open(sys.argv[1]))['articles'][0]
assert a['delta']['read_count']==7 and a['hypothesisId']=='fixture-one' and a['articleAffiliateMetrics'] is None
PY
# No replay after receipt; missing evidence must not regenerate.
rm -- "$receipt" "$T/reports/fx-daily-diary/$D.json"
mv "$T/reports/note-articles" "$T/reports/fixture-prior-articles"
/bin/bash "$S" --feedback-fixture
grep -q skipped_insufficient_evidence "$T/reports/note-feedback/health/$D.json"
test ! -e "$A/article.json"
/bin/bash "$SRC/fx_review/application/collect_diary.sh" > "$F/diary-preview.json"
test -s "$F/diary-preview.json"
test -z "$(find "$T/reports/fx-daily-diary" -type f -print -quit)"
echo 'PASS: journal → actual prompt → manifest → weekly metrics; no publish or replay'
NOTE_FIXTURE_DATE=2026-11-30 /bin/bash "$S" --feedback-fixture
grep -q skipped_editorial "$T/reports/note-feedback/health/2026-11-30.json"
grep -q '"editorialSeries": "off"' "$T/reports/note-feedback/health/2026-11-30.json"
test ! -e "$T/reports/note-articles/2026-11-30-education"
python3 - "$T" <<'PY'
from pathlib import Path
import json,sys
p=Path(sys.argv[1])/'reports/fx-daily-diary/2026-11-29.json'
p.write_text(json.dumps({'schema':'fx-daily-evidence-v1','report_date_jst':'2026-11-29','findings':[
    {'id':'fixture-test','status':'hypothesis','source':'fixture','test':'試験予定','outcome':'未確認','publication_safe':True}]}))
PY
NOTE_FIXTURE_DATE=2026-11-29 /bin/bash "$S" --feedback-fixture
grep -q skipped_insufficient_evidence "$T/reports/note-feedback/health/2026-11-29.json"
grep -q '"editorialSeries": "experiment"' "$T/reports/note-feedback/health/2026-11-29.json"
test ! -e "$T/reports/note-articles/2026-11-29-progress"
python3 - "$T" <<'PY'
from pathlib import Path
import json,sys
p=Path(sys.argv[1])/'reports/fx-daily-diary/2026-11-29.json'
o=json.loads(p.read_text());o['findings'][0].update(status='failed_test',test='実行済みの架空試験',outcome='失敗を確認')
p.write_text(json.dumps(o))
PY
NOTE_FIXTURE_DATE=2026-11-29 /bin/bash "$S" --feedback-fixture
grep -q '"editorialSeries": "experiment"' "$T/reports/note-articles/2026-11-29-progress/manifest.json"
grep -q 'シリーズ: 自動売買の試行錯誤・検証記録' "$F/actual-writer-prompt.txt"
test -z "$(find "$T/reports/note-publications" -type f -print -quit)"
echo 'PASS: weekend routing, Monday skip, Sunday evidence gate and failed test article'
