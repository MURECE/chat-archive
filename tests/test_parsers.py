import copy
import json
import unittest
from pathlib import Path

from chatarchive.model import iso_from_epoch, iso_from_string
from chatarchive.parsers import (UnknownFormat, detect, load_file, parse_chatgpt, parse_claude,
                                 parse_deepseek)

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def sample(name):
    return json.loads((SAMPLES / name / "conversations.json").read_text(encoding="utf-8"))


def texts(conv):
    return [m.text for m in conv.messages]


class DetectTest(unittest.TestCase):
    def test_each_sample_is_recognised(self):
        for name in ("chatgpt", "claude", "deepseek"):
            self.assertEqual(detect(sample(name)), name)

    def test_rejects_other_json(self):
        for bad in ({"conversations": []}, [1, 2, 3], [{"foo": "bar"}], "text"):
            with self.assertRaises(UnknownFormat):
                detect(bad)


class ChatGPTTest(unittest.TestCase):
    def setUp(self):
        self.convs = parse_chatgpt(sample("chatgpt"))
        self.starter, self.csv, self.lisbon = self.convs

    def test_keeps_only_the_branch_on_screen(self):
        joined = "\n".join(texts(self.starter))
        self.assertIn("6 days old", joined)               # the edited question
        self.assertNotIn("my starter is flat", joined)    # the question before the edit
        self.assertNotIn("how you feed it", joined)       # the reply to that old question

    def test_drops_hidden_system_reasoning_and_tools(self):
        roles = {m.role for c in self.convs for m in c.messages}
        self.assertEqual(roles, {"user", "assistant"})
        joined = "\n".join(t for c in self.convs for t in texts(c))
        self.assertNotIn("slows the yeast", joined)       # hidden "thoughts"
        self.assertNotIn("print(len(df))", joined)        # code sent to the python tool
        self.assertNotIn("1204", joined)                  # tool output
        self.assertNotIn("learning to bake", joined)      # text sent to the memory tool

    def test_order_roles_and_times(self):
        self.assertEqual([m.role for m in self.starter.messages], ["user", "assistant", "user", "assistant"])
        self.assertEqual(self.starter.messages[0].created_at, "2025-02-03T18:02:00Z")
        self.assertEqual(self.starter.created_at, "2025-02-03T18:00:00Z")

    def test_image_becomes_a_placeholder(self):
        self.assertTrue(self.csv.messages[0].text.startswith("[image]\n\n"))

    def test_missing_current_node_falls_back_to_latest_leaf(self):
        data = sample("chatgpt")
        del data[0]["current_node"]
        conv = parse_chatgpt(data)[0]
        self.assertIn("float test", conv.messages[-1].text)
        self.assertNotIn("how you feed it", "\n".join(texts(conv)))

    def test_parent_loop_does_not_hang(self):
        data = sample("chatgpt")
        data[2]["mapping"]["l1"]["parent"] = "l2"         # l1 -> l2 -> l1 -> ...
        conv = parse_chatgpt(data)[2]
        self.assertEqual(len(conv.messages), 2)

    def test_survives_broken_entries(self):
        data = sample("chatgpt") + [None, "x", {"title": None, "mapping": None}, {}]
        data[0]["mapping"]["s1b"]["message"]["content"] = None
        data[1]["mapping"]["c4"]["message"]["create_time"] = "not a time"
        convs = parse_chatgpt(data)
        self.assertEqual(len(convs), 5)
        self.assertEqual(convs[3].title, "(untitled)")
        self.assertEqual(convs[3].messages, [])
        self.assertNotIn("6 days old", "\n".join(texts(convs[0])))
        self.assertIsNone(convs[1].messages[-1].created_at)


class ClaudeTest(unittest.TestCase):
    def setUp(self):
        self.resume, self.budget, self.packing, self.empty = parse_claude(sample("claude"))

    def test_roles_are_mapped(self):
        self.assertEqual([m.role for m in self.resume.messages], ["user", "assistant"])

    def test_text_blocks_only(self):
        answer = self.budget.messages[1].text
        self.assertIn("SUMIFS", answer)
        self.assertIn("EOMONTH", answer)
        self.assertNotIn("check_formula", answer)         # tool_use input
        self.assertNotIn("ok", answer.split())            # tool_result

    def test_flat_text_fallback(self):
        self.assertEqual(self.budget.messages[2].text, "Thanks, that worked for groceries and rent.")

    def test_times_and_empty_conversation(self):
        self.assertEqual(self.resume.created_at, "2025-04-14T08:30:05Z")
        self.assertEqual(self.empty.messages, [])
        self.assertEqual(self.empty.title, "(untitled)")


class DeepSeekTest(unittest.TestCase):
    def test_newest_regeneration_is_kept(self):
        tomato = parse_deepseek(sample("deepseek"))[0]
        joined = "\n".join(texts(tomato))
        self.assertIn("nitrogen shortage", joined)
        self.assertNotIn("might be a fungus", joined)
        self.assertEqual([m.role for m in tomato.messages], ["user", "assistant", "user", "assistant"])

    def test_reasoning_only_on_request(self):
        plain = parse_deepseek(sample("deepseek"))[0]
        self.assertNotIn("reasoning", {m.role for m in plain.messages})
        full = parse_deepseek(sample("deepseek"), include_reasoning=True)[0]
        self.assertEqual([m.role for m in full.messages][:3], ["user", "reasoning", "assistant"])

    def test_search_fragment_dropped_and_time_converted_to_utc(self):
        bm25 = parse_deepseek(sample("deepseek"))[1]
        self.assertEqual([m.role for m in bm25.messages], ["user", "assistant"])
        self.assertEqual(bm25.created_at, "2025-07-18T18:30:00Z")   # 02:30 at UTC+8

    def test_no_root_key(self):
        data = copy.deepcopy(sample("deepseek"))
        mapping = data[1]["mapping"]
        mapping["start"] = mapping.pop("root")
        mapping["start"]["id"] = "start"
        mapping["1"]["parent"] = "start"
        self.assertEqual(len(parse_deepseek(data)[1].messages), 2)


class TimeTest(unittest.TestCase):
    def test_epoch(self):
        self.assertEqual(iso_from_epoch(0), "1970-01-01T00:00:00Z")
        self.assertEqual(iso_from_epoch("1738605600"), "2025-02-03T18:00:00Z")
        for bad in (None, True, "soon", float("nan"), 1e20):
            self.assertIsNone(iso_from_epoch(bad))

    def test_string(self):
        self.assertEqual(iso_from_string("2025-03-30T10:59:14.540000+08:00"), "2025-03-30T02:59:14Z")
        self.assertEqual(iso_from_string("2025-09-08T10:20:08.617911Z"), "2025-09-08T10:20:08Z")
        self.assertEqual(iso_from_string("2025-09-08T10:20:08"), "2025-09-08T10:20:08Z")
        for bad in (None, "", "yesterday", 12):
            self.assertIsNone(iso_from_string(bad))


class LoadFileTest(unittest.TestCase):
    def test_byte_order_mark_and_empty_list(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "conversations.json"
            path.write_bytes(b"\xef\xbb\xbf" + (SAMPLES / "claude" / "conversations.json").read_bytes())
            fmt, convs = load_file(path)
            self.assertEqual((fmt, len(convs)), ("claude", 4))
            path.write_text("[]", encoding="utf-8")
            self.assertEqual(load_file(path), ("empty", []))

    def test_forced_format(self):
        fmt, convs = load_file(SAMPLES / "deepseek" / "conversations.json", fmt="deepseek")
        self.assertEqual((fmt, len(convs)), ("deepseek", 2))
        with self.assertRaises(UnknownFormat):
            load_file(SAMPLES / "deepseek" / "conversations.json", fmt="gemini")


if __name__ == "__main__":
    unittest.main()
