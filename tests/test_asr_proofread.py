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


if __name__ == "__main__":
    unittest.main()
