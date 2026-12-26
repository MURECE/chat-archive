# chat-archive

Turn your ChatGPT, Claude and DeepSeek chat exports into one clean archive you can search, then save every conversation as a readable Markdown file.

- **Import:** reads each service's `conversations.json` export, detects which service it came from, and keeps only what you saw on screen.
- **Ask your chats:** keyword search across all three services at once. When the match is your question, it shows the answer you got.
- **Export:** one Markdown file per conversation, named by date, service and title.

It runs offline, sends nothing anywhere, and needs only Python 3.10 or newer: no packages to install.

## Quick start

```
python -m chatarchive import chatgpt/conversations.json claude/conversations.json deepseek/conversations.json -o out/archive.jsonl
python -m chatarchive search out/archive.jsonl "how did I fix the duplicate customers"
python -m chatarchive export out/archive.jsonl --markdown out/markdown
```

To try it with the made-up sample chats in this repository:

```
python -m chatarchive import samples/chatgpt/conversations.json samples/claude/conversations.json samples/deepseek/conversations.json -o out/archive.jsonl
```

## Before and after

**Before:** a ChatGPT export stores each conversation as a tree of message nodes. Edited questions, regenerated answers, hidden system prompts, the model's private reasoning and tool calls all sit in the same tree. This is one of the ten nodes behind a four-message chat:

```json
"s1b": {
  "id": "s1b",
  "message": {
    "author": {"role": "user", "name": null, "metadata": {}},
    "create_time": 1738605720.0,
    "content": {
      "content_type": "text",
      "parts": ["My sourdough starter is 6 days old and still isn't rising. ..."]
    },
    "status": "finished_successfully",
    "recipient": "all"
  },
  "parent": "s0",
  "children": ["s2b"]
}
```

Claude and DeepSeek each use a different layout again, with their own field names and time formats.

**After:** `export` writes the conversation as you saw it:

```markdown
# Sourdough starter not rising

*chatgpt, 2025-02-03T18:00:00Z*

**You** (2025-02-03T18:02:00Z)

My sourdough starter is 6 days old and still isn't rising. I feed it 50 g whole wheat flour and 50 g water once a day. The kitchen is cold, about 17 C.

**Assistant** (2025-02-03T18:02:30Z)

At 17 C a young starter is slow, so this is normal. Three changes help most: ...
```

**Ask your chats** searches all three services together:

```
> python -m chatarchive search out/archive.jsonl "what should I pack for Lisbon" -k 2
1. [claude] Packing list for Lisbon (2025-03-20), user, score 2.95
   Carry-on packing list for 3 days in Lisbon in late March?
   reply: Light waterproof jacket, one warm layer, walking shoes with good grip for the cobbled hills, a compact umbrella, ...
2. [chatgpt] 3 days in Lisbon (2025-03-02), user, score 2.62
   Plan 3 days in Lisbon in late March for someone who likes food markets and walking, not museums.
   reply: Day 1: Alfama on foot, the Miradouro de Santa Luzia viewpoint, dinner in a small tasca. Day 2: Time Out Market ...
```

## What is kept and what is left out

| | ChatGPT | Claude | DeepSeek |
|---|---|---|---|
| Kept | your messages and the replies on screen; images shown as `[image]` | text blocks of your messages and the replies | your messages and the replies on screen |
| Which version | the branch that was open last (after edits) | the export has only one | the newest regenerated answer |
| Left out | hidden system messages, private reasoning, tool calls and tool output (code runs, web search, memory updates, Canvas documents) | tool calls and tool results | the model's thinking (keep it with `--include-reasoning`) and web search results |

All times are converted to UTC. When the same conversation appears in two exports (for example last month's and this month's), the import keeps the longer copy.

## Commands

| Command | What it does |
|---|---|
| `import FILE... -o ARCHIVE` | read one or more exports; `--format` forces a format, `--include-reasoning` keeps DeepSeek's thinking |
| `stats ARCHIVE` | count conversations and messages per service, and the date range |
| `search ARCHIVE "QUERY"` | top matches (`-k 5` by default); filter with `--role user` or `--source claude` |
| `export ARCHIVE --markdown FOLDER` | one `.md` file per conversation |

The archive is a JSON Lines file, one conversation per line, so other tools can read it too.

## How the search works

Each message is a passage. Search uses BM25, the ranking formula behind many search engines: a word counts more when it is rare across your chats, a little more each time it repeats in a message, and less in very long messages. Common words such as "how", "did" and "the" are ignored, and simple plurals match ("duplicates" finds "duplicate"). It matches words, not meaning: "car" will not find "vehicle".

## Tested

- 34 tests (`python -m unittest`), covering each format's traps: edited branches, regenerated answers, tool messages, hidden reasoning, loops in the message tree, missing fields, broken JSON, byte-order marks and time zones.
- The tests were themselves checked by breaking the code on purpose (for example, keeping the wrong regenerated answer or dropping the UTC conversion) and confirming that a test fails each time.
- On a real archive of 287 conversations and 22,414 messages, import took about 1.5 seconds and a search about 5 seconds, on a desktop PC.

## Getting your exports

Each service emails you a download link; the zip holds a `conversations.json`.

- **ChatGPT:** Settings → Data controls → Export data
- **Claude:** Settings → Privacy → Export data
- **DeepSeek:** Settings → Data → Export data

Menu names change from time to time; look for "Export data" in the settings.

## Sample data

Everything in `samples/` is made up, written by `samples/make_samples.py`. The files copy the structure of real exports, including the parts an importer has to leave out. `.gitignore` blocks any other `conversations.json`, so real chats are not committed by accident.

## License

MIT, see [LICENSE](LICENSE).
