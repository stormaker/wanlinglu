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

    def test_feedback_requires_complete_hashes(self):
        dictionary = self.valid_dictionary()
        dictionary['meta']['feedback_training'] = {'lecture': 28}
        with self.assertRaisesRegex(ValueError, 'feedback_training'):
            asr_proofread.validate_dict(dictionary)

    def test_feedback_rejects_boolean_lecture(self):
        dictionary = self.valid_dictionary()
        dictionary['meta']['feedback_training'] = {
            'lecture': True, 'asr_sha256': 'a' * 64,
            'gold_sha256': 'b' * 64, 'decisions_sha256': 'c' * 64,
        }
        with self.assertRaisesRegex(ValueError, 'feedback_training'):
            asr_proofread.validate_dict(dictionary)

    def test_feedback_report_includes_provenance_and_fit_boundary(self):
        feedback = {'lecture': 28, 'asr_sha256': 'a' * 64,
                    'gold_sha256': 'b' * 64, 'decisions_sha256': 'c' * 64}
        report = asr_proofread.make_report({}, [], [], 0, {'feedback_training': feedback})
        self.assertIn('不能推定新讲准确率', report)
        self.assertIn('b' * 64, report)
        self.assertIn('c' * 64, report)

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


class InputIdentityAuditTests(unittest.TestCase):
    def test_duplicate_transcript_from_another_lecture_is_reported(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            transcript_dir = Path(temp_dir)
            current = transcript_dir / "黄檗祖师_宛陵录_22_语音稿.md"
            duplicate = transcript_dir / "黄檗祖师_宛陵录_21_语音稿.md"
            current.write_text("同一份语音稿", encoding="utf-8")
            duplicate.write_text("同一份语音稿", encoding="utf-8")

            digest, duplicates = asr_proofread.audit_input_identity(str(current))

            self.assertEqual(len(digest), 64)
            self.assertEqual(duplicates, [str(duplicate)])

    def test_alternate_extension_of_same_lecture_is_not_a_duplicate(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            transcript_dir = Path(temp_dir)
            current = transcript_dir / "黄檗祖师_宛陵录_7_语音稿.md"
            alternate = transcript_dir / "黄檗祖师_宛陵录_7_语音稿.txt"
            current.write_text("同一讲的双格式存档", encoding="utf-8")
            alternate.write_text("同一讲的双格式存档", encoding="utf-8")

            _, duplicates = asr_proofread.audit_input_identity(str(current))

            self.assertEqual(duplicates, [])

    def test_report_records_input_digest_and_duplicate_warning(self):
        report = asr_proofread.make_report(
            {},
            [],
            [],
            6,
            {"version": "test", "date": "2026-09-04"},
            {
                "sha256": "a" * 64,
                "duplicates": ["黄檗祖师_宛陵录_21_语音稿.md"],
            },
        )

        self.assertIn("输入 SHA-256", report)
        self.assertIn("a" * 64, report)
        self.assertIn("重复讲稿预警", report)
        self.assertIn("黄檗祖师_宛陵录_21_语音稿.md", report)

    def test_report_available_rule_count_excludes_inert_rules(self):
        rules = [
            (0, {"from": "甲", "to": "乙", "priority": 80, "category": "测试"}),
            (1, {"from": "丙", "to": "丙", "priority": 80, "category": "测试"}),
            (
                2,
                {
                    "from": "丁",
                    "to": "戊",
                    "priority": 80,
                    "category": "测试",
                    "_": "仅记录",
                },
            ),
        ]
        report = asr_proofread.make_report({}, rules, [], 3)
        self.assertIn("触发规则数：0 / 1 条可用规则", report)

    def test_report_records_triggered_rule_provenance(self):
        rule = {
            "from": "万事",
            "to": "宛陵录",
            "priority": 90,
            "category": "公案专名",
            "context_anchored": True,
            "source_lecture": 22,
            "learned_version": "6.18",
        }
        _, stats, warnings, sorted_rules = asr_proofread.apply_rules("学习万事", [rule])

        report = asr_proofread.make_report(
            stats,
            sorted_rules,
            warnings,
            4,
            {"version": "6.18", "date": "2026-09-12"},
        )

        self.assertIn("来源讲次", report)
        self.assertIn("学习版本", report)
        self.assertIn("| L22 | v6.18 |", report)
        self.assertIn("上下文锚定触发：1 条 / 1 次", report)

    def test_report_escapes_markdown_table_cells(self):
        rule = {
            "from": "甲|乙`",
            "to": "丙|丁`",
            "priority": 90,
            "category": "分类|测试",
        }
        _, stats, warnings, sorted_rules = asr_proofread.apply_rules("甲|乙`", [rule])

        report = asr_proofread.make_report(stats, sorted_rules, warnings, 4)

        self.assertIn(r"分类\|测试", report)
        self.assertIn(r"甲\|乙ˋ", report)
        self.assertIn(r"丙\|丁ˋ", report)


class WarningContextTests(unittest.TestCase):
    def test_report_summarizes_unanchored_warning_risk(self):
        rules = [
            {
                "from": "升起",
                "to": "生起",
                "priority": 55,
                "category": "心性见知",
                "warning": "升起本身合法",
            },
            {
                "from": "浪花升起",
                "to": "浪花生起",
                "priority": 90,
                "category": "上下文",
                "warning": "需复核",
                "context_anchored": True,
            },
        ]
        _, stats, warnings, sorted_rules = asr_proofread.apply_rules(
            "念头升起，浪花升起。", rules
        )
        report = asr_proofread.make_report(stats, sorted_rules, warnings, 10)

        self.assertIn("高风险触发：2 条 / 2 次", report)
        self.assertIn("其中非锚定裸规则 1 条 / 1 次", report)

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

    def test_guard_rule_blocks_bare_rule_in_known_false_positive_context(self):
        rules = [
            {"from": "本性", "to": "本心", "priority": 60, "category": "心性见知",
             "warning": "需复核"},
            {"from": "真如本性空", "to": "真如本性空", "priority": 60,
             "category": "保护规则", "context_anchored": True,
             "source_lecture": 24, "learned_version": "test"},
        ]
        revised, stats, warnings, _ = asr_proofread.apply_rules(
            "真如本性空，识得本性。", rules
        )
        self.assertEqual(revised, "真如本性空，识得本心。")
        self.assertEqual(stats[0], 1)
        self.assertEqual(stats[1], 1)

    def test_report_counts_guard_rule_as_usable_and_shows_audit(self):
        rules = [
            {"from": "一层", "to": "一乘", "priority": 60, "category": "教相",
             "warning": "一层本身合法", "audit": {"help": 3, "harm": 10, "unknown": 4}},
            {"from": "多一层理解", "to": "多一层理解", "priority": 60,
             "category": "保护规则", "context_anchored": True,
             "source_lecture": 24, "learned_version": "test"},
        ]
        _, stats, warnings, sorted_rules = asr_proofread.apply_rules(
            "多一层理解，说一层教。", rules
        )
        report = asr_proofread.make_report(stats, sorted_rules, warnings, 11)
        self.assertIn("触发规则数：2 / 2 条可用规则", report)
        self.assertIn("保护规则锁定误伤语境：1 处", report)
        self.assertIn("高风险中有历史误伤记录：1 条 / 1 次", report)
        self.assertIn("⚠️ 3✓/10✗（23%）", report)

    def test_audit_field_must_hold_non_negative_counts(self):
        dictionary = {
            "meta": {"version": "test", "date": "2026-09-28", "total_entries": 1},
            "rules": [{"from": "甲", "to": "乙", "priority": 80, "category": "测试",
                       "audit": {"help": 1, "harm": -1, "unknown": 0}}],
        }
        with self.assertRaisesRegex(ValueError, "audit"):
            asr_proofread.validate_dict(dictionary)


class ReportPathTests(unittest.TestCase):
    def test_new_lecture_uses_default_report_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "黄檗祖师_宛陵录_26_语音稿.md"
            source.write_text("x", encoding="utf-8")
            self.assertEqual(
                asr_proofread.resolve_report_path(str(source), "6.21"),
                str(Path(tmp) / "黄檗祖师_宛陵录_26_语音稿_校对报告.md"),
            )

    def test_existing_delivered_report_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "黄檗祖师_宛陵录_25_语音稿.md"
            source.write_text("x", encoding="utf-8")
            (Path(tmp) / "黄檗祖师_宛陵录_25_语音稿_校对报告.md").write_text(
                "已交付", encoding="utf-8")
            self.assertEqual(
                asr_proofread.resolve_report_path(str(source), "6.21"),
                str(Path(tmp) / "黄檗祖师_宛陵录_25_语音稿_校对报告_v6.21.md"),
            )
            self.assertEqual(
                asr_proofread.resolve_report_path(str(source), "6.21", overwrite=True),
                str(Path(tmp) / "黄檗祖师_宛陵录_25_语音稿_校对报告.md"),
            )
            self.assertEqual(
                asr_proofread.resolve_report_path(str(source), "6.21", "/x/r.md"),
                "/x/r.md",
            )

    def test_cli_parses_output_and_report_options(self):
        source, output, options = asr_proofread.parse_cli(
            ["in.md", "--report-path", "r.md", "out.txt", "--overwrite-report"])
        self.assertEqual((source, output), ("in.md", "out.txt"))
        self.assertEqual(options["report_path"], "r.md")
        self.assertTrue(options["overwrite_report"])
        self.assertFalse(options["report"])

    def test_cli_rejects_unknown_option_and_missing_value(self):
        with self.assertRaisesRegex(ValueError, "未知选项"):
            asr_proofread.parse_cli(["in.md", "--reprot"])
        with self.assertRaisesRegex(ValueError, "--report-path"):
            asr_proofread.parse_cli(["in.md", "--report-path"])


class RawUnanchoredReviewTests(unittest.TestCase):
    def report(self, original, rules):
        revised, stats, warnings, ordered = asr_proofread.apply_rules(original, rules)
        return revised, asr_proofread.make_report(
            stats, ordered, warnings, len(original), input_meta={"original": original})

    def test_unwarned_bare_rule_is_listed_with_original_context(self):
        _, report = self.report("开头\n这是一件食物。", [
            {"from": "食物", "to": "实无", "priority": 70, "category": "旧规则"}])
        self.assertIn("非锚定规则原始语境复核", report)
        self.assertIn("L2:C5", report)
        self.assertIn("这是一件食物", report)
        self.assertIn("| `食物` | `实无` | 1 | 1 |", report)

    def test_raw_count_is_separate_from_effective_hits_and_guard_is_excluded(self):
        _, report = self.report("一件食物，食物。", [
            {"from": "一件食物", "to": "一件实物", "priority": 90,
             "category": "上下文", "context_anchored": True},
            {"from": "食物", "to": "实无", "priority": 70, "category": "旧规则"}])
        raw_section = report.split("## 非锚定规则原始语境复核", 1)[1]
        self.assertIn("| `食物` | `实无` | 1 | 2 |", raw_section)
        self.assertNotIn("| `一件食物` |", raw_section)
        self.assertIn("一件食物", raw_section)
        self.assertNotIn(chr(0xF0000), raw_section)

    def test_cascade_without_raw_literal_has_explicit_notice(self):
        _, report = self.report("甲", [
            {"from": "甲", "to": "乙", "priority": 90, "category": "测试"},
            {"from": "乙", "to": "丙", "priority": 70, "category": "测试"}])
        self.assertIn("| `乙` | `丙` | 1 | 0 | 原文无字面命中", report)

    def test_raw_context_is_escaped_and_truncation_is_explicit(self):
        _, report = self.report("`|自信" * 7, [
            {"from": "自信", "to": "自性", "priority": 70, "category": "测试"}])
        raw_section = report.split("## 非锚定规则原始语境复核", 1)[1]
        self.assertIn("原文共 7 处，展示前 5 处", raw_section)
        self.assertIn("ˋ\\|自信", raw_section)


class HistoricalDictionaryCliTests(unittest.TestCase):
    def test_explicit_dictionary_and_report_paths(self):
        source, output, options = asr_proofread.parse_cli(
            ["in.md", "out.txt", "--dict-path", "baseline.json", "--report-path", "audit.md"]
        )
        self.assertEqual((source, output), ("in.md", "out.txt"))
        self.assertEqual(options["dict_path"], "baseline.json")
        self.assertEqual(options["report_path"], "audit.md")

    def test_dictionary_option_cannot_consume_another_flag(self):
        with self.assertRaisesRegex(ValueError, "需要一个路径参数"):
            asr_proofread.parse_cli(["in.md", "--dict-path", "--report"])

    def test_default_dictionary_is_selected_when_option_absent(self):
        self.assertIsNone(asr_proofread.parse_cli(["in.md"])[2]["dict_path"])


if __name__ == "__main__":
    unittest.main()
