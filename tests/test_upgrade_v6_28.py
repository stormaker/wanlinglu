"""L31 训练源、候选审阅和词典覆盖保护回归。"""
import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '处理脚本和语料'))
sys.path.insert(0, str(ROOT / '04 分析与处理'))
SPEC = importlib.util.spec_from_file_location('upgrade_v6_28', ROOT / '04 分析与处理/_upgrade_v6_28.py')
upgrade = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(upgrade)


class L31FeedbackTests(unittest.TestCase):
    def test_inputs_are_bound(self):
        upgrade.check_inputs()
        with patch.object(upgrade, 'sha256_of', return_value='changed'):
            with self.assertRaisesRegex(ValueError, '已变更'):
                upgrade.check_inputs()

    def test_markdown_cannot_be_shadowed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for folder, stem in [('02 语音稿', '语音稿'), ('03 精校稿', '精校稿')]:
                parent = root / folder
                parent.mkdir()
                (parent / f'黄檗祖师_宛陵录_31_{stem}.md').write_text(stem)
                (parent / f'黄檗祖师_宛陵录_31_{stem}.txt').write_text('wrong')
            with patch.object(upgrade, 'ROOT', root):
                self.assertEqual(upgrade.load_training_pair(), ('语音稿', '精校稿'))

    def test_same_version_manual_edit_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'dictionary.json'
            path.write_text(json.dumps({'meta': {'version': '6.28'}, 'rules': ['manual']}))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            with patch.object(upgrade, 'DICT', path):
                with self.assertRaisesRegex(ValueError, '含后续修订'):
                    upgrade.check_live_dictionary(digest, {})
                with self.assertRaisesRegex(ValueError, '回归期间'):
                    upgrade.check_live_dictionary('changed', {})

    def test_all_approved_rules_reachable_and_targets_contiguous(self):
        base = json.loads((upgrade.BACKUP if upgrade.BACKUP.exists() else upgrade.DICT).read_text())
        rules, learned, decisions = upgrade.build_rules(base, upgrade.load_l31_pairs())
        self.assertEqual(len(learned), 192)
        self.assertEqual(decisions['排除'], 36)
        self.assertEqual(len(rules), 6751)
        self.assertEqual(rules[-1]['from'], '阎王爷')

    def test_optional_provenance_hash_is_validated(self):
        from asr_proofread import validate_dict
        dictionary = {'meta': {'total_entries': 0, 'feedback_training': {
            'lecture': 29, 'asr_sha256': 'a'*64, 'gold_sha256': 'b'*64,
            'decisions_sha256': 'c'*64, 'diff_sha256': 'invalid'}}, 'rules': []}
        with self.assertRaisesRegex(ValueError, 'diff_sha256'):
            validate_dict(dictionary)


    def test_history_covers_all_feedback_lectures(self):
        meta = json.loads(upgrade.DICT.read_text())['meta']
        self.assertEqual([item['lecture'] for item in meta['feedback_training_history'] if item['lecture'] <= 31], [29, 30, 31])
        self.assertNotIn('feedback_training_batch', meta)


if __name__ == '__main__':
    unittest.main()
