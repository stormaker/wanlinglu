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

    def test_history_identifies_earlier_training_lecture(self):
        item = lambda n, c: {'lecture': n, 'asr_sha256': c*64, 'gold_sha256': 'b'*64,
                             'decisions_sha256': 'c'*64}
        meta = {'feedback_training': item(31, 'a'),
                'feedback_training_history': [item(29, 'e'), item(31, 'a')]}
        report = asr_proofread.make_report({}, [], [], 0, meta, {'sha256': 'e'*64})
        self.assertIn('与 L29 回流的训练ASR相同，属于训练集复跑', report)

    def test_invalid_history_is_rejected(self):
        dictionary = {'meta': {'total_entries': 0,
                      'feedback_training_history': [{'lecture': 29}]}, 'rules': []}
        with self.assertRaisesRegex(ValueError, 'feedback_training_history'):
            asr_proofread.validate_dict(dictionary)

    def test_missing_hash_does_not_claim_unseen_input(self):
        meta = {'feedback_training': {'lecture': 30, 'asr_sha256': 'a'*64,
                'gold_sha256': 'b'*64, 'decisions_sha256': 'c'*64}}
        report = asr_proofread.make_report({}, [], [], 0, meta)
        self.assertNotIn('当前输入关系', report)
        self.assertNotIn('本输入为训练集复跑', report)

    def test_unseen_input_does_not_claim_training_fit(self):
        meta = {'feedback_training': {'lecture': 33, 'asr_sha256': 'a'*64,
                'gold_sha256': 'b'*64, 'decisions_sha256': 'c'*64}}
        report = asr_proofread.make_report({}, [], [], 0, meta, {'sha256': 'd'*64})
        self.assertNotIn('本讲回归相似度属于训练拟合', report)
        self.assertNotIn('本输入为训练集复跑', report)
        self.assertIn('不能推定新讲准确率', report)

    def test_earlier_training_uses_its_own_gold_hash(self):
        latest = {'lecture': 33, 'asr_sha256': 'a'*64,
                  'gold_sha256': 'b'*64, 'decisions_sha256': 'c'*64}
        earlier = dict(latest, lecture=32, asr_sha256='d'*64, gold_sha256='e'*64)
        report = asr_proofread.make_report({}, [], [], 0,
                {'feedback_training': latest,
                 'feedback_training_history': [earlier, latest]}, {'sha256': 'd'*64})
        self.assertIn('匹配训练真值：L32；人工稿 SHA-256：`' + 'e'*64, report)
        self.assertNotIn('匹配训练真值：L33', report)
        self.assertIn('本输入为训练集复跑', report)

class AnchoredSourceReportTests(unittest.TestCase):
    def test_anchored_source_counts_only_triggered_rules(self):
        rules = [(0, {'from':'a', 'to':'b', 'priority': 100, 'category':'test',
                       'context_anchored': True, 'source_lecture': 32}),
                 (1, {'from':'x', 'to':'y', 'priority': 100, 'category':'test',
                       'context_anchored': True, 'source_lecture': 31})]
        report = asr_proofread.make_report({0: 2}, rules, [], 1, {})
        self.assertIn('L32（2 次）', report)
        self.assertNotIn('L31（', report)
        self.assertIn('不代表新讲泛化准确率', report)
