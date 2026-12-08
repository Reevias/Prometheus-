"""Split long text into chunks: small overlapping children to search, larger parents to read.

Recursive splitting: try the biggest natural break first (a heading, then a blank line, a line, a sentence,
a word) and only fall back to a smaller one when a piece is still too long. Search runs over the small
children, so a match points at one idea; the answer is written from the parent around it, so the model
still sees the full context.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

CHILD_CHARS = 1000      # about 250 tokens
PARENT_CHARS = 4000     # about 1000 tokens
OVERLAP = 0.15          # children share about 15% with the one before
MAX_DOC_CHARS = 2_000_000
SEPARATORS = ("\n# ", "\n## ", "\n### ", "\n\n", "\n", ". ", "? ", "! ", "; ", ", ", " ")


@dataclass
class Piece:
    text: str
    start: int
    end: int
    path: str = ""          # M8 8.5: heading path ("Notes › Paging › TLB") or "file.py › Class › function"


@dataclass
class Parent(Piece):
    children: list[Piece] = field(default_factory=list)


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def _cut_points(text: str, sep: str) -> list[int]:
    """Where a piece may end. A heading starts the next piece; other separators end the current one."""
    keep_with_next = sep.startswith("\n#")
    points, i = [], text.find(sep)
    while i != -1:
        cut = i + 1 if keep_with_next else i + len(sep)
        if 0 < cut < len(text):
            points.append(cut)
        i = text.find(sep, i + 1)
    return points


def split_spans(text: str, size: int, offset: int = 0, seps: tuple[str, ...] = SEPARATORS) -> list[tuple[int, int]]:
    """Spans (start, end) covering the text, each at most `size` characters, cut at the biggest break that works."""
    if len(text) <= size:
        return [(offset, offset + len(text))] if text else []
    for k, sep in enumerate(seps):
        points = _cut_points(text, sep)
        if not points:
            continue
        bounds = [0, *points, len(text)]
        spans: list[tuple[int, int]] = []
        start = 0
        for a, b in zip(bounds, bounds[1:]):
            if b - a > size:                       # this piece alone is too long: close the current span, split it finer
                if a > start:
                    spans.append((offset + start, offset + a))
                spans.extend(split_spans(text[a:b], size, offset + a, seps[k + 1:]))
                start = b
            elif b - start > size:                 # adding it would overflow: close the span before it
                spans.append((offset + start, offset + a))
                start = a
        if start < len(text):
            spans.append((offset + start, offset + len(text)))
        return spans
    return [(offset + i, offset + min(i + size, len(text))) for i in range(0, len(text), size)]


def _piece(text: str, start: int, end: int) -> Piece | None:
    raw = text[start:end]
    body = raw.strip()
    if not body:
        return None
    lead = len(raw) - len(raw.lstrip())
    return Piece(body, start + lead, start + lead + len(body))


def _with_overlap(text: str, spans: list[tuple[int, int]], overlap_chars: int, floor: int) -> list[tuple[int, int]]:
    """Start each span (but the first) a little earlier, at a word boundary, so ideas on a boundary are kept whole."""
    out = []
    for n, (a, b) in enumerate(spans):
        if n and overlap_chars:
            s = max(floor, a - overlap_chars)
            space = text.find(" ", s, a)
            a = space + 1 if space != -1 else s
        out.append((a, b))
    return out


def chunk_text(text: str, child_chars: int = CHILD_CHARS, parent_chars: int = PARENT_CHARS,
               overlap: float = OVERLAP) -> list[Parent]:
    """Parents of about `parent_chars`, each split into overlapping children of about `child_chars`."""
    text = (text or "").replace("\r\n", "\n").replace("\x00", "")[:MAX_DOC_CHARS]
    parents: list[Parent] = []
    for pa, pb in split_spans(text, parent_chars):
        head = _piece(text, pa, pb)
        if head is None:
            continue
        parent = Parent(head.text, head.start, head.end)
        base = split_spans(text[head.start:head.end], child_chars, head.start)
        for ca, cb in _with_overlap(text, base, int(child_chars * overlap), head.start):
            child = _piece(text, ca, cb)
            if child is not None:
                parent.children.append(child)
        parents.append(parent)
    return parents


# -- M8 8.5: chunking by file type ------------------------------------------------------------------------------------
NOTE_SUFFIXES = {".md", ".markdown", ".txt", ".rst"}
NOT_CODE = {"Markdown", "Text", "reStructuredText", "JSON", "TOML", "YAML", "INI", "XML", "HTML", "CSS",
            "Jupyter Notebook", "SQL"}
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t#]*$", re.M)
SEP = " › "


def _parent(text: str, start: int, end: int, path: str, child_chars: int, overlap: float) -> list[Parent]:
    """One unit of text (a section, a function) as parents of at most PARENT_CHARS, each with children."""
    out = []
    unit = text[start:end]
    for pa, pb in split_spans(unit, PARENT_CHARS, start):
        head = _piece(text, pa, pb)
        if head is None:
            continue
        parent = Parent(head.text, head.start, head.end, path)
        base = split_spans(text[head.start:head.end], child_chars, head.start)
        for ca, cb in _with_overlap(text, base, int(child_chars * overlap), head.start):
            child = _piece(text, ca, cb)
            if child is not None:
                child.path = path
                parent.children.append(child)
        out.append(parent)
    return out


def chunk_notes(text: str, child_chars: int = CHILD_CHARS, overlap: float = OVERLAP) -> list[Parent]:
    """Notes and docs split at their headings; each piece keeps its heading path."""
    text = (text or "").replace("\r\n", "\n").replace("\x00", "")[:MAX_DOC_CHARS]
    heads = list(HEADING.finditer(text))
    if not heads:
        return chunk_text(text, child_chars, PARENT_CHARS, overlap)
    out: list[Parent] = []
    stack: list[tuple[int, str]] = []
    if heads[0].start() > 0:
        out += _parent(text, 0, heads[0].start(), "", child_chars, overlap)
    for n, h in enumerate(heads):
        level, title = len(h.group(1)), h.group(2).strip()
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        end = heads[n + 1].start() if n + 1 < len(heads) else len(text)
        out += _parent(text, h.start(), end, SEP.join(t for _, t in stack), child_chars, overlap)
    return out


def _units_tree(data: bytes, grammar, fname: str) -> list[tuple[int, int, str]] | None:
    """(start byte, end byte, path) for each top-level function and class; a class too big for one piece is split by
    method. None when the file can't be parsed."""
    from tree_sitter import Parser

    from prometheus.repos.codemap import CLASSES, FUNCTIONS

    try:
        root = Parser(grammar).parse(data).root_node
    except Exception:                    # noqa: BLE001
        return None
    if root.has_error and not root.named_children:
        return None

    def name_of(node) -> str:
        n = node.child_by_field_name("name")
        return n.text.decode("utf-8", "replace") if n is not None else ""

    def unwrap(node):
        while node.type in ("decorated_definition", "export_statement") and node.named_children:
            inner = node.child_by_field_name("definition") or node.child_by_field_name("declaration") \
                or node.named_children[-1]
            if inner is None or inner is node:
                break
            node = inner
        return node

    units = []
    for top in root.named_children:
        node = unwrap(top)
        name = name_of(node)
        if node.type in FUNCTIONS and name:
            units.append((top.start_byte, top.end_byte, f"{fname}{SEP}{name}"))
        elif node.type in CLASSES and name:
            if top.end_byte - top.start_byte <= PARENT_CHARS:
                units.append((top.start_byte, top.end_byte, f"{fname}{SEP}{name}"))
                continue
            methods, stack = [], list(node.named_children)
            while stack:
                child = stack.pop()
                inner = unwrap(child)
                if inner.type in FUNCTIONS and name_of(inner):
                    methods.append((child.start_byte, child.end_byte, f"{fname}{SEP}{name}{SEP}{name_of(inner)}"))
                elif inner.type not in CLASSES:
                    stack.extend(child.named_children)
            methods.sort()
            first = methods[0][0] if methods else top.end_byte
            units.append((top.start_byte, first, f"{fname}{SEP}{name}"))      # the class line and anything before
            units += methods
    return units


def _units_python(text: str, fname: str) -> list[tuple[int, int, str]] | None:
    import ast

    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return None
    starts = [0]
    for line in text.splitlines(keepends=True):
        starts.append(starts[-1] + len(line.encode("utf-8")))
    units = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            first = min([node.lineno] + [d.lineno for d in node.decorator_list])
            units.append((starts[first - 1], starts[min(node.end_lineno, len(starts) - 1)], f"{fname}{SEP}{node.name}"))
    return units


def chunk_code(name: str, text: str, child_chars: int = CHILD_CHARS, overlap: float = OVERLAP) -> list[Parent]:
    """Code split at functions and classes (M4's Tree-Sitter languages; Python's own parser as a fallback). Code between
    them (imports, settings) is kept under the file's name. Anything that can't be parsed uses today's splitter."""
    from pathlib import PurePath

    from prometheus.repos.codemap import _grammar
    from prometheus.repos.profile import LANGUAGES

    text = (text or "").replace("\r\n", "\n").replace("\x00", "")[:MAX_DOC_CHARS]
    fname = PurePath(name).name
    suffix = PurePath(name).suffix.lower()
    language = LANGUAGES.get(suffix, "")
    data = text.encode("utf-8")
    grammar = _grammar(language, suffix == ".tsx") if language else None
    units = _units_tree(data, grammar, fname) if grammar is not None else None
    if units is None and language == "Python":
        units = _units_python(text, fname)
    if not units:
        return chunk_text(text, child_chars, PARENT_CHARS, overlap)
    to_char = (lambda b: b) if text.isascii() else (lambda b: len(data[:b].decode("utf-8", "replace")))
    spans, pos = [], 0
    for a, b, path in sorted(units):
        if a > pos:
            spans.append((pos, a, fname))                  # code between units
        spans.append((a, b, path))
        pos = max(pos, b)
    if pos < len(data):
        spans.append((pos, len(data), fname))
    out: list[Parent] = []
    for a, b, path in spans:
        out += _parent(text, to_char(a), to_char(b), path, child_chars, overlap)
    return out


def chunk_for(name: str, text: str) -> list[Parent]:
    """Chosen by file type, no setting: code at functions/classes, notes at headings, everything else as before."""
    from pathlib import PurePath

    from prometheus.repos.profile import LANGUAGES

    suffix = PurePath(name or "").suffix.lower()
    if suffix in LANGUAGES and LANGUAGES[suffix] not in NOT_CODE:
        return chunk_code(name, text)
    if suffix in NOTE_SUFFIXES:
        return chunk_notes(text)
    return chunk_text(text)
