"""Writes the three made-up sample exports in samples/. Every person, chat and id here is fictional.

The files copy the structure of the real ChatGPT, Claude and DeepSeek exports, including
the parts an importer must leave out: hidden system messages, edited-away branches,
hidden reasoning, tool calls and their output, and regenerated replies.

Run: python samples/make_samples.py
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
UTC = timezone.utc
CST = timezone(timedelta(hours=8))  # DeepSeek writes its times in UTC+8


def fake_uuid(n: int) -> str:
    return f"00000000-0000-4000-8000-{n:012d}"


def epoch(y, mo, d, h, mi, s=0) -> float:
    return datetime(y, mo, d, h, mi, s, tzinfo=UTC).timestamp()


def write(name: str, data) -> None:
    path = HERE / name / "conversations.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {path.relative_to(HERE.parent)}")


# ------------------------------------------------------------------ ChatGPT

def gpt_conversation(n, title, nodes, current):
    """nodes: list of (node_id, parent_id, role, content, extra_message_fields, time)."""
    mapping = {"client-created-root": {"id": "client-created-root", "message": None,
                                       "parent": None, "children": []}}
    for node_id, parent, role, content, extra, t in nodes:
        msg = {"id": node_id, "author": {"role": role, "name": None, "metadata": {}},
               "create_time": t, "update_time": None, "content": content, "status": "finished_successfully",
               "end_turn": True, "weight": 1.0, "metadata": {}, "recipient": "all", "channel": None}
        msg.update(extra)
        mapping[node_id] = {"id": node_id, "message": msg, "parent": parent, "children": []}
        mapping[parent]["children"].append(node_id)
    times = [t for *_, t in nodes]
    return {"title": title, "create_time": times[0], "update_time": times[-1], "mapping": mapping,
            "moderation_results": [], "current_node": current, "plugin_ids": None,
            "conversation_id": fake_uuid(n), "id": fake_uuid(n), "is_archived": False}


def text(*parts):
    return {"content_type": "text", "parts": list(parts)}


def chatgpt():
    hidden = {"metadata": {"is_visually_hidden_from_conversation": True}}
    starter = gpt_conversation(101, "Sourdough starter not rising", [
        ("s0", "client-created-root", "system", text(""), hidden, epoch(2025, 2, 3, 18, 0)),
        # The first question was edited; only the edited branch (s1b) is on screen.
        ("s1a", "s0", "user", text("my starter is flat, help"), {}, epoch(2025, 2, 3, 18, 1)),
        ("s2a", "s1a", "assistant", text("Could you tell me more about how you feed it?"), {}, epoch(2025, 2, 3, 18, 1, 20)),
        ("s1b", "s0", "user", text(
            "My sourdough starter is 6 days old and still isn't rising. I feed it 50 g whole wheat "
            "flour and 50 g water once a day. The kitchen is cold, about 17 C."), {}, epoch(2025, 2, 3, 18, 2)),
        ("s2b", "s1b", "assistant", {"content_type": "thoughts", "thoughts": [
            {"summary": "Consider temperature", "content": "17 C slows the yeast..."}]}, {}, epoch(2025, 2, 3, 18, 2, 10)),
        ("s3b", "s2b", "assistant", text(
            "At 17 C a young starter is slow, so this is normal. Three changes help most: keep it somewhere "
            "warmer (24 to 26 C, for example in the oven with only the light on), feed it twice a day, and "
            "discard all but 50 g before each feeding. Expect a clear rise within 3 to 5 days."), {}, epoch(2025, 2, 3, 18, 2, 30)),
        ("s4b", "s3b", "user", text("Oven light trick worked, it doubled in 6 hours! When can I bake?"), {}, epoch(2025, 2, 6, 9, 15)),
        # A memory update: plain text, but sent to the "bio" tool, not shown as a reply.
        ("s4m", "s4b", "assistant", text("Is learning to bake sourdough at home."),
         {"recipient": "bio"}, epoch(2025, 2, 6, 9, 15, 20)),
        ("s5b", "s4m", "assistant", text(
            "Bake once it doubles reliably within 4 to 8 hours of feeding, two or three feedings in a row. "
            "Do the float test if you want a quick check: a spoonful that floats in water is ready."), {}, epoch(2025, 2, 6, 9, 15, 40)),
    ], current="s5b")

    csv = gpt_conversation(102, "Remove duplicate rows from a CSV", [
        ("c1", "client-created-root", "user", {"content_type": "multimodal_text", "parts": [
            {"content_type": "image_asset_pointer", "asset_pointer": "file-service://file-sample01",
             "width": 800, "height": 300},
            "Here is a screenshot of my customers.csv. Some customers appear twice with different "
            "capitalisation in the email column. How do I remove the duplicate rows in Python?"]},
         {}, epoch(2025, 3, 11, 14, 30)),
        ("c2", "c1", "assistant", {"content_type": "code", "language": "python",
                                   "text": "import pandas as pd\ndf = pd.read_csv('customers.csv')\nprint(len(df))"},
         {"recipient": "python"}, epoch(2025, 3, 11, 14, 30, 15)),
        ("c3", "c2", "tool", {"content_type": "execution_output", "text": "1204"},
         {"author": {"role": "tool", "name": "python", "metadata": {}}}, epoch(2025, 3, 11, 14, 30, 20)),
        ("c4", "c3", "assistant", text(
            "Normalise the email column first, then drop duplicates on it:\n\n"
            "```python\nimport pandas as pd\n\ndf = pd.read_csv('customers.csv')\n"
            "df['email'] = df['email'].str.strip().str.lower()\n"
            "df = df.drop_duplicates(subset='email', keep='first')\n"
            "df.to_csv('customers_clean.csv', index=False)\n```\n\n"
            "keep='first' keeps the earliest row for each customer."), {}, epoch(2025, 3, 11, 14, 31)),
    ], current="c4")

    lisbon = gpt_conversation(103, "3 days in Lisbon", [
        ("l1", "client-created-root", "user", text(
            "Plan 3 days in Lisbon in late March for someone who likes food markets and walking, not museums."),
         {}, epoch(2025, 3, 2, 20, 0)),
        ("l2", "l1", "assistant", text(
            "Day 1: Alfama on foot, the Miradouro de Santa Luzia viewpoint, dinner in a small tasca. "
            "Day 2: Time Out Market for lunch, then walk the river to Belém and try the pastéis de nata. "
            "Day 3: day trip to Sintra by train from Rossio. Late March is mild, about 18 C, with some rain, "
            "so bring a light waterproof jacket and shoes with grip for the steep cobbled streets."),
         {}, epoch(2025, 3, 2, 20, 0, 45)),
    ], current="l2")
    return [starter, csv, lisbon]


# ------------------------------------------------------------------ Claude

def claude_message(n, sender, when, content, flat=None):
    stamp = when.isoformat().replace("+00:00", "Z")
    return {"uuid": fake_uuid(n), "text": flat if flat is not None else "", "content": content,
            "sender": sender, "created_at": stamp, "updated_at": stamp, "attachments": [], "files": []}


def block(t):
    return {"type": "text", "text": t, "start_timestamp": None, "stop_timestamp": None,
            "flags": None, "citations": []}


def claude_conversation(n, name, start, messages):
    stamp = start.isoformat().replace("+00:00", "Z")
    return {"uuid": fake_uuid(n), "name": name, "summary": "", "created_at": stamp, "updated_at": stamp,
            "account": {"uuid": fake_uuid(999)}, "chat_messages": messages}


def claude():
    t = datetime(2025, 4, 14, 8, 30, 5, 123456, tzinfo=UTC)
    resume = claude_conversation(201, "Stronger resume bullets", t, [
        claude_message(1, "human", t, [block(
            "Make this resume bullet stronger: 'Responsible for cleaning data for the sales team.'")]),
        claude_message(2, "assistant", t + timedelta(seconds=20), [block(
            "Lead with the result and a number: 'Cleaned and de-duplicated 40,000 sales records each month, "
            "cutting report preparation time from two days to three hours.' Use your real figures.")]),
    ])
    t2 = datetime(2025, 5, 1, 19, 45, 0, tzinfo=UTC)
    budget = claude_conversation(202, "Monthly budget spreadsheet", t2, [
        claude_message(3, "human", t2, [block(
            "In Google Sheets, how do I total each spending category for the current month only?")]),
        claude_message(4, "assistant", t2 + timedelta(seconds=30), [
            {"type": "token_budget"},
            block("Use SUMIFS with a date range. With dates in column A, categories in B and amounts in C:"),
            {"type": "tool_use", "name": "repl", "input": {"code": "check_formula()"}},
            {"type": "tool_result", "name": "repl", "content": [{"type": "text", "text": "ok"}]},
            block("=SUMIFS(C:C, B:B, \"Groceries\", A:A, \">=\"&EOMONTH(TODAY(),-1)+1, A:A, \"<=\"&EOMONTH(TODAY(),0))\n\n"
                  "Put the category names in a column and point the formula at that cell instead of \"Groceries\"."),
        ]),
        # Older exports can carry only the flat text field.
        claude_message(5, "human", t2 + timedelta(minutes=3), [], flat="Thanks, that worked for groceries and rent."),
    ])
    t3 = datetime(2025, 3, 20, 7, 10, 0, tzinfo=UTC)
    packing = claude_conversation(203, "Packing list for Lisbon", t3, [
        claude_message(6, "human", t3, [block("Carry-on packing list for 3 days in Lisbon in late March?")]),
        claude_message(7, "assistant", t3 + timedelta(seconds=25), [block(
            "Light waterproof jacket, one warm layer, walking shoes with good grip for the cobbled hills, "
            "a compact umbrella, a European plug adapter (type F), and a small bag for market shopping.")]),
    ])
    empty = claude_conversation(204, "", datetime(2025, 5, 2, 10, 0, tzinfo=UTC), [])
    return [resume, budget, packing, empty]


# ------------------------------------------------------------------ DeepSeek

def ds_time(*args) -> str:
    return datetime(*args, tzinfo=CST).isoformat(timespec="microseconds")


def ds_node(node_id, parent, children, fragments=None, when=None):
    msg = None if fragments is None else {"files": [], "model": "deepseek-chat", "inserted_at": when,
                                          "fragments": fragments}
    return {"id": node_id, "parent": parent, "children": children, "message": msg}


def deepseek():
    tomato = {"id": fake_uuid(301), "title": "Yellow leaves on tomato plant",
              "inserted_at": ds_time(2025, 6, 8, 21, 4, 0), "updated_at": ds_time(2025, 6, 8, 21, 9, 0),
              "mapping": {
                  "root": ds_node("root", None, ["1"]),
                  "1": ds_node("1", "root", ["2", "3"], [{"type": "REQUEST", "content":
                      "The lower leaves on my tomato plant are turning yellow. It's in a pot on the balcony."}],
                      ds_time(2025, 6, 8, 21, 4, 0)),
                  # Two answers: the user regenerated, and the app shows the newer one (3).
                  "2": ds_node("2", "1", [], [{"type": "RESPONSE", "content": "It might be a fungus."}],
                               ds_time(2025, 6, 8, 21, 4, 20)),
                  "3": ds_node("3", "1", ["4"], [
                      {"type": "THINK", "content": "Lower leaves first, in a pot: likely nitrogen or watering."},
                      {"type": "RESPONSE", "content":
                          "Yellowing that starts at the bottom of a potted tomato is usually a nitrogen shortage "
                          "or uneven watering. Water deeply when the top 2 to 3 cm of soil is dry, feed a tomato "
                          "fertiliser every two weeks, and remove the yellow leaves."}],
                      ds_time(2025, 6, 8, 21, 5, 0)),
                  "4": ds_node("4", "3", ["5"], [{"type": "REQUEST", "content": "Should I move it out of the afternoon sun?"}],
                               ds_time(2025, 6, 8, 21, 8, 0)),
                  "5": ds_node("5", "4", [], [{"type": "RESPONSE", "content":
                      "No. Tomatoes want 6 to 8 hours of sun. Just water it more often in heat waves."}],
                      ds_time(2025, 6, 8, 21, 8, 30)),
              }}
    bm25 = {"id": fake_uuid(302), "title": "BM25 explained simply",
            "inserted_at": ds_time(2025, 7, 19, 2, 30, 0), "updated_at": ds_time(2025, 7, 19, 2, 31, 0),
            "mapping": {
                "root": ds_node("root", None, ["1"]),
                "1": ds_node("1", "root", ["2"], [{"type": "REQUEST", "content":
                    "Explain BM25 search ranking like I'm new to it."}], ds_time(2025, 7, 19, 2, 30, 0)),
                "2": ds_node("2", "1", [], [
                    {"type": "SEARCH", "content": "", "results": [{"url": "https://example.com/bm25", "title": "BM25"}]},
                    {"type": "RESPONSE", "content":
                        "BM25 scores how well a document matches your words. A word counts more when it is rare "
                        "across all documents, more when it appears several times in this document (with "
                        "diminishing returns), and less when the document is very long."}],
                    ds_time(2025, 7, 19, 2, 30, 40)),
            }}
    return [tomato, bm25]


if __name__ == "__main__":
    write("chatgpt", chatgpt())
    write("claude", claude())
    write("deepseek", deepseek())
