from __future__ import annotations

import re

LINE_WINDOW = 60
LINE_MAX_CHARS = 120
LINE_MAX_DISTINCT = 12
LINE_MIN_REPEATS = 3
SINGLE_LINE_WINDOW = 120
WORD_WINDOW = 300
WORD_MAX_DISTINCT = 8
CHAR_WINDOW = 480
CHAR_MAX_PERIOD = 60
_WORD = re.compile(r"\S+")
_NOISE = re.compile(r"[\W_]+")
_TAIL = 16384
_LINE_REGION = SINGLE_LINE_WINDOW * (LINE_MAX_CHARS + 2)
_WORD_EVERY = 256

LOOP_NOTE = "[reply cut: the model started repeating itself]"
LENGTH_NOTE = "[reply cut: it reached the output limit]"


class LoopGuard:
    def __init__(self, max_chars: int = 0) -> None:
        self._parts: list[str] = []
        self._size = 0
        self._tail = ""
        self._since_word_check = 0
        self._max_chars = max_chars
        self.cut_at: int | None = None
        self.reason = ""

    @property
    def tripped(self) -> bool:
        return self.cut_at is not None

    def kept(self) -> str:
        text = "".join(self._parts)
        return text if self.cut_at is None else text[: self.cut_at].rstrip()

    def note(self) -> str:
        return LENGTH_NOTE if self.reason == "length" else LOOP_NOTE

    def cut_repeated(self, chunk: str) -> None:
        if self.cut_at is not None:
            return
        text = "".join(self._parts)
        end = len(text.rstrip())
        unit = chunk.strip()
        if unit:
            while end >= len(unit) and text[end - len(unit):end] == unit:
                end = len(text[: end - len(unit)].rstrip())
        self.cut_at, self.reason = end, "loop"

    def feed(self, delta: str) -> bool:
        if self.cut_at is not None or not delta:
            return self.tripped
        self._parts.append(delta)
        self._size += len(delta)
        if self._max_chars and self._size > self._max_chars:
            self.cut_at, self.reason = self._max_chars, "length"
            return True
        self._tail = (self._tail + delta)[-_TAIL:]
        region, base = self._tail, self._size - len(self._tail)
        if base:
            skip = region.find("\n") + 1
            region, base = region[skip:], base + skip
        found = _line_loop(region[-_LINE_REGION:], len(region) - len(region[-_LINE_REGION:])) if "\n" in delta else None
        self._since_word_check += len(delta)
        if found is None and self._since_word_check >= _WORD_EVERY:
            self._since_word_check = 0
            found = _word_loop(region)
            if found is None:
                found = _char_loop(region)
        if found is not None:
            self.cut_at, self.reason = base + found, "loop"
        return self.tripped


def _key(text: str) -> str:
    key = _NOISE.sub(" ", text.lower()).strip()
    return key if any(ch.isalpha() for ch in key) else ""


def _periodic(keys: list[str], distinct: int) -> bool:
    return len(set(zip(keys, keys[1:]))) <= distinct + 1


def _line_loop(text: str, offset: int) -> int | None:
    complete = text[: text.rfind("\n") + 1]
    lines = complete.splitlines(keepends=True)
    if len(lines) > SINGLE_LINE_WINDOW + 1:
        lines = lines[-(SINGLE_LINE_WINDOW + 1):]
        offset += len(complete) - sum(len(raw) for raw in lines)
    spans: list[tuple[int, str]] = []
    pos = 0
    for raw in lines:
        line = raw.strip()
        if line:
            spans.append((pos, line))
        pos += len(raw)
    if offset and spans and len(lines) <= SINGLE_LINE_WINDOW:
        spans = spans[1:]
    tail = spans[-LINE_WINDOW:]
    if len(tail) < LINE_WINDOW or any(len(line) > LINE_MAX_CHARS for _, line in tail):
        return None
    keys = [_key(line) for _, line in tail]
    if not all(keys):
        return None
    counts = {k: keys.count(k) for k in set(keys)}
    if len(counts) > LINE_MAX_DISTINCT or min(counts.values()) < LINE_MIN_REPEATS or not _periodic(keys, len(counts)):
        return None
    if len(counts) == 1:
        single = [_key(line) for _, line in spans[-SINGLE_LINE_WINDOW:]]
        if len(single) < SINGLE_LINE_WINDOW or set(single) != set(counts):
            return None
    start = len(spans) - LINE_WINDOW
    while start > 0 and _key(spans[start - 1][1]) in counts:
        start -= 1
    return offset + spans[start][0]


def _word_loop(text: str) -> int | None:
    words = list(_WORD.finditer(text))
    tail = words[-WORD_WINDOW:]
    if len(tail) < WORD_WINDOW:
        return None
    keys = [_key(m.group(0)) for m in tail]
    if not all(keys):
        return None
    counts = {k: keys.count(k) for k in set(keys)}
    if len(counts) > WORD_MAX_DISTINCT or min(counts.values()) < LINE_MIN_REPEATS or not _periodic(keys, len(counts)):
        return None
    start = len(words) - WORD_WINDOW
    while start > 0 and _key(words[start - 1].group(0)) in counts:
        start -= 1
    return words[start].start()


def _char_loop(text: str) -> int | None:
    if len(text) < CHAR_WINDOW:
        return None
    for period in range(1, CHAR_MAX_PERIOD + 1):
        unit = text[-period:]
        span = period * SINGLE_LINE_WINDOW if "\n" in unit else CHAR_WINDOW
        tail = text[-span:]
        if len(tail) == span and any(ch.isalpha() for ch in unit) and tail == (unit * (span // period + 1))[-span:]:
            start = len(text) - span
            while start > 0 and text[start - 1] == text[start - 1 + period]:
                start -= 1
            return start
    return None
