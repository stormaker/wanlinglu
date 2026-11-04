"""L29、L30 重训的输入绑定、撤回范围与词典覆盖保护回归。"""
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
SPEC = importlib.util.spec_from_file_location('upgrade_v6_27', ROOT / '04 分析与处理/_upgrade_v6_27.py')
upgrade = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(upgrade)
import _prepare_v6_27_decisions as prepare


class L29L30RetrainTests(unittest.TestCase):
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
                (parent / f'黄檗祖师_宛陵录_30_{stem}.md').write_text(stem)
                (parent / f'黄檗祖师_宛陵录_30_{stem}.txt').write_text('wrong')
            self.assertEqual(prepare.load_training_pair(30, root), ('语音稿', '精校稿'))

    def test_same_version_manual_edit_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'dictionary.json'
            path.write_text(json.dumps({'meta': {'version': '6.27'}, 'rules': ['manual']}))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            with patch.object(upgrade, 'DICT', path):
                with self.assertRaisesRegex(ValueError, '含后续修订'):
                    upgrade.check_live_dictionary(digest, {})
                with self.assertRaisesRegex(ValueError, '回归期间'):
                    upgrade.check_live_dictionary('changed', {})

    def test_rebuild_from_v6_24_reachable_and_contiguous(self):
        base = json.loads(upgrade.BASELINE.read_text())
        rules, learned, decisions = upgrade.build_rules(base, prepare.load_pairs())
        self.assertEqual(len(learned[29]), 218)
        self.assertEqual(len(learned[30]), 192)
        self.assertEqual(decisions[29]['排除'], 73)
        self.assertEqual(decisions[30]['排除'], 67)
        self.assertEqual(len(rules), 6558)

    def test_only_old_l29_l30_rules_retired(self):
        base = json.loads(upgrade.BASELINE.read_text())['rules']
        live = json.loads(upgrade.DICT.read_text())
        if live['meta']['version'] != '6.27':
            live = json.loads(upgrade.DICT.with_suffix('.v6.27.bak.json').read_text())
        self.assertEqual(live['meta']['version'], '6.27')
        self.assertEqual(live['rules'][:len(base)], base)
        self.assertFalse(any(rule.get('learned_version') in {'6.25', '6.26'} for rule in live['rules']))
        self.assertEqual([item['lecture'] for item in live['meta']['feedback_training_batch']], [29, 30])


if __name__ == '__main__':
    unittest.main()
