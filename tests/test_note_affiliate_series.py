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
        self.assertIsNotNone(self.decide(value, 'Devinでテスト', 'コードを検証', 'ai_updates', 7)[1])

    def test_unverified_ai_candidate_is_never_enabled(self):
        value = offer('genai_coding_saas', ['Devin'])
        value['eligibility']['noteAllowed'] = False
        self.assertIsNone(self.decide(value, 'Devinでテスト', 'コードを検証', 'ai_updates')[1])


class TestAffiliateRotation(unittest.TestCase):
    def test_receipt_only_rotation_retry_and_empty_category(self):
        import json,tempfile
        from datetime import date
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); articles=base/'articles'; receipts=base/'receipts'
            articles.mkdir(); receipts.mkdir()
            aa=offer('genai_ops_saas',['ChatGPT'])
            bb=offer('genai_ops_saas',['Claude'])
            fx=offer('linux_api_vps')
            aa['eligibility']['rotationOrder']=1
            bb['eligibility']['rotationOrder']=2
            cfg={'fx':fx,'b':bb,'a':aa}
            today=date(2026,11,29)
            def pick(series='ai_updates'):
                return policy.rotate(cfg,series,today,articles,receipts,NOW)
            self.assertEqual(pick(),'a')
            self.assertEqual(pick('experiment'),'fx')
            md=articles/'older'; md.mkdir()
            receipt=receipts/'2026-11-27-education.json'
            (md/'manifest.json').write_text(json.dumps(dict(adKey='a',adPresent=True,
                title='旧記事',date='2026-11-27',editorialSeries='ai_updates',receiptPath=str(receipt))))
            published=dict(status='published',title='旧記事',noteKey='nabc123',url='https://note.com/demo/n/nabc123')
            receipt.write_text(json.dumps({**published,'status':'submitting'}))
            self.assertEqual(pick(),'a')  # 未確定では進まない
            receipt.write_text(json.dumps(published))
            self.assertEqual(pick(),'b')
            self.assertEqual(pick(),'b')  # 再実行で二重に進まない
            self.assertEqual(policy.decide_rotated(cfg,'b',NOW)[1]['urls'][0]['url'],URL)
            aa['eligibility']['noteAllowed']=False
            bb['eligibility']['approved']=False
            self.assertIsNone(pick())
            self.assertIsNone(policy.decide_rotated(cfg,'b',NOW)[1])
            fx['eligibility'].update(standingFooterAllowed=True,standingFooterEvidenceRef='fixture consent')
            self.assertEqual(pick(),'fx')
