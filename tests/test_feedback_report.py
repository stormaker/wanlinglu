import unittest
from test_asr_proofread import asr_proofread


class FeedbackReportTests(unittest.TestCase):
    def test_same_and_different_input_relations(self):
        meta = {'feedback_training': {'lecture': 30, 'asr_sha256': 'a'*64,
                'gold_sha256': 'b'*64, 'decisions_sha256': 'c'*64}}
        same = asr_proofread.make_report({}, [], [], 0, meta, {'sha256': 'a'*64})
        other = asr_proofread.make_report({}, [], [], 0, meta, {'sha256': 'd'*64})
        self.assertIn('属于训练集复跑', same)
        self.assertIn('需独立原典与听音核对', other)

    def test_missing_hash_does_not_claim_unseen_input(self):
        meta = {'feedback_training': {'lecture': 30, 'asr_sha256': 'a'*64,
                'gold_sha256': 'b'*64, 'decisions_sha256': 'c'*64}}
        report = asr_proofread.make_report({}, [], [], 0, meta)
        self.assertNotIn('当前输入关系', report)
