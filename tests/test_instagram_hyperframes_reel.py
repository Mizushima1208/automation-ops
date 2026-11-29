import importlib.util
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

f = Path(__file__).resolve().parents[1] / "src/instagram/infrastructure/mac/hyperframes_reel.py"
sys.path.insert(0,str(f.parent))
spec = importlib.util.spec_from_file_location("hyperframes_reel", f)
reel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reel)

def fixture():
    return {"scenes":[{"id":i,"primary_text":"09:01 <FX>","secondary_text":"架空デモ","narration":"09:01を確認します。"}
                      for i in range(1,4)]}

class TestHyperFramesReel(unittest.TestCase):
    def test_html_is_escaped_and_timed_against_audio(self):
        cards = reel.card_data(fixture())
        html, cuts = reel.build_html(cards,[3.8,5.1,2.9],demo=True)
        self.assertIn('09:01 &lt;FX&gt;',html)
        self.assertIn('VOICEVOX Nemo',html)
        self.assertIn('width="1080" data-height="1920"',html)
        self.assertEqual(html.count('<audio id='),3)
        self.assertEqual(reel.spoken_japanese("09:01の欠損"),"9時1分の欠損")
        for i,cut in enumerate(cuts):
            self.assertGreater(cut["durationSeconds"],cut["narrationSeconds"]+.75)
            if i:
                self.assertAlmostEqual(cuts[i-1]["startSeconds"]+cuts[i-1]["durationSeconds"],cut["startSeconds"])

    def test_non_nemo_engine_blocks_instead_of_falling_back(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(reel,'request',return_value=b'{"uuid":"other"}') as req:
            with self.assertRaisesRegex(ValueError,'VOICEVOX Nemo required'):
                reel.synthesize(50021,10001,['架空'],Path(tmp))
            req.assert_called_once_with(50021,'/engine_manifest')

    def test_incomplete_story_is_rejected(self):
        x=fixture()
        x["scenes"][1]["id"]=5
        with self.assertRaisesRegex(ValueError,"scene order"):
            reel.card_data(x)

    def test_ponchan_template_has_frame_aligned_nonoverlapping_subtitle_cues(self):
        story={"scenes":[dict(id=i,role=r,primary_text='お試し',secondary_text='短い説明',phrases=['最初のせりふ','次のせりふ'])
                         for i,r in enumerate(('manual','instant','chomp'),1)]}
        cuts_input=[1.25,1.9]*3
        document, cuts=reel.build_hamster_html(reel.hamster_cards(story),cuts_input,30,.8)
        self.assertEqual([cut['role'] for cut in cuts],['manual','instant','chomp'])
        self.assertEqual(document.count('class="clip phrase'),6)
        self.assertEqual(document.count('<audio id='),6)
        previous_end=0
        for cut in cuts:
            for cue in cut['cues']:
                self.assertGreater(cue['captionStart'],previous_end)
                self.assertAlmostEqual(cue['captionStart']-cue['audioStart'],.07)
                self.assertGreaterEqual(cue['captionEnd'],cue['audioStart']+cue['audioDuration'])
                previous_end=cue['captionEnd']
        story['scenes'][-1]['role']='lesson'
        with self.assertRaises(ValueError):
            reel.hamster_cards(story)

    def test_reusable_opening_animates_departure_escape_and_work(self):
        import json
        template=Path(__file__).resolve().parents[1]/"data/instagram/input/templates/ponchan_opening.json"
        cards=reel.hamster_cards(json.loads(template.read_text(encoding="utf-8")),reel.OPENING_ROLES)
        video, cuts=reel.build_hamster_html(cards,[1.65]*6,30,.8,opening=True)
        self.assertEqual([x["role"] for x in cuts],["departure","escape","work"])
        self.assertIn('.owner",',video)
        self.assertIn('.gate",',video)
        self.assertIn('.paw1",',video)
        self.assertEqual(video.count('class="hero"'),3)
        self.assertNotIn('激おこ',video)
