"""验证回流门禁拒绝变更的决策、纯增删和伪造目标。"""
import csv
import hashlib
import json
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '04 分析与处理'))
SPEC = importlib.util.spec_from_file_location('upgrade_v6_23', ROOT / '04 分析与处理/_upgrade_v6_23.py')
upgrade = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(upgrade)


class FeedbackGateTests(unittest.TestCase):
    def test_review_decision_hash_is_verified(self):
        def digest(path):
            relative = str(path.relative_to(ROOT))
            return 'changed' if relative.endswith('决策.tsv') else upgrade.HASHES[relative]
        with patch.object(upgrade, 'sha256_of', side_effect=digest):
            with self.assertRaisesRegex(ValueError, '审阅决策已变更'):
                upgrade.check_inputs()

    def test_same_version_manual_changes_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'dictionary.json'
            current = {'meta': {'version': '6.23'}, 'rules': ['人工修订']}
            candidate = {'meta': {'version': '6.23'}, 'rules': []}
            path.write_text(json.dumps(current))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            with patch.object(upgrade, 'DICT', path):
                with self.assertRaisesRegex(ValueError, '含后续修订'):
                    upgrade.check_live_dictionary(digest, candidate)
            self.assertEqual(json.loads(path.read_text()), current)

    def test_dictionary_changed_during_regression_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'dictionary.json'
            path.write_text(json.dumps({'meta': {'version': '6.22'}}))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            path.write_text(json.dumps({'meta': {'version': '6.24'}}))
            with patch.object(upgrade, 'DICT', path):
                with self.assertRaisesRegex(ValueError, '回归期间活动词典已变更'):
                    upgrade.check_live_dictionary(digest, {})

    def test_general_rules_are_reachable_with_full_production_dictionary(self):
        base = json.loads(upgrade.BACKUP.read_text())
        pairs = {n: upgrade.load_pair(n) for n in range(1, 28)}
        rules, _, general, _ = upgrade.build_rules(base, pairs)
        for rule in general:
            with self.subTest(source=rule['from']):
                revised, stats, _, _ = upgrade.apply_rules('新语境：' + rule['from'] + '。', rules)
                self.assertEqual(revised, '新语境：' + rule['to'] + '。')
                self.assertIn(len(rules) - len(general) + general.index(rule), stats)

    def rejected_candidate(self, raw_length, target, message):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            with (out / 'L27_整列差分.tsv').open('w') as f:
                writer = csv.DictWriter(f, fieldnames=['len_a', 'len_g', 'from_raw'], delimiter='\t')
                writer.writeheader()
                writer.writerow({'len_a': raw_length, 'len_g': 2, 'from_raw': '错字'})
            with (out / 'L27_规则学习决策.tsv').open('w') as f:
                writer = csv.DictWriter(f, fieldnames=['差分行号', '决策', 'from', 'to'], delimiter='\t')
                writer.writeheader()
                writer.writerow({'差分行号': 2, '决策': '学习', 'from': '错字', 'to': target})
            with patch.object(upgrade, 'OUT', out):
                with self.assertRaisesRegex(ValueError, message):
                    upgrade.build_rules({'rules': []}, {27: ('一段错字', '一段正字')})

    def test_pure_insert_delete_cannot_be_approved_as_learning(self):
        self.rejected_candidate(0, '正字', '禁止学习纯增删')

    def test_target_must_be_contiguous_human_text(self):
        self.rejected_candidate(2, '凭空补写', '不是人工稿连续片段')


if __name__ == '__main__':
    unittest.main()
