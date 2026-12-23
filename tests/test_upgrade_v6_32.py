"""L35 时间轴训练绑定和校对器输入身份校验。"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "04 分析与处理"))
import _upgrade_v6_32 as upgrade
from _align_dump import TIMED_PREFIX, clean_with_map
from _residual import normalize
from asr_proofread import audit_input_identity, load_dict


class L35FeedbackTests(unittest.TestCase):
    def test_signed_corpus_and_reviewed_rules(self):
        upgrade.check_inputs()
        asr, gold = upgrade.load_training_pair()
        dictionary = load_dict(upgrade.DICT)
        baseline = json.loads(upgrade.BACKUP.read_bytes())["rules"]
        rules, revised, counts = upgrade.build_rules(baseline, asr, gold, {})
        self.assertEqual(rules, dictionary["rules"])
        self.assertEqual(counts["学习"], len(rules) - len(baseline))
        self.assertEqual(dictionary["meta"]["feedback_training"]["lecture"], 35)
        self.assertEqual(TIMED_PREFIX.findall(asr), TIMED_PREFIX.findall(revised))
        self.assertEqual(len(TIMED_PREFIX.findall(revised)), 501)
        for phrase in ("无碍慧", "劫火烧海底，风鼓山相击", "蠲除戏论之粪", "临济义玄禅师"):
            self.assertIn(phrase, revised)

    def test_timestamp_prefix_is_removed_and_creates_hard_break(self):
        text = "[00:01:02.345 --> 00:01:03.456] 无碍慧。\n[00:01:04.567 --> 00:01:05.678] 出过虚空。"
        self.assertEqual(normalize(text), "无碍慧出过虚空")
        clean, positions, breaks = clean_with_map(text)
        self.assertEqual(clean, "无碍慧出过虚空")
        self.assertEqual(breaks, {0, 3})
        self.assertEqual(text[positions[3]], "出")

    def test_timed_duplicate_lookup_ignores_same_lecture_alias(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = [Path(directory) / name for name in (
                "黄檗祖师_宛陵录_35_语音稿_时间轴.txt",
                "黄檗祖师_宛陵录_35_语音稿.md",
                "黄檗祖师_宛陵录_34_语音稿_时间轴.txt",
            )]
            for path in paths:
                path.write_text("测试原稿", encoding="utf-8")
            self.assertEqual(audit_input_identity(paths[0])[1], [str(paths[2])])
            self.assertEqual(audit_input_identity(paths[1])[1], [str(paths[2])])

    def test_trained_time_axis_is_rejected_from_new_lecture_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.txt"
            result = subprocess.run(
                [sys.executable, str(upgrade.DICT.parent / "asr_proofread.py"),
                 str(upgrade.ASR), str(output), "--new-lecture"],
                capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("命中训练语音稿：L35", result.stderr)
            self.assertFalse(output.exists())
