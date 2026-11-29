import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

f = Path(__file__).resolve().parents[1] / "src/instagram/infrastructure/mac/hyperframes_reel.py"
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
            self.assertGreater(cut["durationSeconds"],cut["narrationSeconds"]+.15)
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
