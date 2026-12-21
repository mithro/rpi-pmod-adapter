"""A small reader and writer for KiCad's S-expression files.

KiCad's schematic, symbol library and footprint files are nested lists of
atoms: bare tokens, quoted strings and numbers.  This keeps the three apart
so a file can be read, picked over and written back in a layout KiCad
reads: one node per line, tab-indented, close to eeschema's own (eeschema
keeps some short nodes, such as a polyline's points, on one line; this
does not, so a file it rewrites is not always byte-identical).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Sym:
    """A bare token such as ``kicad_sch`` or ``yes``."""

    name: str

    def __str__(self) -> str:
        return self.name


Atom = Sym | str | int | float
Node = list  # a list whose first element is normally a Sym


def parse(text: str) -> Node:
    """The single top-level node of ``text``."""
    items, pos = _read_list(text, _skip(text, 0) + 1)
    rest = _skip(text, pos)
    if rest != len(text):
        raise ValueError(f"trailing data at offset {rest}")
    return items


def _skip(text: str, pos: int) -> int:
    while pos < len(text) and text[pos].isspace():
        pos += 1
    return pos


def _read_list(text: str, pos: int) -> tuple[Node, int]:
    """The items after an opening paren at pos - 1, and the offset past the
    closing one."""
    items: Node = []
    while True:
        pos = _skip(text, pos)
        if pos >= len(text):
            raise ValueError("unterminated list")
        ch = text[pos]
        if ch == ")":
            return items, pos + 1
        if ch == "(":
            sub, pos = _read_list(text, pos + 1)
            items.append(sub)
        elif ch == '"':
            s, pos = _read_string(text, pos + 1)
            items.append(s)
        else:
            end = pos
            while end < len(text) and not text[end].isspace() and text[end] not in "()":
                end += 1
            items.append(_atom(text[pos:end]))
            pos = end


#: KiCad's escapes inside a quoted string, both ways.
_UNESCAPE = {'"': '"', "\\": "\\", "n": "\n", "r": "\r", "t": "\t"}
_ESCAPE = {v: "\\" + k for k, v in _UNESCAPE.items()}


def _read_string(text: str, pos: int) -> tuple[str, int]:
    """The string whose opening quote is just before ``pos``, with KiCad's
    escapes decoded, and the position after its closing quote."""
    out = []
    while pos < len(text):
        ch = text[pos]
        if ch == "\\" and pos + 1 < len(text):
            out.append(_UNESCAPE.get(text[pos + 1], text[pos:pos + 2]))
            pos += 2
        elif ch == '"':
            return "".join(out), pos + 1
        else:
            out.append(ch)
            pos += 1
    raise ValueError("unterminated string")


def _atom(tok: str) -> Atom:
    try:
        return int(tok)
    except ValueError:
        pass
    try:
        float(tok)
    except ValueError:
        return Sym(tok)
    return _Num(tok)


class _Num(float):
    """A number kept with the spelling it had in the file, so 1.27 does not
    come back as 1.27000000001 and 0.0 stays 0.0."""

    def __new__(cls, tok: str):
        obj = super().__new__(cls, tok)
        obj.tok = tok
        return obj

    def __str__(self) -> str:
        return self.tok


def num(v: float) -> str:
    """KiCad's spelling of a coordinate: no trailing zeros, no bare point."""
    if isinstance(v, _Num):
        return v.tok
    s = f"{v:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def atom_str(a: Atom) -> str:
    if isinstance(a, Sym):
        return a.name
    if isinstance(a, bool):
        return "yes" if a else "no"
    if isinstance(a, str):
        return '"' + "".join(_ESCAPE.get(ch, ch) for ch in a) + '"'
    if isinstance(a, int):
        return str(a)
    return num(a)


#: Nodes eeschema writes on one line: their children are all atoms.
def _inline(node: Node) -> bool:
    return all(not isinstance(x, list) for x in node)


def dump(node: Node, depth: int = 0) -> str:
    """``node`` in eeschema's layout: a node of atoms on one line, a node
    with children opening on its own line with each child indented."""
    tab = "\t" * depth
    if _inline(node):
        return tab + "(" + " ".join(atom_str(a) for a in node) + ")"
    head = []
    rest = []
    for x in node:
        if rest or isinstance(x, list):
            rest.append(x)
        else:
            head.append(x)
    lines = [tab + "(" + " ".join(atom_str(a) for a in head)]
    for x in rest:
        if isinstance(x, list):
            lines.append(dump(x, depth + 1))
        else:
            lines.append("\t" * (depth + 1) + atom_str(x))
    lines.append(tab + ")")
    return "\n".join(lines)


def find(node: Node, name: str) -> Node | None:
    """The first child of ``node`` whose head is the token ``name``."""
    for x in node:
        if isinstance(x, list) and x and x[0] == Sym(name):
            return x
    return None


def find_all(node: Node, name: str) -> list[Node]:
    return [x for x in node if isinstance(x, list) and x and x[0] == Sym(name)]
