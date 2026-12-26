"""Readers for the official chat-history exports of ChatGPT, Claude and DeepSeek.

Each reader takes the parsed conversations.json (a list) and returns Conversation
objects that hold only the text a person saw on screen, in order: no hidden
system prompts, tool calls, tool output or abandoned edit branches.
"""
from __future__ import annotations

import json

from .model import Conversation, Message, iso_from_epoch, iso_from_string

FORMATS = ("chatgpt", "claude", "deepseek")


class UnknownFormat(ValueError):
    """The file is not a chat export this tool knows."""


def detect(data) -> str:
    """Return "chatgpt", "claude" or "deepseek" for a parsed conversations.json."""
    if not isinstance(data, list):
        raise UnknownFormat("expected a JSON list of conversations (the export's conversations.json)")
    for conv in data:
        if not isinstance(conv, dict):
            continue
        if "chat_messages" in conv:
            return "claude"
        mapping = conv.get("mapping")
        if isinstance(mapping, dict):
            for node in mapping.values():
                msg = node.get("message") if isinstance(node, dict) else None
                if isinstance(msg, dict):
                    if "fragments" in msg:
                        return "deepseek"
                    if "author" in msg:
                        return "chatgpt"
            if "current_node" in conv:
                return "chatgpt"
    raise UnknownFormat("not a ChatGPT, Claude or DeepSeek conversations.json")


def _title(value) -> str:
    return value.strip() if isinstance(value, str) and value.strip() else "(untitled)"


# ---------------------------------------------------------------- ChatGPT

def _chatgpt_text(msg: dict) -> str:
    content = msg.get("content") or {}
    if content.get("content_type") not in ("text", "multimodal_text"):
        return ""  # code, tool output, browsing results, hidden reasoning, ...
    pieces = []
    for part in content.get("parts") or []:
        if isinstance(part, str):
            if part.strip():
                pieces.append(part.strip())
        elif isinstance(part, dict):
            kind = str(part.get("content_type", ""))
            pieces.append("[image]" if "image" in kind else "[attachment]")
    return "\n\n".join(pieces)


def _latest_leaf(mapping: dict):
    """The newest end point of the tree, used when the export has no current_node."""
    leaves = [k for k, n in mapping.items() if isinstance(n, dict) and not n.get("children")]

    def created(key):
        t = (mapping[key].get("message") or {}).get("create_time")
        return t if isinstance(t, (int, float)) and not isinstance(t, bool) else float("-inf")

    return max(leaves, key=created) if leaves else None


def parse_chatgpt(data: list) -> list[Conversation]:
    out = []
    for i, conv in enumerate(data):
        if not isinstance(conv, dict):
            continue
        mapping = conv.get("mapping") or {}
        node_id = conv.get("current_node")
        if not isinstance(node_id, str) or node_id not in mapping:
            node_id = _latest_leaf(mapping)
        # Walk from the shown end point back to the root: this is the branch on
        # screen. Edited or regenerated messages live on other branches.
        chain, seen = [], set()
        while isinstance(node_id, str) and node_id in mapping and node_id not in seen:
            seen.add(node_id)
            node = mapping[node_id] if isinstance(mapping[node_id], dict) else {}
            chain.append(node)
            node_id = node.get("parent")
        chain.reverse()

        messages = []
        for node in chain:
            msg = node.get("message")
            if not isinstance(msg, dict):
                continue
            role = (msg.get("author") or {}).get("role")
            if role not in ("user", "assistant"):
                continue
            if (msg.get("metadata") or {}).get("is_visually_hidden_from_conversation"):
                continue
            if msg.get("recipient", "all") != "all":
                continue  # a tool call, not a reply to the person
            text = _chatgpt_text(msg)
            if text:
                messages.append(Message(role, text, iso_from_epoch(msg.get("create_time"))))

        out.append(Conversation(
            source="chatgpt",
            id=str(conv.get("conversation_id") or conv.get("id") or f"chatgpt-{i}"),
            title=_title(conv.get("title")),
            created_at=iso_from_epoch(conv.get("create_time")),
            messages=messages,
        ))
    return out


# ---------------------------------------------------------------- Claude

_CLAUDE_ROLES = {"human": "user", "assistant": "assistant"}


def parse_claude(data: list) -> list[Conversation]:
    out = []
    for i, conv in enumerate(data):
        if not isinstance(conv, dict):
            continue
        messages = []
        for msg in conv.get("chat_messages") or []:
            if not isinstance(msg, dict):
                continue
            role = _CLAUDE_ROLES.get(msg.get("sender"))
            if role is None:
                continue
            blocks = [
                b["text"] for b in msg.get("content") or []
                if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)
            ]
            text = "\n\n".join(t.strip() for t in blocks if t.strip())
            if not text and isinstance(msg.get("text"), str):
                text = msg["text"].strip()  # older exports keep only the flat text
            if text:
                messages.append(Message(role, text, iso_from_string(msg.get("created_at"))))

        out.append(Conversation(
            source="claude",
            id=str(conv.get("uuid") or f"claude-{i}"),
            title=_title(conv.get("name")),
            created_at=iso_from_string(conv.get("created_at")),
            messages=messages,
        ))
    return out


# ---------------------------------------------------------------- DeepSeek

_DEEPSEEK_ROLES = {"REQUEST": "user", "RESPONSE": "assistant"}


def parse_deepseek(data: list, include_reasoning: bool = False) -> list[Conversation]:
    out = []
    for i, conv in enumerate(data):
        if not isinstance(conv, dict):
            continue
        mapping = conv.get("mapping") or {}
        if "root" in mapping:
            node_id = "root"
        else:
            node_id = next((k for k, n in mapping.items() if isinstance(n, dict) and not n.get("parent")), None)
        # Walk down from the root, always taking the newest child (the last
        # regeneration or edit), which is what the app shows.
        messages, seen = [], set()
        while isinstance(node_id, str) and node_id in mapping and node_id not in seen:
            seen.add(node_id)
            node = mapping[node_id] if isinstance(mapping[node_id], dict) else {}
            msg = node.get("message")
            if isinstance(msg, dict):
                when = iso_from_string(msg.get("inserted_at"))
                for frag in msg.get("fragments") or []:
                    if not isinstance(frag, dict) or not isinstance(frag.get("content"), str):
                        continue
                    text, kind = frag["content"].strip(), frag.get("type")
                    if not text:
                        continue
                    if kind in _DEEPSEEK_ROLES:
                        messages.append(Message(_DEEPSEEK_ROLES[kind], text, when))
                    elif kind == "THINK" and include_reasoning:
                        messages.append(Message("reasoning", text, when))
            children = node.get("children") or []
            node_id = children[-1] if children else None

        out.append(Conversation(
            source="deepseek",
            id=str(conv.get("id") or f"deepseek-{i}"),
            title=_title(conv.get("title")),
            created_at=iso_from_string(conv.get("inserted_at")),
            messages=messages,
        ))
    return out


# ---------------------------------------------------------------- files

def load_file(path, fmt: str | None = None, include_reasoning: bool = False):
    """Read one conversations.json. Returns (format, conversations)."""
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    if isinstance(data, list) and not data:
        return (fmt or "empty"), []
    if not isinstance(data, list):
        raise UnknownFormat("expected a JSON list of conversations (the export's conversations.json)")
    fmt = fmt or detect(data)
    if fmt == "chatgpt":
        return fmt, parse_chatgpt(data)
    if fmt == "claude":
        return fmt, parse_claude(data)
    if fmt == "deepseek":
        return fmt, parse_deepseek(data, include_reasoning)
    raise UnknownFormat(f"unknown format {fmt!r}; use one of: {', '.join(FORMATS)}")
