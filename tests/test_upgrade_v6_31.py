"""L34 人工反馈绑定、既有误伤以及 L35 首跑输入检查。"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '04 分析与处理'))
import _upgrade_v6_31 as upgrade
from asr_proofread import apply_rules, load_dict, matching_feedback


class L34FeedbackTests(unittest.TestCase):
    def test_signed_inputs_and_explicit_markdown_source(self):
        upgrade.check_inputs()
        with tempfile.TemporaryDirectory() as directory:
            asr = Path(directory) / upgrade.ASR.name
            gold = Path(directory) / upgrade.GOLD.name
            asr.write_text('语音原文', encoding='utf-8')
            gold.write_text('人工精校', encoding='utf-8')
            asr.with_suffix('.txt').write_text('旧副本', encoding='utf-8')
            gold.with_suffix('.txt').write_text('旧副本', encoding='utf-8')
            with patch.object(upgrade, 'ASR', asr), patch.object(upgrade, 'GOLD', gold):
                self.assertEqual(upgrade.load_training_pair(), ('语音原文', '人工精校'))

    def test_context_repairs_protect_distinct_meanings(self):
        dictionary = load_dict(upgrade.DICT)
        revised = apply_rules(upgrade.load_training_pair()[0], dictionary['rules'])[0]
        for excerpt in ('还有舍利否？请将出来看', '皆如舍利弗',
                        '父亲传家产给儿子', '无人受法', '众生相、寿者相了'):
            self.assertIn(excerpt, revised)
        for misrepair in ('舍利弗请假', '佛心揣家产', '受筏', '寿者相收下'):
            self.assertNotIn(misrepair, revised)
        meta = dictionary['meta']
        self.assertEqual(meta['feedback_training']['lecture'], 34)
        self.assertEqual({entry['lecture']
                          for entry in matching_feedback(meta, upgrade.HASHES[upgrade.ASR])}, {34})


class NewLectureCliTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.source = root / '黄檗祖师_宛陵录_35_语音稿.md'
        self.prior = root / '黄檗祖师_宛陵录_33_语音稿.md'
        self.output = root / 'output.txt'
        self.report = root / 'report.md'

    def run_cli(self, *flags):
        return subprocess.run([
            sys.executable, str(upgrade.DICT.parent / 'asr_proofread.py'),
            str(self.source), str(self.output), '--report-path', str(self.report), *flags,
        ], capture_output=True, text=True)

    def assert_no_artifacts(self):
        self.assertFalse(self.output.exists())
        self.assertFalse(self.report.exists())

    def test_new_lecture_requires_requested_path_while_legacy_falls_back(self):
        self.source.with_suffix('.txt').write_text('这是兼容入口用的校对样例。', encoding='utf-8')
        self.assertNotEqual(self.run_cli('--new-lecture').returncode, 0)
        self.assert_no_artifacts()
        self.assertEqual(self.run_cli().returncode, 0)
        self.assertTrue(self.output.is_file())

    def test_renamed_training_input_is_rejected_even_in_isolation(self):
        shutil.copyfile(upgrade.ASR, self.source)
        result = self.run_cli('--new-lecture')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('命中训练语音稿：L34', result.stderr)
        self.assert_no_artifacts()

    def test_other_lecture_duplicate_is_rejected(self):
        self.source.write_text('这是跨讲输入身份检测的样例。', encoding='utf-8')
        shutil.copyfile(self.source, self.prior)
        result = self.run_cli('--new-lecture')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('同文语音稿', result.stderr)
        self.assert_no_artifacts()

    def test_new_input_produces_auto_text_and_review_report(self):
        self.source.write_text('这里是一段新输入。', encoding='utf-8')
        result = self.run_cli('--new-lecture')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.output.is_file())
        report = self.report.read_text(encoding='utf-8')
        self.assertIn('需独立原典与听音核对', report)
        self.assertNotIn('匹配训练真值', report)
