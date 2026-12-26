"""Keyword search (BM25 ranking) over the messages of an archive. Standard library only."""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from .model import Conversation, Message

_TOKEN = re.compile(r"[^\W_]+")

# Common English words that say nothing about the topic ("how did I ...").
STOPWORDS = frozenset("""
a an and are as at be been but by can could did do does doing for from had has have how i if in into
is it its just me my not of on or our s should so t that the their them then there these they this to too us
was we were what when where which who why will with would you your
""".split())


def _stem(word: str) -> str:
    """Fold simple English plurals so "duplicates" finds "duplicate" (and "rows" finds "row")."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("es") and word[-3] in "sxz":
        return word[:-2]
    if len(word) > 4 and word.endswith(("ches", "shes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def tokenize(text: str) -> list[str]:
    return [_stem(t) for t in (m.lower() for m in _TOKEN.findall(text)) if t not in STOPWORDS]


@dataclass
class Hit:
    score: float
    conversation: Conversation
    index: int  # position of the message in conversation.messages

    @property
    def message(self) -> Message:
        return self.conversation.messages[self.index]

    @property
    def reply(self) -> Message | None:
        """The assistant's answer, when the hit is the user's own question."""
        msgs = self.conversation.messages
        if self.message.role == "user":
            for nxt in msgs[self.index + 1:]:
                if nxt.role == "assistant":
                    return nxt
                if nxt.role == "user":
                    break
        return None

    def snippet(self, query: str, width: int = 160) -> str:
        """A one-line extract of the message around the first query word."""
        text = " ".join(self.message.text.split())
        terms = set(tokenize(query))
        pos = next((m.start() for m in _TOKEN.finditer(text) if tokenize(m.group(0))[:1] and tokenize(m.group(0))[0] in terms), 0)
        start = max(0, pos - width // 3)
        end = min(len(text), start + width)
        return ("..." if start > 0 else "") + text[start:end] + ("..." if end < len(text) else "")


class Index:
    """Each message is one searchable passage; rare words count more than common ones."""

    def __init__(self, conversations: list[Conversation], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self._docs: list[tuple[Conversation, int]] = []
        self._lengths: list[int] = []
        self._postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for conv in conversations:
            for j, msg in enumerate(conv.messages):
                counts = Counter(tokenize(msg.text))
                if not counts:
                    continue
                doc = len(self._docs)
                self._docs.append((conv, j))
                self._lengths.append(sum(counts.values()))
                for term, tf in counts.items():
                    self._postings[term].append((doc, tf))
        n = len(self._docs)
        self._avg = sum(self._lengths) / n if n else 0.0
        self._idf = {t: math.log(1 + (n - len(p) + 0.5) / (len(p) + 0.5)) for t, p in self._postings.items()}

    def __len__(self) -> int:
        return len(self._docs)

    def search(self, query: str, k: int = 5, role: str | None = None, source: str | None = None) -> list[Hit]:
        scores: dict[int, float] = defaultdict(float)
        for term in set(tokenize(query)):
            idf = self._idf.get(term)
            if idf is None:
                continue
            for doc, tf in self._postings[term]:
                norm = self.k1 * (1 - self.b + self.b * self._lengths[doc] / self._avg)
                scores[doc] += idf * tf * (self.k1 + 1) / (tf + norm)
        hits = []
        for doc, score in scores.items():
            conv, j = self._docs[doc]
            if role and conv.messages[j].role != role:
                continue
            if source and conv.source != source:
                continue
            hits.append(Hit(score, conv, j))
        hits.sort(key=lambda h: (-h.score, h.conversation.created_at or "", h.index))
        return hits[:k] if k else hits
