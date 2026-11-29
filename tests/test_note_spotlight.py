import unittest
from src.note.infrastructure.mac.note_feedback import ai_choice_ok, spotlight_url


class TestSpotlight(unittest.TestCase):
    def test_release_required_and_spotlight_is_secondary(self):
        j={"editorialSeries":"ai_updates","eligible":{
            "release":{"finding":{"status":"official_release"}},
            "report":{"finding":{"status":"technical_spotlight"}}}}
        self.assertTrue(ai_choice_ok(j,["release","report"]))
        self.assertFalse(ai_choice_ok(j,["report"]))
        del j["eligible"]["release"]
        self.assertTrue(ai_choice_ok(j,["report"]))

    def test_strict_primary_site(self):
        self.assertTrue(spotlight_url("GitHub","https://github.blog/engineering/example"))
        self.assertFalse(spotlight_url("GitHub","https://github.blog.evil.test/engineering/example"))
        self.assertFalse(spotlight_url("GitHub","https://github.blog/engineering/example?utm_source=x"))
