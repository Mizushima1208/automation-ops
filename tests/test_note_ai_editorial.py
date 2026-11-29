from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import tempfile
import json

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "src/note/infrastructure/mac"
sys.path.insert(0, str(D))
from research_ai_article import main, validate_research, run_model
from ai_editorial import CRITERIA, STEPS, verify_review

URL = 'https://docs.devin.ai/updates#item'
DOC = 'https://docs.devin.ai/guide'
EXCERPT = 'Primary source wording verified independently.'
REPORT = {"sources":[dict(url=url,title="test",fact="公式仕様",excerpt=EXCERPT)
                     for url in (URL,DOC)], "unknowns":[]}
BODY = '# 題名\n\nFX運用での読者の困りごと。\n\n' + '\n\n'.join(
    f'## {h}\n\n' + ('架空のログで根拠が残るか検証する。' * 19) + f' [{1 if i == 0 else 2}]'
    for i,h in enumerate(("何が変わった？", *STEPS)))
EDIT = {"markdown":BODY,"changes":["最初の比較を加えた"],"checks":dict.fromkeys(CRITERIA, True)}

def fetch(_):
    return f'<h2 id="item">公開資料</h2><p>{EXCERPT}</p><script>script-only fragment not in page</script>'

class TestEditorial(unittest.TestCase):
    def test_sources_match_real_visible_excerpt_not_scripts_or_wrong_host(self):
        domains={"docs.devin.ai"}
        self.assertEqual(len(validate_research(REPORT,URL,domains,fetch)["sources"]),2)
        row, extra=REPORT["sources"]
        for changed in (dict(extra, url='https://example.com/guide'),
                        dict(extra, url='https://docs.devin.ai.evil.example/guide'),
                        dict(extra, url='https://docs.devin.ai/guide#not-found'),
                        dict(extra, excerpt="script-only fragment not in page"),
                        dict(extra, excerpt="invented source sentence")):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                validate_research({"sources":[row,changed],"unknowns":[]},URL,domains,fetch)
    def test_review_blocks_short_missing_citations_unchanged_and_failed_story(self):
        self.assertEqual(verify_review('old',EDIT,2,"何が変わった？"),[1,2])
        for bad in (dict(EDIT,markdown=BODY[:400]), dict(EDIT,markdown=BODY.replace('[2]', '')),
                    dict(EDIT,checks={**EDIT["checks"],"story":False})):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                verify_review('old',bad,2,"何が変わった？")
        with self.assertRaises(ValueError):
            verify_review(BODY,EDIT,2,"何が変わった？")
    def test_model_requires_real_web_search_event(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            (root/'research.json').write_text('{}')
            with patch("research_ai_article.subprocess.run", return_value=SimpleNamespace(stdout='')):
                with self.assertRaisesRegex(ValueError, "no observed web search"):
                    run_model('fixture',root,'research','codex','model',True)
            with patch("research_ai_article.subprocess.run", return_value=SimpleNamespace(stdout=json.dumps({
              'type':'item.completed','item':{'type':'web_search'}}))):
                self.assertEqual(run_model('fixture',root,'research','codex','model',True),({},1))
    def test_gates_run_in_order_and_use_only_final_version(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            a=SimpleNamespace(**{k: root/k for k in ('context','template','output','audit','excluded','titles')})
            a.context.write_text(json.dumps({"eligible":{"fresh":{"finding":{"product":"Devin","status":"official_release"},"sourceUrl":URL}}}))
            a.template.write_text('template')
            a.titles.write_text('[]')
            stages=[]
            def model(prompt, _, stage, binary, mode, search):
                stages.append((stage,search))
                if stage == "research": return REPORT,3
                if stage == "draft": return {"markdown":"初稿"},0
                self.assertIn("初稿",prompt)
                return EDIT,0
            config=root/'config.json'
            config.write_text(json.dumps({"chatgpt":{"binary":"mock","model":"mock"}}))
            with patch.dict("os.environ",{"AUTOMATION_AI_CONFIG":str(config)}), \
                 patch("research_ai_article.run_model",side_effect=model), \
                 patch("research_ai_article.validate_research",side_effect=lambda *args:validate_research(*args,fetch=fetch)):
                self.assertEqual(main(a),0)
            self.assertEqual(stages,[('research',True),('draft',False),('revision',False)])
            self.assertEqual(json.loads(a.output.read_text())["markdown"],BODY)
            self.assertEqual(json.loads(a.audit.read_text())["webSearchCount"],3)
