"""Text-level helpers for KiCad 9/10 schematic files (par-16 step 6).

A span-tracking s-expression parser, a writer in KiCad's layout (tabs, one child per line), and
the edit list that applies replacements and deletions from the end of the file so offsets stay
valid. Nothing here touches the project; callers decide when to write.
"""
import math
import re
import uuid

NS = uuid.UUID("0b1f6f0e-5a5e-4c0e-9f11-9d1a16a00016")


def uid(key):
    return str(uuid.uuid5(NS, key))


class Q(str):
    """A quoted string atom (writer side)."""


class Atom(str):
    start = end = 0
    quoted = False


class Node(list):
    start = end = 0


_TOK = re.compile(r'\s*(\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+)')


def parse(text):
    pos, stack, root = 0, [], None
    while True:
        m = _TOK.match(text, pos)
        if not m:
            break
        tok = m.group(1)
        s, e = m.start(1), m.end(1)
        if tok == "(":
            n = Node()
            n.start = s
            stack.append(n)
        elif tok == ")":
            n = stack.pop()
            n.end = e
            if stack:
                stack[-1].append(n)
            else:
                root = n
        else:
            if tok.startswith('"'):
                a = Atom(tok[1:-1])
                a.quoted = True
            else:
                a = Atom(tok)
            a.start, a.end = s, e
            stack[-1].append(a)
        pos = e
    return root


def kids(n, head):
    return [c for c in n if isinstance(c, Node) and c and c[0] == head]


def kid(n, head):
    k = kids(n, head)
    return k[0] if k else None


def num(a):
    return float(a)


def prop(sym, name):
    for p in kids(sym, "property"):
        if p[1] == name:
            return p
    return None


def ref_of(sym):
    p = prop(sym, "Reference")
    return p[2] if p else None


# ---------------------------------------------------------------- writer
def N(x):
    s = f"{x:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _a(x):
    if isinstance(x, Q):
        return '"' + x.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return str(x)


def fmt(n, lvl=0):
    ind = "\t" * lvl
    atoms = [x for x in n if not isinstance(x, list)]
    subs = [x for x in n if isinstance(x, list)]
    if not subs:
        return ind + "(" + " ".join(_a(x) for x in atoms) + ")"
    out = [ind + "(" + " ".join(_a(x) for x in atoms)]
    if atoms and atoms[0] == "pts":
        out.append("\t" * (lvl + 1) + " ".join(fmt(s, 0) for s in subs))
    else:
        for s in subs:
            out.append(fmt(s, lvl + 1))
    out.append(ind + ")")
    return "\n".join(out)


def effects(size=1.27, justify=None, hide=False):
    e = ["effects", ["font", ["size", N(size), N(size)]]]
    if justify:
        e.append(["justify", *justify.split()])
    if hide:
        e.append(["hide", "yes"])
    return e


def P(name, value, at, size=1.27, hide=False, justify=None, rot=0):
    return ["property", Q(name), Q(value), ["at", N(at[0]), N(at[1]), N(rot)],
            effects(size, justify, hide)]


def wire(a, b, key):
    return ["wire", ["pts", ["xy", N(a[0]), N(a[1])], ["xy", N(b[0]), N(b[1])]],
            ["stroke", ["width", 0], ["type", "default"]], ["uuid", Q(uid(key))]]


def junction(p, key):
    return ["junction", ["at", N(p[0]), N(p[1])], ["diameter", 0], ["color", 0, 0, 0, 0],
            ["uuid", Q(uid(key))]]


def label(name, at, rot, key, size=1.524):
    just = {0: "left bottom", 180: "right bottom", 90: "left bottom", 270: "right bottom"}[rot]
    return ["label", Q(name), ["at", N(at[0]), N(at[1]), rot], effects(size, just), ["uuid", Q(uid(key))]]


def hlabel(name, shape, at, key, size=1.524):
    return ["hierarchical_label", Q(name), ["shape", shape], ["at", N(at[0]), N(at[1]), 0],
            effects(size, "left"), ["uuid", Q(uid(key))]]


def noconnect(p, key):
    return ["no_connect", ["at", N(p[0]), N(p[1])], ["uuid", Q(uid(key))]]


def xform(local, at, rot, mirror=""):
    """Pin offset in lib coordinates (y up) -> sheet coordinates (y down)."""
    x, y = local[0], -local[1]
    if "x" in mirror:
        y = -y
    if "y" in mirror:
        x = -x
    c, s = round(math.cos(math.radians(rot))), round(math.sin(math.radians(rot)))
    return round(at[0] + x * c + y * s, 3), round(at[1] - x * s + y * c, 3)


class Edits:
    def __init__(self, text):
        self.text = text
        self.e = []

    def replace(self, a, b, s):
        self.e.append((a, b, s))

    def delete(self, node):
        s = node.start
        while self.text[s - 1] in " \t":
            s -= 1
        if self.text[s - 1] == "\n":
            s -= 1
        self.e.append((s, node.end, ""))

    def insert(self, pos, s):
        self.e.append((pos, pos, s))

    def apply(self):
        out = self.text
        last = len(out) + 1
        for a, b, s in sorted(self.e, key=lambda t: (t[0], t[1]), reverse=True):
            assert b <= last, "overlapping edits"
            out = out[:a] + s + out[b:]
            last = a
        return out
