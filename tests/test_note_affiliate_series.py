from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
import importlib.util
import unittest

file = Path(__file__).resolve().parents[1] / 'src/note/infrastructure/image/note_affiliate_policy.py'
spec = importlib.util.spec_from_file_location('series_test_policy', file)
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)

NOW = datetime(2026, 11, 29, tzinfo=timezone.utc)
URL = 'https://example.test/approved-test-link'


def offer(profile, terms=None):
    return dict(active=True, headline='架空テスト', description='説明', description_short='概要', disclosure='PR',
                urls=[dict(url=URL, label='公式の説明')],
                eligibility=dict(state='verified', approved=True, noteAllowed=True,
                                 noteLinkVerified=True, conditionsVerified=True, copyAllowed=True,
                                 enrollmentOpen=True, evidenceRef='synthetic', fitProfile=profile,
                                 productTerms=terms, conversionCondition='対象の操作', rejectionCondition='無効な操作',
                                 ctaVersion='fixture-v1', checkedAt=NOW.isoformat(),
                                 validUntil=(NOW+timedelta(days=1)).isoformat(), approvedHost='example.test',
                                 approvedLinkSha256=hashlib.sha256(URL.encode()).hexdigest()))


class TestAffiliateSeries(unittest.TestCase):
    def decide(self, value, title, body, series, slot=5):
        return policy.decide({'fixture': value}, 'fixture', title, body, slot, now=NOW, series=series)

    def test_ai_article_matched_to_its_named_saas_only(self):
        value = offer('genai_ops_saas', ['ChatGPT'])
        match, selected = self.decide(value, 'ChatGPTで障害ログを読む', '生成AIで障害ログを確認する。', 'ai_updates')
        self.assertEqual(match['selectedKey'], 'fixture')
        self.assertEqual(selected['urls'][0]['url'], URL)
        mismatch, selected = self.decide(value, 'Claudeで障害ログを読む', '比較欄でChatGPTにも言及する。', 'ai_updates')
        self.assertEqual(mismatch['reason'], 'advertised_product_not_in_scope')
        self.assertIsNone(selected)

    def test_vps_not_inserted_into_ai_update_even_if_headline_fits(self):
        value = offer('linux_api_vps')
        mismatch, selected = self.decide(value, 'Linux VPS比較', 'Node.jsのサーバ', 'ai_updates')
        self.assertEqual(mismatch['reason'], 'series_profile_mismatch')
        self.assertIsNone(selected)
        matched, selected = self.decide(value, 'Linux VPS比較', 'Node.jsのサーバ', 'experiment')
        self.assertEqual(matched['selectedKey'], 'fixture')

    def test_fallback_and_non_ad_slots_remain_ad_free(self):
        value = offer('genai_coding_saas', ['Devin'])
        self.assertIsNone(self.decide(value, 'Devinでテスト', 'コードを検証', 'methodology_fallback')[1])
        self.assertIsNone(self.decide(value, 'Devinでテスト', 'コードを検証', 'ai_updates', 7)[1])

    def test_unverified_ai_candidate_is_never_enabled(self):
        value = offer('genai_coding_saas', ['Devin'])
        value['eligibility']['noteAllowed'] = False
        self.assertIsNone(self.decide(value, 'Devinでテスト', 'コードを検証', 'ai_updates')[1])
