import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from chatarchive.cli import main
from chatarchive.model import Conversation, Message
from chatarchive.search import Index, tokenize

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
ALL = [str(SAMPLES / n / "conversations.json") for n in ("chatgpt", "claude", "deepseek")]


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as e:  # argparse errors
            code = e.code
    return code, out.getvalue(), err.getvalue()


def conv(cid, *msgs, source="chatgpt"):
    return Conversation(source, cid, cid, "2025-01-01T00:00:00Z", [Message(r, t) for r, t in msgs])


class TokenizeTest(unittest.TestCase):
    def test_stopwords_plurals_and_accents(self):
        self.assertEqual(tokenize("How did I remove the duplicate rows?"), ["remove", "duplicate", "row"])
        self.assertEqual(tokenize("Duplicates, boxes, cities"), ["duplicate", "box", "city"])
        self.assertEqual(tokenize("Pastéis de nata in Belém"), ["pastéis", "de", "nata", "belém"])
        self.assertEqual(tokenize("class status glass analysis"), ["class", "status", "glass", "analysis"])


class IndexTest(unittest.TestCase):
    def setUp(self):
        self.index = Index([
            conv("a", ("user", "my sourdough starter is flat"), ("assistant", "keep it warmer")),
            conv("b", ("user", "plan a trip"), ("assistant", "sourdough bakeries in Lisbon"), source="claude"),
            conv("c", ("user", "unrelated question about taxes")),
        ])

    def test_ranking_rare_words_first(self):
        hits = self.index.search("flat sourdough starter")
        self.assertEqual((hits[0].conversation.id, hits[0].index), ("a", 0))
        self.assertEqual(hits[0].reply.text, "keep it warmer")
        self.assertEqual(len(hits), 2)

    def test_rare_word_outweighs_repeated_common_word(self):
        index = Index([conv("common", ("user", "apple apple banana")), conv("rare", ("user", "cherry")),
                       conv("c", ("user", "apple")), conv("d", ("user", "apple"))])
        self.assertEqual(index.search("apple cherry")[0].conversation.id, "rare")

    def test_filters_and_limits(self):
        self.assertEqual([h.conversation.id for h in self.index.search("sourdough", source="claude")], ["b"])
        self.assertEqual([h.message.role for h in self.index.search("sourdough", role="assistant")], ["assistant"])
        self.assertEqual(len(self.index.search("sourdough", k=1)), 1)
        self.assertEqual(self.index.search("nothing matches this"), [])
        self.assertEqual(self.index.search("the and of"), [])

    def test_empty_index(self):
        empty = Index([])
        self.assertEqual(len(empty), 0)
        self.assertEqual(empty.search("anything"), [])

    def test_snippet_centres_on_the_match(self):
        long = "filler " * 60 + "the duplicates are here " + "filler " * 60
        hit = Index([conv("x", ("user", long))]).search("duplicate")[0]
        snippet = hit.snippet("duplicate")
        self.assertIn("duplicates", snippet)
        self.assertTrue(snippet.startswith("...") and snippet.endswith("..."))


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.archive = str(self.dir / "archive.jsonl")
        code, out, _ = run("import", *ALL, "-o", self.archive)
        self.assertEqual(code, 0, out)

    def tearDown(self):
        self.tmp.cleanup()

    def test_import_and_stats(self):
        code, out, _ = run("stats", self.archive)
        self.assertEqual(code, 0)
        self.assertIn("conversations: 8 (chatgpt 3, claude 3, deepseek 2)", out)
        self.assertIn("messages: 21 (assistant 10, user 11)", out)
        self.assertIn("dates: 2025-02-03 to 2025-07-18", out)

    def test_search_finds_the_answer(self):
        code, out, _ = run("search", self.archive, "how did I remove duplicate rows", "-k", "1")
        self.assertEqual(code, 0)
        self.assertIn("Remove duplicate rows from a CSV", out)
        self.assertIn("reply: Normalise the email column", out)
        code, out, _ = run("search", self.archive, "zebra")
        self.assertEqual((code, out.strip()), (1, "no matches"))

    def test_bad_arguments(self):
        self.assertEqual(run("search", self.archive, "x", "-k", "0")[0], 2)
        self.assertEqual(run("search", self.archive, "x", "--role", "system")[0], 2)

    def test_export_markdown(self):
        code, out, _ = run("export", self.archive, "--markdown", str(self.dir / "md"))
        self.assertEqual(code, 0)
        files = sorted((self.dir / "md").glob("*.md"))
        self.assertEqual(len(files), 8)
        starter = next(f for f in files if "sourdough" in f.name)
        self.assertTrue(starter.name.startswith("2025-02-03_chatgpt_sourdough-starter-not-rising"))
        body = starter.read_text(encoding="utf-8")
        self.assertIn("**You** (2025-02-03T18:02:00Z)", body)
        self.assertIn("**Assistant**", body)

    def test_export_never_overwrites(self):
        twins = [conv("same-id", ("user", "first")), conv("same-id", ("user", "second"), source="chatgpt")]
        twins[1].id = "other/same-id"                     # same last 8 characters, same title and date
        path = self.dir / "twins.jsonl"
        path.write_text("".join(json.dumps(c.to_dict()) + "\n" for c in twins), encoding="utf-8")
        run("export", str(path), "--markdown", str(self.dir / "twins"))
        bodies = sorted(f.read_text(encoding="utf-8") for f in (self.dir / "twins").glob("*.md"))
        self.assertEqual(len(bodies), 2)
        self.assertIn("first", bodies[0] + bodies[1])
        self.assertIn("second", bodies[0] + bodies[1])

    def test_overlapping_exports_keep_the_fuller_copy(self):
        older = json.loads(Path(ALL[0]).read_text(encoding="utf-8"))
        older[0]["current_node"] = "s3b"                  # an earlier export, before the follow-up
        old_path = self.dir / "older.json"
        old_path.write_text(json.dumps(older), encoding="utf-8")
        merged = str(self.dir / "merged.jsonl")
        for order in ((ALL[0], str(old_path)), (str(old_path), ALL[0])):
            code, out, _ = run("import", *order, "-o", merged)
            self.assertEqual(code, 0)
            self.assertIn("merged 3 duplicates", out)
            records = [json.loads(line) for line in Path(merged).read_text(encoding="utf-8").splitlines()]
            starter = next(r for r in records if r["title"].startswith("Sourdough"))
            self.assertEqual(len(starter["messages"]), 4)

    def test_clear_errors_for_bad_input(self):
        missing = run("import", str(self.dir / "nope.json"), "-o", self.archive)
        self.assertEqual(missing[0], 2)
        self.assertIn("file not found", missing[2])

        broken = self.dir / "broken.json"
        broken.write_text("[{", encoding="utf-8")
        code, _, err = run("import", str(broken), "-o", self.archive)
        self.assertEqual(code, 2)
        self.assertIn("not valid JSON", err)

        other = self.dir / "other.json"
        other.write_text('{"hello": 1}', encoding="utf-8")
        code, _, err = run("import", str(other), "-o", self.archive)
        self.assertEqual(code, 2)
        self.assertIn("expected a JSON list", err)

        bad_archive = self.dir / "bad.jsonl"
        bad_archive.write_text("not json\n", encoding="utf-8")
        code, _, _ = run("stats", str(bad_archive))
        self.assertIn("line 1", str(code))


if __name__ == "__main__":
    unittest.main()
