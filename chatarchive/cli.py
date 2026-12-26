"""Command line: python -m chatarchive {import,stats,search,export} ..."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

from .model import Conversation
from .parsers import FORMATS, UnknownFormat, load_file
from .search import Index


def read_archive(path) -> list[Conversation]:
    convs = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                convs.append(Conversation.from_dict(json.loads(line)))
            except (json.JSONDecodeError, KeyError, TypeError) as e:
                raise SystemExit(f"error: {path} line {n} is not an archive record ({e})")
    return convs


def cmd_import(args) -> int:
    kept: dict[tuple[str, str], Conversation] = {}
    empty = duplicates = 0
    for path in args.files:
        fmt_arg = None if args.format == "auto" else args.format
        try:
            fmt, convs = load_file(path, fmt_arg, args.include_reasoning)
        except FileNotFoundError:
            print(f"error: file not found: {path}", file=sys.stderr)
            return 2
        except json.JSONDecodeError as e:
            print(f"error: {path} is not valid JSON ({e})", file=sys.stderr)
            return 2
        except UnknownFormat as e:
            print(f"error: {path}: {e}", file=sys.stderr)
            return 2
        with_text = [c for c in convs if c.messages]
        empty += len(convs) - len(with_text)
        print(f"{path}: {fmt}, {len(with_text)} conversations, "
              f"{sum(len(c.messages) for c in with_text)} messages")
        for conv in with_text:
            key = (conv.source, conv.id)
            if key in kept:
                duplicates += 1
                if len(conv.messages) < len(kept[key].messages):
                    continue  # keep the fuller copy from overlapping exports
            kept[key] = conv

    convs = sorted(kept.values(), key=lambda c: (c.created_at or "", c.source, c.id))
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        for conv in convs:
            f.write(json.dumps(conv.to_dict(), ensure_ascii=False) + "\n")
    notes = [s for s in (f"skipped {empty} empty" if empty else "",
                         f"merged {duplicates} duplicates" if duplicates else "") if s]
    print(f"wrote {len(convs)} conversations to {out}" + (f" ({', '.join(notes)})" if notes else ""))
    return 0


def cmd_stats(args) -> int:
    convs = read_archive(args.archive)
    if not convs:
        print("archive is empty")
        return 0
    sources = Counter(c.source for c in convs)
    roles = Counter(m.role for c in convs for m in c.messages)
    dates = sorted(c.created_at for c in convs if c.created_at)
    print(f"conversations: {len(convs)} ({', '.join(f'{s} {n}' for s, n in sorted(sources.items()))})")
    print(f"messages: {sum(roles.values())} ({', '.join(f'{r} {n}' for r, n in sorted(roles.items()))})")
    if dates:
        print(f"dates: {dates[0][:10]} to {dates[-1][:10]}")
    return 0


def cmd_search(args) -> int:
    hits = Index(read_archive(args.archive)).search(args.query, k=args.k, role=args.role, source=args.source)
    if not hits:
        print("no matches")
        return 1
    for rank, hit in enumerate(hits, 1):
        date = (hit.message.created_at or hit.conversation.created_at or "no date")[:10]
        print(f"{rank}. [{hit.conversation.source}] {hit.conversation.title} ({date}), "
              f"{hit.message.role}, score {hit.score:.2f}")
        print(f"   {hit.snippet(args.query)}")
        if hit.reply is not None:
            answer = " ".join(hit.reply.text.split())
            print(f"   reply: {answer[:160]}{'...' if len(answer) > 160 else ''}")
    return 0


_LABELS = {"user": "You", "assistant": "Assistant", "reasoning": "Assistant (reasoning)"}


def _slug(text: str, limit: int = 50) -> str:
    s = re.sub(r"[^\w]+", "-", text.lower()).strip("-")
    return s[:limit].strip("-") or "untitled"


def cmd_export(args) -> int:
    convs = read_archive(args.archive)
    out = Path(args.markdown)
    out.mkdir(parents=True, exist_ok=True)
    used: set[str] = set()
    for conv in convs:
        stem = f"{(conv.created_at or 'undated')[:10]}_{conv.source}_{_slug(conv.title)}_{_slug(conv.id[-8:], 8)}"
        name, n = f"{stem}.md", 1
        while name.lower() in used:  # never overwrite a file written in this run
            n += 1
            name = f"{stem}-{n}.md"
        used.add(name.lower())
        lines = [f"# {conv.title}", "", f"*{conv.source}, {conv.created_at or 'no date'}*", ""]
        for msg in conv.messages:
            stamp = f" ({msg.created_at})" if msg.created_at else ""
            lines += [f"**{_LABELS.get(msg.role, msg.role)}**{stamp}", "", msg.text, ""]
        (out / name).write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"wrote {len(convs)} Markdown files to {out}")
    return 0


def _positive_int(value: str) -> int:
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return n


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to cp1252
        except (AttributeError, ValueError):
            pass

    parser = argparse.ArgumentParser(
        prog="chatarchive",
        description="Import ChatGPT, Claude and DeepSeek chat exports into one searchable archive.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("import", help="read conversations.json files into one archive (.jsonl)")
    p.add_argument("files", nargs="+", help="conversations.json from each export")
    p.add_argument("-o", "--output", required=True, help="archive file to write")
    p.add_argument("--format", choices=("auto",) + FORMATS, default="auto")
    p.add_argument("--include-reasoning", action="store_true",
                   help="keep DeepSeek's thinking text as messages with role 'reasoning'")
    p.set_defaults(run=cmd_import)

    p = sub.add_parser("stats", help="count conversations and messages in an archive")
    p.add_argument("archive")
    p.set_defaults(run=cmd_stats)

    p = sub.add_parser("search", help="find messages by keywords")
    p.add_argument("archive")
    p.add_argument("query")
    p.add_argument("-k", type=_positive_int, default=5, help="number of results (default 5)")
    p.add_argument("--role", choices=("user", "assistant", "reasoning"))
    p.add_argument("--source", choices=FORMATS)
    p.set_defaults(run=cmd_search)

    p = sub.add_parser("export", help="write one Markdown file per conversation")
    p.add_argument("archive")
    p.add_argument("--markdown", required=True, help="folder for the .md files")
    p.set_defaults(run=cmd_export)

    args = parser.parse_args(argv)
    return args.run(args)
