import importlib.util
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "处理脚本和语料" / "asr_proofread.py"
SPEC = importlib.util.spec_from_file_location("asr_proofread", SCRIPT)
asr_proofread = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(asr_proofread)


class DictionaryValidationTests(unittest.TestCase):
    def valid_dictionary(self):
        return {
            "meta": {"version": "test", "date": "2026-07-20", "total_entries": 1},
            "rules": [
                {"from": "自信", "to": "自性", "priority": 70, "category": "心性见知"}
            ],
        }

    def test_valid_dictionary_is_accepted(self):
        asr_proofread.validate_dict(self.valid_dictionary())

    def test_total_entries_must_match_rules(self):
        dictionary = self.valid_dictionary()
        dictionary["meta"]["total_entries"] = 2
        with self.assertRaisesRegex(ValueError, "词典条数不一致"):
            asr_proofread.validate_dict(dictionary)

    def test_rule_must_have_required_fields(self):
        dictionary = self.valid_dictionary()
        del dictionary["rules"][0]["category"]
        with self.assertRaisesRegex(ValueError, "缺少字段"):
            asr_proofread.validate_dict(dictionary)

    def test_duplicate_rule_source_is_rejected(self):
        dictionary = self.valid_dictionary()
        dictionary["rules"].append(
            {"from": "自信", "to": "自心", "priority": 60, "category": "心性见知"}
        )
        dictionary["meta"]["total_entries"] = 2
        with self.assertRaisesRegex(ValueError, "重复 from"):
            asr_proofread.validate_dict(dictionary)

    def test_empty_target_is_rejected_for_active_rule(self):
        dictionary = self.valid_dictionary()
        dictionary["rules"][0]["to"] = ""
        with self.assertRaisesRegex(ValueError, "to 为空"):
            asr_proofread.validate_dict(dictionary)

    def test_empty_target_is_allowed_for_record_only_rule(self):
        dictionary = self.valid_dictionary()
        dictionary["rules"][0]["to"] = ""
        dictionary["rules"][0]["_"] = "仅记录"
        asr_proofread.validate_dict(dictionary)

    def test_empty_target_is_allowed_when_warning_requires_review(self):
        dictionary = self.valid_dictionary()
        dictionary["rules"][0]["to"] = ""
        dictionary["rules"][0]["warning"] = "仅用于删除确认的 ASR 重复"
        asr_proofread.validate_dict(dictionary)

    def test_context_anchored_must_be_boolean(self):
        dictionary = self.valid_dictionary()
        dictionary["rules"][0]["context_anchored"] = "yes"
        with self.assertRaisesRegex(ValueError, "context_anchored 必须是布尔值"):
            asr_proofread.validate_dict(dictionary)

    def test_source_lecture_must_be_positive_integer(self):
        dictionary = self.valid_dictionary()
        dictionary["rules"][0]["source_lecture"] = "19"
        with self.assertRaisesRegex(ValueError, "source_lecture 必须是正整数"):
            asr_proofread.validate_dict(dictionary)

    def test_learned_version_must_be_nonempty_string(self):
        dictionary = self.valid_dictionary()
        dictionary["rules"][0]["learned_version"] = ""
        with self.assertRaisesRegex(ValueError, "learned_version 必须是非空字符串"):
            asr_proofread.validate_dict(dictionary)

    def test_rule_provenance_is_accepted(self):
        dictionary = self.valid_dictionary()
        dictionary["rules"][0]["source_lecture"] = 19
        dictionary["rules"][0]["learned_version"] = "6.15"
        asr_proofread.validate_dict(dictionary)

    def test_rule_provenance_must_be_complete(self):
        dictionary = self.valid_dictionary()
        dictionary["rules"][0]["source_lecture"] = 20
        with self.assertRaisesRegex(ValueError, "来源元数据必须同时包含"):
            asr_proofread.validate_dict(dictionary)

    def test_context_anchored_rule_requires_provenance(self):
        dictionary = self.valid_dictionary()
        dictionary["rules"][0]["context_anchored"] = True
        with self.assertRaisesRegex(ValueError, "上下文锚定规则缺少来源元数据"):
            asr_proofread.validate_dict(dictionary)


class RuleOrderingTests(unittest.TestCase):
    def test_context_anchored_rule_wins_at_same_priority(self):
        rules = [
            {"from": "王博", "to": "王某", "priority": 90, "category": "旧规则"},
            {
                "from": "见到王博祖师",
                "to": "见到黄檗祖师",
                "priority": 90,
                "category": "公案专名",
                "context_anchored": True,
            },
        ]
        revised, stats, _, _ = asr_proofread.apply_rules("他见到王博祖师。", rules)
        self.assertEqual(revised, "他见到黄檗祖师。")
        self.assertEqual(sum(stats.values()), 1)

    def test_unmarked_same_priority_rules_keep_dictionary_order(self):
        rules = [
            {"from": "王博", "to": "王某", "priority": 90, "category": "旧规则"},
            {"from": "见到王博祖师", "to": "见到黄檗祖师", "priority": 90, "category": "旧规则"},
        ]
        revised, _, _, _ = asr_proofread.apply_rules("他见到王博祖师。", rules)
        self.assertEqual(revised, "他见到王某祖师。")

    def test_context_anchored_output_is_not_rewritten_by_lower_priority_rule(self):
        rules = [
            {
                "from": "王博一听到这个话",
                "to": "黄檗一听到这个话",
                "priority": 90,
                "category": "上下文",
                "context_anchored": True,
            },
            {"from": "这个话", "to": "此法", "priority": 30, "category": "旧规则"},
        ]
        revised, stats, _, _ = asr_proofread.apply_rules("王博一听到这个话。", rules)
        self.assertEqual(revised, "黄檗一听到这个话。")
        self.assertEqual(sum(stats.values()), 1)


class InputPathResolutionTests(unittest.TestCase):
    def test_missing_txt_falls_back_to_existing_md(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            md_path = Path(temp_dir) / "lecture.md"
            md_path.write_text("语音稿", encoding="utf-8")
            resolved, used_fallback = asr_proofread.resolve_input_path(
                str(md_path.with_suffix(".txt"))
            )
            self.assertEqual(resolved, str(md_path))
            self.assertTrue(used_fallback)

    def test_existing_path_is_not_rewritten(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            txt_path = Path(temp_dir) / "lecture.txt"
            txt_path.write_text("语音稿", encoding="utf-8")
            resolved, used_fallback = asr_proofread.resolve_input_path(str(txt_path))
            self.assertEqual(resolved, str(txt_path))
            self.assertFalse(used_fallback)


class WarningContextTests(unittest.TestCase):
    def test_occurrence_contexts_include_line_and_column(self):
        contexts = asr_proofread.find_occurrence_contexts(
            "第一行\n这里是自信。\n再次自信。", "自信"
        )
        self.assertEqual([(line, column) for line, column, _ in contexts], [(2, 4), (3, 3)])

    def test_warning_report_contains_review_context(self):
        rule = {
            "from": "自信",
            "to": "自性",
            "priority": 70,
            "category": "心性见知",
            "warning": "需按语境复核",
        }
        _, stats, warnings, sorted_rules = asr_proofread.apply_rules(
            "开头\n这里是自信。", [rule]
        )
        report = asr_proofread.make_report(
            stats, sorted_rules, warnings, 10, {"version": "test", "date": "2026-08-01"}
        )
        self.assertIn("位置与上下文", report)
        self.assertIn("L2:C4", report)
        self.assertIn("这里是自信", report)

    def test_warning_context_restores_protected_output(self):
        rules = [
            {
                "from": "王博一听到这个话",
                "to": "黄檗一听到这个话",
                "priority": 90,
                "category": "上下文",
                "context_anchored": True,
            },
            {
                "from": "自信",
                "to": "自性",
                "priority": 60,
                "category": "心性见知",
                "warning": "需按语境复核",
            },
        ]
        _, stats, warnings, sorted_rules = asr_proofread.apply_rules(
            "王博一听到这个话，自信。", rules
        )
        report = asr_proofread.make_report(
            stats, sorted_rules, warnings, 13, {"version": "test", "date": "2026-08-29"}
        )
        self.assertIn("黄檗一听到这个话", report)
        self.assertNotIn(chr(0xF0000), report)


if __name__ == "__main__":
    unittest.main()
