"""Generate the HyperFrames lyric-video project from word timings + beat grid.

usage: python build.py <words.json>
Writes lyric-video/index.html and lyric-video/compositions/{bg,lyrics,fx}.html
"""
import html
import json
import re
import sys
from pathlib import Path

PROJ = Path(".")
WORK = Path(".")
ARTIST = ""
TITLE = ""
SUBTITLE = "official lyric video"
DURATION = 0.0
CHORUS = []  # time ranges that get the heavier treatment (auto-detected from repeated lines)
SOFT = []  # quiet ranges: cinema bars + serif type
OPT = dict(grain=0.06, flashes="full", camera=True, bars=True, pulse=True, labels=True)

# every palette defines the four card themes the generator cycles through
PALETTES = {
    "ember": {
        "night": dict(g="#08080a", i="#f3eee4", a="#ff4a2e", b1="#ff4a2e", b2="#2a1cff"),
        "ember": dict(g="#ff4a2e", i="#0a0a0a", a="#ffffff", b1="#ffb08f", b2="#b01800"),
        "bone": dict(g="#ebe5d8", i="#0a0a0a", a="#e02a10", b1="#ffffff", b2="#cfc4ad"),
        "blue": dict(g="#0e1030", i="#f3eee4", a="#ffd23f", b1="#3a44ff", b2="#ff4a2e"),
    },
    "neon": {
        "night": dict(g="#05060d", i="#eef6ff", a="#00e5ff", b1="#ff2bd6", b2="#1a5cff"),
        "ember": dict(g="#ff2bd6", i="#07020a", a="#ffffff", b1="#ff9be9", b2="#8a0a72"),
        "bone": dict(g="#e9f7ff", i="#05060d", a="#d4009f", b1="#ffffff", b2="#a9dcf5"),
        "blue": dict(g="#0a1440", i="#eef6ff", a="#c6ff3d", b1="#00b7ff", b2="#ff2bd6"),
    },
    "gold": {
        "night": dict(g="#0a0907", i="#f5efe0", a="#e8b84a", b1="#b8862b", b2="#5a3a12"),
        "ember": dict(g="#e8b84a", i="#0a0907", a="#ffffff", b1="#ffe7a8", b2="#a87412"),
        "bone": dict(g="#f1ead9", i="#0a0907", a="#9a6a10", b1="#ffffff", b2="#d8cba9"),
        "blue": dict(g="#161a22", i="#f5efe0", a="#e8b84a", b1="#3d4a66", b2="#b8862b"),
    },
    "mono": {
        "night": dict(g="#070707", i="#f4f4f4", a="#ffe600", b1="#5a5a5a", b2="#2c2c2c"),
        "ember": dict(g="#ffe600", i="#070707", a="#ffffff", b1="#fff59a", b2="#c9b400"),
        "bone": dict(g="#efefef", i="#070707", a="#6b6b6b", b1="#ffffff", b2="#cfcfcf"),
        "blue": dict(g="#1c1c1c", i="#f4f4f4", a="#ffe600", b1="#6a6a6a", b2="#3a3a3a"),
    },
    "ocean": {
        "night": dict(g="#04121a", i="#eafcff", a="#2ee6c5", b1="#12a8ff", b2="#0a4d8c"),
        "ember": dict(g="#2ee6c5", i="#04121a", a="#ffffff", b1="#b6fff0", b2="#0e9a82"),
        "bone": dict(g="#e6f4f1", i="#04121a", a="#0b8f79", b1="#ffffff", b2="#b9ddd6"),
        "blue": dict(g="#0a2a4a", i="#eafcff", a="#ffb347", b1="#12a8ff", b2="#2ee6c5"),
    },
}
THEMES = PALETTES["ember"]
LIB = json.load(open(Path(__file__).resolve().parent / "templates.json", encoding="utf-8"))
TPL = dict(LIB["templates"][0])
FONTSET = LIB["fonts"]["impact"]


def _rgb(h):
    return [int(h[i : i + 2], 16) for i in (1, 3, 5)]


def _mix(a, b, t):
    x, y = _rgb(a), _rgb(b)
    return "#" + "".join(f"{round(x[k] + (y[k] - x[k]) * t):02x}" for k in range(3))


def _lum(h):
    r, g, b = _rgb(h)
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255


def palette_from(c):
    """[dark, light, a1, a2, a3] -> the four card themes."""
    d, l, a1, a2, a3 = c
    on_a1 = d if _lum(a1) > 0.4 else l
    return {
        "night": dict(g=d, i=l, a=a1, b1=a1, b2=a2),
        "ember": dict(g=a1, i=on_a1, a=("#ffffff" if on_a1 == d else a3), b1=_mix(a1, "#ffffff", 0.45), b2=_mix(a1, d, 0.4)),
        "bone": dict(g=l, i=d, a=_mix(a1, d, 0.3) if _lum(a1) > 0.45 else a1, b1="#ffffff", b2=_mix(l, a3, 0.3)),
        "blue": dict(g=_mix(d, a2, 0.35), i=l, a=(a3 if _lum(a3) > 0.45 else a1), b1=a2, b2=a1),
    }


for _name, _cols in LIB["palettes"].items():
    PALETTES.setdefault(_name, palette_from(_cols))


def font_css():
    out = []
    for role in ("black", "goth", "serif", "mono"):
        fam, wt, style, tf, sp = FONTSET[role]
        out.append(f'.f-{role}{{font-family:"{fam}";font-weight:{wt};font-style:{style};text-transform:{tf};letter-spacing:{sp}}}')
    return "\n".join(out)


def font_specs():
    return [f'{"italic " if st == "italic" else ""}{wt} 100px "{fam}"' for fam, wt, st, _, _ in FONTSET.values()]


def fam(role):
    f = FONTSET[role]
    return f'font-family:"{f[0]}";font-weight:{f[1]};font-style:{f[2]}'

STOP = set(
    "a an the and or but so if of to in on at for from with by as is it its it's i i'm i'll i've me my you your "
    "that that's this these those then than be been was were are am do don't did not no now just what when where "
    "how who all get got gotta cause until they them their we he she his her out up down into i'd can can't won't "
    "ain't had have has will would there here's here one every each".split()
)


def in_ranges(t, ranges):
    return any(a <= t < b for a, b in ranges)


# ----------------------------------------------------------------- words -> cards
def load_words(path):
    segs = json.load(open(path, encoding="utf-8"))
    words = []
    for s in segs:
        for k, w in enumerate(s["words"]):
            t = w["text"].strip()
            if not t or not re.search(r"[A-Za-z0-9]", t):
                continue
            words.append(dict(text=t, start=w["start"], end=w["end"], seg_last=(k == len(s["words"]) - 1)))
    return words


def clean(t):
    t = t.strip().strip('"')
    t = re.sub(r"[,.;:!]+$", "", t)
    return t


def phrases(words):
    """Split at punctuation, capitalised starts, gaps and segment ends."""
    out, cur = [], []
    for k, w in enumerate(words):
        cur.append(w)
        nxt = words[k + 1] if k + 1 < len(words) else None
        brk = nxt is None
        if nxt is not None:
            gap = nxt["start"] - w["end"]
            cap = nxt["text"][:1].isupper() and not re.match(r"^I(\b|')", nxt["text"])
            punct = bool(re.search(r"[,.?!]$", w["text"]))
            brk = punct or cap or gap > 0.3 or w.get("brk") or w.get("seg_last")
            if w.get("nobrk"):
                brk = False
        if brk:
            out.append(cur)
            cur = []
    return out


def to_cards(words):
    ph = phrases(words)
    # split long phrases
    split = []
    for p in ph:
        while len(p) > 7:
            h = (len(p) + 1) // 2 if len(p) <= 12 else 6
            split.append(p[:h])
            p = p[h:]
        split.append(p)
    # merge short neighbours
    cards = []
    for p in split:
        if cards:
            q = cards[-1]
            gap = p[0]["start"] - q[-1]["end"]
            chorus = in_ranges(p[0]["start"], CHORUS)
            lim = 5 if chorus else 6
            if (
                gap < 0.25
                and len(q) + len(p) <= lim
                and (p[-1]["end"] - q[0]["start"]) < 3.2
                and not q[-1].get("brk")
                and not (q[-1].get("seg_last") and not q[-1].get("nobrk"))
                and not re.search(r"[.?!]$", q[-1]["text"])
                and (len(q) <= 2 or len(p) <= 2)
            ):
                cards[-1] = q + p
                continue
        cards.append(p)
    return cards


# ----------------------------------------------------------------- layout
FORMATS = {"landscape": (1920, 1080, 1.0), "portrait": (1080, 1920, 0.6), "post": (1080, 1350, 0.66)}
W, H, CHARS = FORMATS["landscape"]  # canvas and how many characters fit a row, relative to landscape


def pack(idx, texts, max_chars):
    max_chars = max(5, round(max_chars * CHARS))
    rows, cur, n = [], [], 0
    for i in idx:
        L = len(texts[i])
        if cur and n + 1 + L > max_chars:
            rows.append(cur)
            cur, n = [], 0
        cur.append(i)
        n += L + (1 if n else 0)
    if cur:
        rows.append(cur)
    return rows


def emphasis(texts):
    best, score = len(texts) - 1, -1
    for i, t in enumerate(texts):
        core = re.sub(r"[^a-z0-9%']", "", t.lower())
        s = len(core) + (0.5 * i / max(1, len(texts)))
        if core in STOP:
            s -= 6
        if s > score:
            best, score = i, s
    return best


def row(font, w, mx, lh, idx, cls="", style="", rot=0):
    return dict(font=font, w=int(w * W / 1920), mx=mx, lh=lh, idx=idx, cls=cls, style=style, rot=rot)


def layout(kind, texts, n):
    """Return dict(align, rows, win, deco, rot, ghost) for a card."""
    idx = list(range(len(texts)))
    e = emphasis(texts)
    L = dict(align="ac", rows=[], win="rise", rot=0, ghost=None, emph=e, side=False, h=820)
    if kind == "one":
        L["rows"] = [row("f-goth", 1500, 560, 0.86, [i]) for i in idx]
        L["win"] = "slam"
    elif kind == "stack":
        L["align"] = "al" if n % 2 == 0 else "ar"
        L["rows"] = [row("f-black", 1250, 250, 0.94, r) for r in pack(idx, texts, 11)]
        L["win"] = "rise"
    elif kind == "goth":
        L["rows"] = [row("f-goth", 1536, 400, 0.88, r) for r in pack(idx, texts, 14)]
        L["win"] = "slam"
    elif kind == "tilt":
        L["align"] = "al"
        L["rot"] = -6 if n % 2 == 0 else 5
        rs = pack(idx, texts, 12)
        L["rows"] = [row("f-black", 1150, 230, 0.94, r, cls=("in-l" if k % 2 == 0 else "in-r")) for k, r in enumerate(rs)]
        L["win"] = "slide"
        L["h"] = 700
    elif kind == "mixed":
        before, after = idx[:e], idx[e + 1 :]
        rows = []
        for r in pack(before, texts, 26):
            rows.append(row("f-serif", 1300, 104, 1.16, r, cls="in-fade"))
        rows.append(row("f-goth", 1536, 500, 0.86, [e], cls="in-slam"))
        for r in pack(after, texts, 26):
            rows.append(row("f-serif", 1300, 104, 1.16, r, cls="in-fade"))
        L["rows"] = rows
        L["align"] = ["ac", "al", "ar"][n % 3]
        L["win"] = "fade"
    elif kind == "ghost":
        L["ghost"] = texts[e]
        L["rows"] = [row("f-black", 1050, 170, 0.98, r) for r in pack(idx, texts, 16)]
        L["win"] = "blur"
    elif kind == "scatter":
        offs = ["0%", "22%", "8%", "34%", "14%", "40%"]
        rots = [-3, 2, -1.5, 3, -2, 1]
        rows = []
        for k, r in enumerate(pack(idx, texts, 9)):
            big = k % 2 == (n % 2)
            if big:
                rows.append(row("f-goth", 900, 300, 0.88, r, style=f"margin-left:{offs[k % 6]}", rot=rots[k % 6]))
            else:
                rows.append(row("f-serif", 760, 120, 1.1, r, style=f"margin-left:{offs[(k + 2) % 6]}", rot=rots[(k + 3) % 6]))
        L["rows"] = rows
        L["align"] = "al"
        L["win"] = "drop"
    elif kind == "box":
        L["align"] = ["al", "ac"][n % 2]
        L["rows"] = [
            row("f-black", 1100, 180, 1.2, r, cls="box", rot=(-2 if k % 2 == 0 else 1.5))
            for k, r in enumerate(pack(idx, texts, 13))
        ]
        L["win"] = "pop"
    elif kind == "side":
        L["align"] = "ar"
        L["side"] = True
        L["rows"] = [row("f-goth", 1150, 330, 0.88, r) for r in pack(idx, texts, 12)]
        L["win"] = "flip"
    elif kind == "credits":
        cut = max(1, len(idx) // 2)
        a, b = idx[:cut], idx[cut:]
        rows = [row("f-mono", 1300, 44, 2.2, r, cls="in-fade") for r in pack(a, texts, 30)]
        rows += [row("f-serif", 1450, 200, 1.08, r, cls="in-blur") for r in pack(b, texts, 16)]
        L["rows"] = rows
        L["win"] = "fade"
    return L


VERSE_CYCLE = ["stack", "mixed", "tilt", "goth", "box", "scatter", "ghost", "side", "mixed", "stack", "goth", "tilt"]
CHORUS_CYCLE = ["mixed", "goth", "ghost", "stack", "mixed", "scatter", "goth", "box"]
SOFT_CYCLE = ["credits", "mixed", "ghost", "credits", "mixed", "goth"]
DECOS = ["ring", "bars", "grid", "disc", "frame", "none", "grid", "ring"]
VERSE_THEMES = ["night", "blue", "bone", "night", "ember", "blue"]
CHORUS_THEMES = ["ember", "night", "bone", "night"]
TRANS = ["wipeL", "iris", "wipeU", "zoom", "wipeR", "whip", "wipeD", "zoom"]


def build_cards(words, beats):
    groups = to_cards(words)
    cards = []
    theme = None
    run = 0
    ti = {"v": 0, "c": 0}
    prev_kind = None
    prev_section = None
    for n, g in enumerate(groups):
        texts = [clean(w["text"]) for w in g]
        t0, t1 = g[0]["start"], g[-1]["end"]
        chorus = in_ranges(t0, CHORUS)
        soft = in_ranges(t0, SOFT)
        section = "soft" if soft else ("chorus" if chorus else "verse")
        gap_before = t0 - (cards[-1]["t1"] if cards else 0)
        # theme runs
        new_theme = theme is None or section != prev_section or run >= (3 if chorus else 4) or gap_before > 2.0
        if new_theme:
            if soft:
                theme = ["night", "blue"][ti["c"] % 2]
                ti["c"] += 1
            elif chorus:
                theme = CHORUS_THEMES[ti["c"] % len(CHORUS_THEMES)]
                ti["c"] += 1
            else:
                theme = VERSE_THEMES[ti["v"] % len(VERSE_THEMES)]
                ti["v"] += 1
            run = 0
        run += 1
        # layout kind
        base = LIB["cycles"][TPL["cycle"]]
        cyc = SOFT_CYCLE if soft else (base[2:] + base[:2] if chorus else base)
        if len(texts) <= 2 and sum(len(t) for t in texts) <= 12:
            kind = "one"
        else:
            kind = cyc[n % len(cyc)]
            if kind == prev_kind:
                kind = cyc[(n + 1) % len(cyc)]
            if kind == "scatter" and len(texts) > 5:
                kind = "stack"
            if kind == "credits" and len(texts) < 3:
                kind = "goth"
        prev_kind, prev_section = kind, section
        L = layout(kind, texts, n)
        L["h"] = int(L["h"] * H / 1080)
        # transition
        if n == 0 or gap_before > 1.2:
            tr = "fadein"
        elif new_theme:
            _tr = LIB["trans"][TPL["trans"]]
            tr = _tr[n % len(_tr)]
        else:
            tr = "cut"
        pre = {"cut": 0.07, "fadein": 0.3}.get(tr, 0.24)
        if tr not in ("cut", "fadein") and gap_before < 0.05 and cards and (t0 - cards[-1]["words"][-1]["start"]) < 0.3:
            tr, pre = "cut", 0.07
        dur_est = t1 - t0
        if soft:
            cam = ["dollyIn", "orbitL", "crane", "orbitR", "dollyOut"][n % 5]
        elif chorus:
            cam = ["swing", "dollyIn", "orbitR", "crane", "orbitL", "dollyOut"][n % 6] if dur_est > 1.2 else ["orbitL", "orbitR"][n % 2]
        else:
            cam = ["push", "orbitL", "dollyIn", "push", "orbitR", "crane", "dollyOut"][n % 7]
        if L["rot"]:
            cam = "push" if n % 2 else "dollyIn"
        _cams = LIB["cams"][TPL["cam"]]
        if cam not in _cams:
            cam = _cams[n % len(_cams)]
        _decos = LIB["decos"][TPL["deco"]]
        if TPL.get("win") and kind not in ("mixed", "credits"):
            L["win"] = TPL["win"]
        cards.append(
            dict(cam=cam, n=n, words=g, texts=texts, t0=t0, t1=t1, theme=theme, kind=kind, L=L, tr=tr, pre=pre,
                 new_theme=new_theme, section=section, deco=_decos[(n * 3 + len(texts)) % len(_decos)])
        )
    # card windows
    for k, c in enumerate(cards):
        c["start"] = max(0.0, c["t0"] - c["pre"])
        nxt = cards[k + 1] if k + 1 < len(cards) else None
        hold_end = c["t1"] + 1.1
        if nxt is not None and nxt["t0"] - c["t1"] < 1.6:
            c["end"] = nxt["t0"] + 0.02  # covered by the next card
            c["exit"] = False
        else:
            c["end"] = min(hold_end, DURATION - 0.05, (nxt["t0"] - nxt["pre"]) if nxt else 1e9)
            c["exit"] = True
        c["end"] = max(c["end"], c["start"] + 0.3)
    return cards


# ----------------------------------------------------------------- html
def esc(s):
    return html.escape(s, quote=True)


def tc(t):
    m, s = divmod(t, 60)
    return f"{int(m):02d}:{int(s):02d}:{int((s % 1) * 30):02d}"


def card_html(c, total, off=0.0):
    th = THEMES[c["theme"]]
    L = c["L"]
    cid = f"c{c['n']}"
    var = ";".join(f"--{k}:{v}" for k, v in th.items())
    rows_html = []
    for r in L["rows"]:
        spans = []
        for i in r["idx"]:
            w = c["words"][i]
            cls = "w" + (" acc" if i == L["emph"] and len(c["texts"]) > 1 else "")
            spans.append(f'<span class="{cls}" id="{cid}-w{i}" data-t="{w["start"] - off:.3f}">{esc(c["texts"][i])}</span>')
        st = f' style="{r["style"]}"' if r["style"] else ""
        rows_html.append(
            f'<div class="row {r["font"]} {r["cls"]}" data-w="{r["w"]}" data-max="{r["mx"]}" data-lh="{r["lh"]}" '
            f'data-rot="{r["rot"]}"{st}>' + "".join(spans) + "</div>"
        )
    deco = ""
    d = c["deco"]
    if L["ghost"]:
        deco += f'<div class="ghost f-goth" data-layout-ignore>{esc(L["ghost"])}</div>'
    elif d == "ring":
        deco += '<div class="ring" data-layout-ignore></div>'
    elif d == "bars":
        deco += '<div class="bars" data-layout-ignore></div>'
    elif d == "grid":
        deco += '<div class="grid" data-layout-ignore></div>'
    elif d == "disc":
        deco += '<div class="disc" data-layout-ignore></div>'
    elif d == "frame":
        deco += '<div class="frame" data-layout-ignore></div>'
    side = f'<div class="side f-mono" data-layout-ignore>{esc(" / ".join(x for x in (ARTIST, TITLE) if x))}</div>' if L["side"] else ""
    mini = "" if not OPT["labels"] else (
        f'<div class="mini tl" data-layout-ignore>{esc(ARTIST)}</div>'
        f'<div class="mini tr" data-layout-ignore>{esc(TITLE)}</div>'
        f'<div class="mini bl" data-layout-ignore>{tc(c["t0"])}</div>'
        f'<div class="mini br" data-layout-ignore>{c["n"] + 1:02d} / {total:02d}</div>'
    )
    return (
        f'<div id="{cid}" class="clip card" data-start="{c["start"] - off:.3f}" data-duration="{c["end"] - c["start"]:.3f}" '
        f'data-track-index="{c["n"] % 2}" data-tr="{c["tr"]}" data-cam="{c["cam"]}" data-win="{L["win"]}" data-rot="{L["rot"]}" '
        f'data-exit="{int(c["exit"])}" data-i="{th["i"]}" data-a="{th["a"]}" data-kind="{c["kind"]}" '
        f'data-layout-allow-overlap style="z-index:{c["n"] + 1}">'
        f'<div class="in" style="{var}">'
        f'<div class="bgp"><div class="blob b1" style="background-image:url(assets/blob-{th["b1"][1:]}.png)"></div>'
        f'<div class="blob b2" style="background-image:url(assets/blob-{th["b2"][1:]}.png)"></div>{deco}</div>'
        f'{mini}{side}'
        f'<div class="cam"><div class="push"><div class="blk {L["align"]}" data-h="{L["h"]}">'
        + "".join(rows_html)
        + "</div></div></div></div></div>"
    )


LYRICS_CSS = """
#root{position:absolute;inset:0;overflow:hidden}
.ly-stage{position:absolute;inset:0}
.card{position:absolute;inset:0;overflow:hidden}
.in{position:absolute;inset:0;background:var(--g);color:var(--i);overflow:hidden}
.bgp{position:absolute;inset:0}
.blob{position:absolute;width:1300px;height:1300px;border-radius:50%}
.blob{background-size:100% 100%;background-repeat:no-repeat}
.blob.b1{left:-300px;top:-420px;opacity:.5}
.blob.b2{left:1000px;top:260px;opacity:.55}
.ghost{position:absolute;left:-60px;top:120px;font-size:880px;line-height:1;white-space:nowrap;color:transparent;-webkit-text-stroke:3px var(--i);opacity:.2}
.ring{position:absolute;left:1060px;top:-140px;width:980px;height:980px;border-radius:50%;border:6px dashed var(--a);opacity:.5}
.bars{position:absolute;left:-400px;top:-800px;width:2800px;height:2800px;background:repeating-linear-gradient(90deg,var(--b2) 0 70px,transparent 70px 260px);opacity:.32}
.grid{position:absolute;left:-200px;top:-200px;width:2400px;height:1600px;background-image:linear-gradient(var(--i) 2px,transparent 2px),linear-gradient(90deg,var(--i) 2px,transparent 2px);background-size:120px 120px;opacity:.1}
.disc{position:absolute;left:1180px;top:420px;width:820px;height:820px;border-radius:50%;background:var(--b2);opacity:.75}
.frame{position:absolute;left:70px;top:40px;right:70px;bottom:40px;border:2px solid var(--i);opacity:.35}
.mini{position:absolute;__MONOFAM__;font-size:20px;letter-spacing:.24em;text-transform:uppercase;opacity:.7;white-space:nowrap}
.mini.tl{left:100px;top:60px}.mini.tr{right:100px;top:60px}.mini.bl{left:100px;bottom:60px}.mini.br{right:100px;bottom:60px}
.side{position:absolute;left:150px;top:880px;font-size:24px;white-space:nowrap;opacity:.8}
.cam,.push{position:absolute;inset:0}
.blk{position:absolute;left:192px;right:192px;top:108px;bottom:108px;display:flex;flex-direction:column;justify-content:center}
.blk.al{align-items:flex-start}.blk.ac{align-items:center}.blk.ar{align-items:flex-end}
.row{white-space:nowrap;display:block;font-size:100px}
.w{display:inline-block;margin-right:.24em;opacity:0}
.w:last-child{margin-right:0}
__FONTCSS__
.w.acc{color:var(--a)}
.row.box .w{background:var(--i);color:var(--g);padding:.04em .18em .08em;margin-right:.1em}
.row.box .w.acc{background:var(--a);color:var(--g)}
.ly-measure{position:absolute;left:0;top:-4000px;visibility:hidden;white-space:nowrap;font-size:100px}
"""

LYRICS_JS = r"""
(async function () {
  const FONTS = __FONTS__;
  try { await Promise.all(FONTS.map((f) => document.fonts.load(f))); } catch (e) {}
  const BEATS = __BEATS__;
  const PULSE = __PULSE__;
  const stage = document.getElementById("__CID__-stage");
  const meas = document.getElementById("__CID__-measure");
  const tl = gsap.timeline({ paused: true });
  const LEAD = 0.05;

  // ---- fit every row to its target width, then the block to its height
  stage.querySelectorAll(".blk").forEach((blk) => {
    const rows = Array.from(blk.querySelectorAll(".row"));
    const sizes = rows.map((r) => {
      meas.innerHTML = '<div class="' + r.className + '" style="display:inline-block;font-size:100px">' + r.innerHTML + "</div>";
      const w = meas.firstChild.getBoundingClientRect().width || 1;
      return Math.min(+r.dataset.max, (100 * +r.dataset.w) / w);
    });
    const total = sizes.reduce((s, fs, k) => s + fs * +rows[k].dataset.lh, 0);
    const k = Math.min(1, +blk.dataset.h / total);
    rows.forEach((r, i) => {
      r.style.fontSize = (sizes[i] * k).toFixed(1) + "px";
      r.style.lineHeight = r.dataset.lh;
    });
  });
  meas.innerHTML = "";

  const WIN = {
    rise: (el, t) => tl.fromTo(el, { opacity: 0, y: 70, filter: "blur(8px)" }, { opacity: 1, y: 0, filter: "blur(0px)", duration: 0.22, ease: "power3.out" }, t),
    slam: (el, t) => tl.fromTo(el, { opacity: 0, scale: 1.7 }, { opacity: 1, scale: 1, duration: 0.15, ease: "power4.out" }, t),
    slideL: (el, t) => tl.fromTo(el, { opacity: 0, x: -180, skewX: -14 }, { opacity: 1, x: 0, skewX: 0, duration: 0.22, ease: "power4.out" }, t),
    slideR: (el, t) => tl.fromTo(el, { opacity: 0, x: 180, skewX: 14 }, { opacity: 1, x: 0, skewX: 0, duration: 0.22, ease: "power4.out" }, t),
    fade: (el, t) => tl.fromTo(el, { opacity: 0, y: 16 }, { opacity: 1, y: 0, duration: 0.28, ease: "power2.out" }, t),
    blur: (el, t) => tl.fromTo(el, { opacity: 0, scale: 1.14, filter: "blur(22px)" }, { opacity: 1, scale: 1, filter: "blur(0px)", duration: 0.3, ease: "power2.out" }, t),
    drop: (el, t) => tl.fromTo(el, { opacity: 0, y: -90, rotation: -6 }, { opacity: 1, y: 0, rotation: 0, duration: 0.28, ease: "back.out(2)" }, t),
    pop: (el, t) => tl.fromTo(el, { opacity: 0, scale: 0.55 }, { opacity: 1, scale: 1, duration: 0.2, ease: "back.out(2.4)" }, t),
    type: (el, t) => tl.fromTo(el, { opacity: 0 }, { opacity: 1, duration: 0.02, ease: "none" }, t),
    swingin: (el, t) => tl.fromTo(el, { opacity: 0, rotation: -22, y: 40, transformOrigin: "0% 100%" }, { opacity: 1, rotation: 0, y: 0, duration: 0.3, ease: "back.out(2.2)" }, t),
    zoomout: (el, t) => tl.fromTo(el, { opacity: 0, scale: 0.25, filter: "blur(10px)" }, { opacity: 1, scale: 1, filter: "blur(0px)", duration: 0.26, ease: "power3.out" }, t),
    flip: (el, t) => tl.fromTo(el, { opacity: 0, rotationX: -85, transformPerspective: 700, transformOrigin: "50% 100%" }, { opacity: 1, rotationX: 0, duration: 0.26, ease: "power3.out" }, t),
  };

  Array.from(stage.querySelectorAll(".card")).forEach((card, n) => {
    const s = +card.dataset.start, d = +card.dataset.duration, e = s + d;
    const inn = card.querySelector(".in"), cam = card.querySelector(".cam"), push = card.querySelector(".push");
    const tr = card.dataset.tr, rot = +card.dataset.rot;
    const q = (sel) => card.querySelector(sel);

    // transition in
    if (tr === "wipeL") tl.fromTo(inn, { clipPath: "inset(0% 0% 0% 100%)" }, { clipPath: "inset(0% 0% 0% 0%)", duration: 0.26, ease: "power3.inOut" }, s);
    else if (tr === "wipeR") tl.fromTo(inn, { clipPath: "inset(0% 100% 0% 0%)" }, { clipPath: "inset(0% 0% 0% 0%)", duration: 0.26, ease: "power3.inOut" }, s);
    else if (tr === "wipeU") tl.fromTo(inn, { clipPath: "inset(100% 0% 0% 0%)" }, { clipPath: "inset(0% 0% 0% 0%)", duration: 0.26, ease: "power3.inOut" }, s);
    else if (tr === "wipeD") tl.fromTo(inn, { clipPath: "inset(0% 0% 100% 0%)" }, { clipPath: "inset(0% 0% 0% 0%)", duration: 0.26, ease: "power3.inOut" }, s);
    else if (tr === "iris") tl.fromTo(inn, { clipPath: "circle(0% at 50% 50%)" }, { clipPath: "circle(80% at 50% 50%)", duration: 0.3, ease: "power2.in" }, s);
    else if (tr === "zoom") {
      tl.fromTo(inn, { opacity: 0 }, { opacity: 1, duration: 0.1, ease: "none" }, s + 0.1);
      tl.fromTo(cam, { scale: 1.7, filter: "blur(16px)" }, { scale: 1, filter: "blur(0px)", duration: 0.34, ease: "power3.out" }, s + 0.1);
    } else if (tr === "whip") {
      tl.fromTo(inn, { opacity: 0 }, { opacity: 1, duration: 0.08, ease: "none" }, s + 0.1);
      tl.fromTo(cam, { x: 700, skewX: -16, filter: "blur(14px)" }, { x: 0, skewX: 0, filter: "blur(0px)", duration: 0.3, ease: "power4.out" }, s + 0.1);
    } else if (tr === "fadein") tl.fromTo(inn, { opacity: 0 }, { opacity: 1, duration: 0.3, ease: "power1.out" }, s);

    // slow camera push + tilt for the life of the card
    // 3D camera: orbit to the sides, dolly in and out, crane, swing back and forth
    const zin = n % 2 === 0, cm = card.dataset.cam;
    const ce = d < 1.5 ? "power2.out" : "sine.inOut";
    gsap.set(cam, { perspective: 1100 });
    const O = { rotation: rot, transformOrigin: "50% 50%" };
    const mv = (a, b, ease) => tl.fromTo(push, Object.assign({}, O, a), Object.assign({}, O, b, { duration: d, ease: ease || ce }), s);
    if (cm === "orbitL") mv({ rotationY: -26, rotationX: 4, z: -160, x: -70 }, { rotationY: 14, rotationX: -2, z: 40, x: 50 });
    else if (cm === "orbitR") mv({ rotationY: 26, rotationX: -4, z: -160, x: 70 }, { rotationY: -14, rotationX: 2, z: 40, x: -50 });
    else if (cm === "dollyIn") mv({ z: -560, rotationX: 10, rotationY: zin ? -8 : 8 }, { z: 70, rotationX: 0, rotationY: 0 });
    else if (cm === "dollyOut") mv({ z: 190, rotationY: zin ? 6 : -6 }, { z: -300, rotationY: zin ? -6 : 6 });
    else if (cm === "crane") mv({ rotationX: 30, y: 110, z: -200 }, { rotationX: -8, y: -24, z: 20 });
    else if (cm === "swing") {
      tl.fromTo(push, Object.assign({}, O, { rotationY: -22, z: -120, x: -60 }), Object.assign({}, O, { rotationY: 20, z: 30, x: 60, duration: d * 0.5, ease: "sine.inOut" }), s);
      tl.to(push, { rotationY: -12, z: -40, x: -30, duration: d * 0.5, ease: "sine.inOut" }, s + d * 0.5);
    } else mv({ scale: zin ? 1 : 1.07, x: zin ? -14 : 14 }, { scale: zin ? 1.07 : 1, x: zin ? 14 : -14 }, "none");

    // moving imagery
    const dx = n % 2 ? 1 : -1;
    tl.fromTo(q(".b1"), { x: -160 * dx, y: 40 }, { x: 260 * dx, y: -60, duration: d, ease: "none" }, s);
    tl.fromTo(q(".b2"), { x: 200 * dx, y: -80 }, { x: -260 * dx, y: 90, duration: d, ease: "none" }, s);
    const ghost = q(".ghost"), ring = q(".ring"), bars = q(".bars"), grid = q(".grid"), disc = q(".disc"), frame = q(".frame");
    if (ghost) tl.fromTo(ghost, { x: dx > 0 ? -420 : 80 }, { x: dx > 0 ? 80 : -420, duration: d, ease: "none" }, s);
    if (ring) tl.fromTo(ring, { rotation: 0, scale: 0.8 }, { rotation: 50 * dx, scale: 1.12, duration: d, ease: "none" }, s);
    if (bars) tl.fromTo(bars, { rotation: 24, x: -260 * dx }, { rotation: 24, x: 260 * dx, duration: d, ease: "none" }, s);
    if (grid) tl.fromTo(grid, { x: 0, y: 0, rotation: -4 }, { x: -120 * dx, y: -120, rotation: -4, duration: d, ease: "none" }, s);
    if (disc) tl.fromTo(disc, { x: 160 * dx, y: 120, scale: 0.9 }, { x: -120 * dx, y: -60, scale: 1.08, duration: d, ease: "none" }, s);
    if (frame) tl.fromTo(frame, { scale: 1.04 }, { scale: 0.98, duration: d, ease: "none" }, s);

    // row rotations (static) and the words, each landing on its sung time
    const ink = card.dataset.i, acc = card.dataset.a, win = card.dataset.win;
    card.querySelectorAll(".row").forEach((r) => {
      const rr = +r.dataset.rot;
      if (rr) gsap.set(r, { rotation: rr });
      let style = win;
      if (r.classList.contains("in-slam")) style = "slam";
      else if (r.classList.contains("in-fade")) style = "fade";
      else if (r.classList.contains("in-blur")) style = "blur";
      else if (win === "slide" || !WIN[win]) style = r.classList.contains("in-r") ? "slideR" : "slideL";
      const box = r.classList.contains("box");
      r.querySelectorAll(".w").forEach((w) => {
        const t = Math.max(s + 0.01, +w.dataset.t - LEAD);
        WIN[style](w, t);
        if (!box && !w.classList.contains("acc")) tl.fromTo(w, { color: acc }, { color: ink, duration: 0.4, ease: "power1.out" }, t + 0.12);
      });
    });

    // exit when nothing covers the card
    if (card.dataset.exit === "1") {
      tl.to(inn, { opacity: 0, duration: 0.3, ease: "power2.in" }, e - 0.32);
      tl.set(inn, { opacity: 0 }, e - 0.01);
    }
  });

  // beat pulse on the whole stage in the loud sections
  PULSE.forEach((b) => tl.fromTo(stage, { scale: 1.022 }, { scale: 1, duration: 0.3, ease: "power2.out" }, b));

  window.__timelines["__CID__"] = tl;
})();
"""


def lyrics_html(cards, beats, cid, off, total):
    pulse = [
        round(b - off, 3)
        for b in beats
        if in_ranges(b, CHORUS) and not in_ranges(b, SOFT) and b < DURATION - 1
        and any(c["start"] <= b < c["end"] - 0.3 for c in cards)
    ]
    if not OPT["pulse"]:
        pulse = []
    js = LYRICS_JS.replace("__FONTS__", json.dumps(font_specs())).replace("__BEATS__", "[]").replace("__PULSE__", json.dumps(pulse)).replace("__CID__", cid)
    body = "\n".join(card_html(c, total, off) for c in cards)
    return (
        "<template>\n<style>" + LYRICS_CSS.replace("__FONTCSS__", font_css()).replace("__MONOFAM__", fam("mono")) + "</style>\n"
        f'<div id="root" data-composition-id="{cid}" data-width="1920" data-height="1080">\n'
        f'<div id="{cid}-stage" class="ly-stage">\n' + body + "\n</div>\n"
        f'<div id="{cid}-measure" class="ly-measure" data-layout-ignore></div>\n'
        "</div>\n<script>" + js + "</script>\n</template>\n"
    )


def chunk_cards(cards, size=6):
    chunks, cur = [], []
    for c in cards:
        if cur and len(cur) >= size and c["new_theme"]:
            chunks.append(cur)
            cur = []
        cur.append(c)
    if cur:
        chunks.append(cur)
    return chunks


# ----------------------------------------------------------------- background (idle) layer
BG_HTML = r"""<template>
<style>
#root{position:absolute;inset:0;overflow:hidden;background:#08080a;color:#f3eee4}
#bg-b1,#bg-b2{position:absolute;width:1500px;height:1500px;border-radius:50%}
#bg-b1{left:-400px;top:-500px;background:radial-gradient(closest-side,#ff4a2e,transparent);opacity:.42}
#bg-b2{left:900px;top:160px;background:radial-gradient(closest-side,#2a1cff,transparent);opacity:.5}
#bg-ring{position:absolute;left:560px;top:140px;width:800px;height:800px;border-radius:50%;border:4px solid #f3eee4;opacity:.25}
#bg-ring2{position:absolute;left:410px;top:-10px;width:1100px;height:1100px;border-radius:50%;border:2px dashed #ff4a2e;opacity:.5}
.bg-title{position:absolute;inset:0}.bg-tin{position:absolute;left:0;right:0;top:400px;text-align:center}
.bg-artist{__MONOFAM__;font-size:34px;letter-spacing:.9em;text-transform:uppercase;padding-left:.9em}
.bg-song{__GOTHFAM__;font-size:__TSIZE__px;white-space:nowrap;line-height:1;text-transform:uppercase;letter-spacing:.01em;margin-top:18px}
.bg-sub{__SERIFFAM__;font-size:44px;margin-top:10px;color:#ff4a2e}
</style>
<div id="root" data-composition-id="bg" data-width="1920" data-height="1080">
  <div id="bg-b1" data-layout-ignore></div>
  <div id="bg-b2" data-layout-ignore></div>
  <div id="bg-ring2" data-layout-ignore></div>
  <div id="bg-ring" data-layout-ignore></div>
__TITLES__
</div>
<script>
(function () {
  const D = __DUR__, BEATS = __BEATS__;
  const tl = gsap.timeline({ paused: true });
  tl.fromTo("#bg-b1", { x: -200, y: 0 }, { x: 700, y: 300, duration: D, ease: "sine.inOut" }, 0);
  tl.fromTo("#bg-b2", { x: 200, y: 100 }, { x: -800, y: -300, duration: D, ease: "sine.inOut" }, 0);
  tl.fromTo("#bg-ring2", { rotation: 0 }, { rotation: 720, duration: D, ease: "none" }, 0);
  BEATS.forEach((b, k) => {
    tl.fromTo("#bg-ring", { scale: 1.12, opacity: 0.6 }, { scale: 1, opacity: 0.25, duration: 0.42, ease: "power2.out" }, b);
    if (k % 4 === 0) tl.fromTo(".bg-song", { scale: 1.04 }, { scale: 1, duration: 0.4, ease: "power2.out" }, b);
  });
  __TW__.forEach((w, k) => {
    if (w[0] > 0.5) tl.fromTo("#bg-t" + k + "-in", { opacity: 0, scale: 1.1, filter: "blur(14px)" }, { opacity: 1, scale: 1, filter: "blur(0px)", duration: 0.5, ease: "power3.out" }, w[0]);
    else tl.fromTo("#bg-t" + k + "-in", { scale: 1.06 }, { scale: 1, duration: 2, ease: "power2.out" }, 0);
  });
  tl.to("#bg-root-fade", { duration: 0.01 }, 0);
  window.__timelines["bg"] = tl;
})();
</script>
</template>
"""

# ----------------------------------------------------------------- fx layer
FX_HTML = r"""<template>
<style>
#root{position:absolute;inset:0;overflow:hidden;pointer-events:none}
.fxl{position:absolute;inset:0;opacity:0}
#fx-white{background:#fff}
#fx-acc{background:#ff4a2e}
#fx-inv{background:#fff;mix-blend-mode:difference}
#fx-leak{position:absolute;left:-1600px;top:-300px;width:1500px;height:1700px;opacity:0;mix-blend-mode:screen;background:radial-gradient(closest-side,rgba(255,170,90,.95),rgba(255,74,46,.55) 45%,transparent 72%)}
#fx-leak2{position:absolute;left:1900px;top:-500px;width:1300px;height:1900px;opacity:0;mix-blend-mode:screen;background:radial-gradient(closest-side,rgba(255,240,200,.9),rgba(255,120,60,.5) 50%,transparent 74%)}
#fx-grain{position:absolute;left:-256px;top:-256px;width:2432px;height:1592px;background:url(assets/grain.png);opacity:.06;mix-blend-mode:overlay}
#fx-vig{position:absolute;inset:0;background:radial-gradient(ellipse at 50% 50%,transparent 55%,rgba(0,0,0,.32) 100%)}
#fx-barT,#fx-barB{position:absolute;left:0;right:0;height:96px;background:#000}
#fx-barT{top:-96px}#fx-barB{bottom:-96px}
#fx-black{position:absolute;inset:0;background:#000;opacity:0}
</style>
<div id="root" data-composition-id="fx" data-width="1920" data-height="1080">
  <div id="fx-vig" data-layout-ignore></div>
  <div id="fx-leak" data-layout-ignore></div>
  <div id="fx-leak2" data-layout-ignore></div>
  <div id="fx-grain" data-layout-ignore></div>
  <div id="fx-white" class="fxl" data-layout-ignore></div>
  <div id="fx-acc" class="fxl" data-layout-ignore></div>
  <div id="fx-inv" class="fxl" data-layout-ignore></div>
  <div id="fx-barT" data-layout-ignore></div>
  <div id="fx-barB" data-layout-ignore></div>
  <div id="fx-black" data-layout-ignore></div>
</div>
<script>
(function () {
  const D = __DUR__, EV = __EVENTS__, BARS = __BARS__;
  const tl = gsap.timeline({ paused: true });
  const F = 1 / 30;
  const flash = (id, t, a, d) => { tl.set(id, { opacity: a }, t); tl.to(id, { opacity: 0, duration: d, ease: "power2.out" }, t + F); };
  EV.forEach((e) => {
    if (e.k === "white") flash("#fx-white", e.t, 0.85, 0.24);
    else if (e.k === "soft") flash("#fx-white", e.t, 0.35, 0.3);
    else if (e.k === "acc") flash("#fx-acc", e.t, 0.8, 0.26);
    else if (e.k === "inv") { tl.set("#fx-inv", { opacity: 1 }, e.t); tl.set("#fx-inv", { opacity: 0 }, e.t + 2 * F); }
    else if (e.k === "strobe") { [0, 3, 6].forEach((f) => { tl.set("#fx-white", { opacity: 0.8 }, e.t + f * F); tl.set("#fx-white", { opacity: 0 }, e.t + (f + 1.5) * F); }); }
    else if (e.k === "leak") { tl.fromTo("#fx-leak", { x: 0, opacity: 0.9 }, { x: 3600, opacity: 0.9, duration: 1.1, ease: "power1.inOut" }, e.t - 0.3); tl.set("#fx-leak", { opacity: 0 }, e.t + 0.82); }
    else if (e.k === "leak2") { tl.fromTo("#fx-leak2", { x: 0, opacity: 0.85 }, { x: -3400, opacity: 0.85, duration: 1.2, ease: "power1.inOut" }, e.t - 0.3); tl.set("#fx-leak2", { opacity: 0 }, e.t + 0.92); }
  });
  // film grain: jump between offsets every 2 frames
  const g = gsap.timeline({ repeat: Math.floor(D / (16 * F)) });
  [[0,0],[-97,-41],[-201,-133],[-58,-222],[-150,-12],[-233,-87],[-19,-170],[-122,-249]].forEach((p, k) => g.set("#fx-grain", { x: p[0], y: p[1] }, k * 2 * F));
  g.set("#fx-grain", { x: 0, y: 0 }, 16 * F);
  tl.add(g, 0);
  // cinema bars in the soft sections
  BARS.forEach((b) => {
    tl.to(["#fx-barT"], { y: 96, duration: 0.6, ease: "power3.out" }, b[0]);
    tl.to(["#fx-barB"], { y: -96, duration: 0.6, ease: "power3.out" }, b[0]);
    tl.to(["#fx-barT"], { y: 0, duration: 0.3, ease: "power3.in" }, b[1] - 0.3);
    tl.to(["#fx-barB"], { y: 0, duration: 0.3, ease: "power3.in" }, b[1] - 0.3);
  });
  tl.to("#fx-black", { opacity: 1, duration: 1.6, ease: "power1.in" }, D - 1.7);
  window.__timelines["fx"] = tl;
})();
</script>
</template>
"""


def fx_events(cards, beats):
    ev = []
    for c in cards:
        t = c["t0"]
        if c["section"] == "soft":
            if c["new_theme"]:
                ev.append(dict(t=c["start"] + 0.1, k="leak"))
            continue
        if c["new_theme"]:
            if c["section"] == "chorus":
                ev.append(dict(t=t, k="strobe" if c["n"] % 2 else "white"))
                ev.append(dict(t=t, k="leak2" if c["n"] % 2 else "leak"))
            else:
                ev.append(dict(t=t, k=["white", "acc", "soft"][c["n"] % 3]))
        elif c["kind"] == "one":
            ev.append(dict(t=t, k="white"))
        elif c["n"] % 3 == 0:
            ev.append(dict(t=t, k="inv"))
        elif c["n"] % 3 == 1 and c["section"] == "chorus":
            ev.append(dict(t=t, k="soft"))
    ev = [e for e in ev if 0.3 < e["t"] < DURATION - 2]
    return ev


INDEX_HTML = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ margin: 0; width: 1920px; height: 1080px; overflow: hidden; background: #08080a; }}
      #root {{ position: relative; width: 1920px; height: 1080px; overflow: hidden; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{D}" data-width="1920" data-height="1080">
      <div id="bg" data-composition-id="bg" data-composition-src="compositions/bg.html" data-start="0" data-duration="{D}" data-track-index="1" data-track-kind="graphics" data-width="1920" data-height="1080" style="z-index:1"></div>
{HOSTS}
      <div id="fx" data-composition-id="fx" data-composition-src="compositions/fx.html" data-start="0" data-duration="{D}" data-track-index="4" data-track-kind="graphics" data-width="1920" data-height="1080" style="z-index:90"></div>
      <audio id="music" class="clip" src="assets/song.mp3" data-start="0" data-duration="{D}" data-track-index="5" data-volume="1" data-timeline-role="music"></audio>
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
"""


def make_grain():
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(7)
    a = rng.integers(0, 256, (256, 256), dtype=np.uint8)
    Image.fromarray(a, "L").convert("RGB").save(PROJ / "assets" / "grain.png")


def make_blobs():
    import numpy as np
    from PIL import Image

    y, x = np.mgrid[0:400, 0:400]
    r = np.hypot(x - 199.5, y - 199.5) / 200
    alpha = (np.clip(1 - r, 0, 1) ** 1.7 * 255).astype(np.uint8)
    cols = {t[k] for t in THEMES.values() for k in ("b1", "b2")} | {"#ff4a2e", "#2a1cff", "#ffaa5a", "#fff0c8"}
    for c in cols:
        rgb = [int(c[i : i + 2], 16) for i in (1, 3, 5)]
        im = np.zeros((400, 400, 4), dtype=np.uint8)
        im[..., :3] = rgb
        im[..., 3] = alpha
        Image.fromarray(im, "RGBA").save(PROJ / "assets" / f"blob-{c[1:]}.png")


def apply_format():
    """Re-seat everything that was authored for 1920x1080 onto the chosen canvas."""
    if (W, H) == (1920, 1080):
        return
    swaps = [
        ('data-width="1920" data-height="1080"', f'data-width="{W}" data-height="{H}"'),
        ("width=1920, height=1080", f"width={W}, height={H}"),
        ("width: 1920px; height: 1080px", f"width: {W}px; height: {H}px"),
        # lyric cards
        (".blob.b2{left:1000px;top:260px", f".blob.b2{{left:{W - 920}px;top:{H - 820}px"),
        ("left:-60px;top:120px;font-size:880px", f"left:-60px;top:{int((H - min(W, H) * 0.9) / 2)}px;font-size:{int(min(W, H) * 0.9)}px"),
        (".ring{position:absolute;left:1060px;top:-140px", f".ring{{position:absolute;left:{W - 860}px;top:-140px"),
        ("left:-400px;top:-800px;width:2800px;height:2800px", f"left:{int((W - 3200) / 2)}px;top:{int((H - 3200) / 2)}px;width:3200px;height:3200px"),
        ("left:-200px;top:-200px;width:2400px;height:1600px", f"left:-200px;top:-200px;width:{W + 480}px;height:{H + 520}px"),
        (".disc{position:absolute;left:1180px;top:420px", f".disc{{position:absolute;left:{W - 640}px;top:{H - 700}px"),
        (".side{position:absolute;left:150px;top:880px", f".side{{position:absolute;left:{int(W * 0.1)}px;top:{H - 190}px"),
        ("left:192px;right:192px;top:108px;bottom:108px", f"left:{int(W * 0.1)}px;right:{int(W * 0.1)}px;top:{int(H * 0.1)}px;bottom:{int(H * 0.1)}px"),
        (".mini.tl{left:100px;top:60px}.mini.tr{right:100px;top:60px}.mini.bl{left:100px;bottom:60px}.mini.br{right:100px;bottom:60px}",
         ".mini{max-width:44%;overflow:hidden}.mini.tl{left:60px;top:70px}.mini.tr{right:60px;top:70px}.mini.bl{left:60px;bottom:70px}.mini.br{right:60px;bottom:70px}"),
        # idle title plate
        ("#bg-b2{left:900px;top:160px", f"#bg-b2{{left:{W - 1020}px;top:{H - 920}px"),
        ("#bg-ring{position:absolute;left:560px;top:140px", f"#bg-ring{{position:absolute;left:{int((W - 800) / 2)}px;top:{int((H - 800) / 2)}px"),
        ("#bg-ring2{position:absolute;left:410px;top:-10px", f"#bg-ring2{{position:absolute;left:{int((W - 1100) / 2)}px;top:{int((H - 1100) / 2)}px"),
        (".bg-tin{position:absolute;left:0;right:0;top:400px", f".bg-tin{{position:absolute;left:0;right:0;top:{int(H / 2 - 140)}px"),
        ("letter-spacing:.9em;text-transform:uppercase;padding-left:.9em", "letter-spacing:.5em;text-transform:uppercase;padding-left:.5em"),
        # effects
        ("width:2432px;height:1592px", f"width:{W + 512}px;height:{H + 512}px"),
        ("#fx-leak2{position:absolute;left:1900px;top:-500px;width:1300px;height:1900px", f"#fx-leak2{{position:absolute;left:{W - 20}px;top:-300px;width:1300px;height:{H + 600}px"),
        ("left:-1600px;top:-300px;width:1500px;height:1700px", f"left:-1600px;top:-300px;width:1500px;height:{H + 600}px"),
    ]
    for f in [PROJ / "index.html"] + sorted((PROJ / "compositions").glob("*.html")):
        t = f.read_text(encoding="utf-8")
        for a, b in swaps:
            t = t.replace(a, b)
        t = re.sub(r"margin-left:(-?\d+)px", lambda m: f"margin-left:{int(int(m.group(1)) * W / 1920)}px", t)
        f.write_text(t, encoding="utf-8")


def detect_chorus(words):
    """Lines sung more than once are the chorus; merge them into time ranges."""
    lines, cur = [], []
    for w in words:
        cur.append(w)
        if w.get("seg_last"):
            lines.append(cur)
            cur = []
    if cur:
        lines.append(cur)
    norm = lambda ln: re.sub(r"[^a-z ]", "", " ".join(w["text"] for w in ln).lower()).strip()
    count = {}
    for ln in lines:
        if len(ln) >= 3:
            count[norm(ln)] = count.get(norm(ln), 0) + 1
    hits = [(ln[0]["start"] - 0.5, ln[-1]["end"] + 0.5) for ln in lines if count.get(norm(ln), 0) >= 2]
    out = []
    for a, b in hits:
        if out and a - out[-1][1] < 7:
            out[-1][1] = b
        else:
            out.append([a, b])
    return [(max(0, a), b) for a, b in out if b - a > 4]


def main():
    global PROJ, WORK, ARTIST, TITLE, SUBTITLE, DURATION, CHORUS, SOFT, THEMES
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("words")
    ap.add_argument("--proj", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--config", required=True)
    a = ap.parse_args()
    PROJ, WORK = Path(a.proj), Path(a.work)
    cfg = json.load(open(a.config, encoding="utf-8"))
    ARTIST = cfg.get("artist", "").upper()
    TITLE = cfg.get("title", "").upper() or "UNTITLED"
    SUBTITLE = cfg.get("subtitle", SUBTITLE)
    DURATION = round(float(cfg["duration"]) - 0.02, 2)
    global TPL, FONTSET, W, H, CHARS
    W, H, CHARS = FORMATS.get(cfg.get("format", "landscape"), FORMATS["landscape"])
    by_name = {t["name"]: t for t in LIB["templates"]}
    TPL = dict(by_name.get(cfg.get("template"), LIB["templates"][0]))
    for k in ("cycle", "trans", "deco", "cam", "win", "fonts"):
        if cfg.get(k):
            TPL[k] = cfg[k]
    FONTSET = LIB["fonts"].get(TPL["fonts"], LIB["fonts"]["impact"])
    pal = cfg.get("palette") or TPL["palette"]
    THEMES = PALETTES.get(pal, PALETTES["ember"])
    for k in ("grain", "flashes", "pulse", "labels"):
        if k in TPL:
            OPT[k] = TPL[k]
    if not cfg.get("use_template_defaults"):
        for k in OPT:
            if k in cfg:
                OPT[k] = cfg[k]
    if cfg.get("use_template_defaults"):
        OPT["camera"] = True
    print("template:", TPL["name"], "| palette:", pal, "| fonts:", TPL["fonts"], flush=True)
    (PROJ / "assets").mkdir(parents=True, exist_ok=True)
    words = load_words(a.words)
    words = [w for w in words if w["end"] < DURATION - 0.3]
    CHORUS = [tuple(r) for r in cfg["chorus"]] if cfg.get("chorus") else detect_chorus(words)
    intro = float(cfg.get("soft_intro", 0) or 0)
    SOFT = [(0, intro)] if intro > 0 else []
    if SOFT:
        CHORUS = CHORUS + SOFT
    fixes = WORK / "fixes.json"
    if fixes.exists():
        fx = json.load(open(fixes, encoding="utf-8"))
        drop = set(fx.get("drop", []))
        for k, w in enumerate(words):
            r = fx.get("replace", {}).get(str(k))
            if r is not None:
                w["text"] = r
            if k in fx.get("break_after", []):
                w["brk"] = True
            if k in fx.get("no_break_after", []):
                w["nobrk"] = True
        words = [w for k, w in enumerate(words) if k not in drop]
    bf = WORK / "beats.json"
    beats = json.load(open(bf, encoding="utf-8"))["beatTimes"] if bf.exists() else []
    # long instrumental gaps: the title slams in word by word on every second beat
    extra, cyc = [], (TITLE.split() + ([ARTIST] if ARTIST else []))
    for a, b in zip(words, words[1:]):
        if b['start'] - a['end'] > 6:
            bs = [x for x in beats if a['end'] + 1.6 < x < b['start'] - 1.3][::2]
            for k, x in enumerate(bs):
                nx = bs[k + 1] if k + 1 < len(bs) else x + 1.1
                extra.append(dict(text=cyc[k % len(cyc)], start=round(x, 3), end=round(nx - 0.05, 3), seg_last=True, brk=True))
    words = sorted(words + extra, key=lambda w: w['start'])
    cards = build_cards(words, beats)
    if not OPT["camera"]:
        for c in cards:
            c["cam"] = "push"
    (PROJ / "compositions").mkdir(exist_ok=True)
    for old in (PROJ / "compositions").glob("ly*.html"):
        old.unlink()
    hosts = []
    chunks = chunk_cards(cards)
    for k, ch in enumerate(chunks):
        if k:
            first, prev = ch[0], chunks[k - 1][-1]
            if first['tr'] != 'fadein':
                first['tr'] = 'cut'
                first['start'] = max(0.0, first['t0'] - 0.07)
            prev['end'] = min(prev['end'], first['start'])
    for k, ch in enumerate(chunks):
        cid = f"ly{k + 1}"
        off = round(ch[0]["start"], 3)
        end = max(c["end"] for c in ch)
        (PROJ / "compositions" / f"{cid}.html").write_text(lyrics_html(ch, beats, cid, off, len(cards)), encoding="utf-8")
        hosts.append(
            f'      <div id="{cid}" data-composition-id="{cid}" data-composition-src="compositions/{cid}.html" '
            f'data-start="{off}" data-duration="{end - off:.3f}" data-track-index="2" data-track-kind="captions" '
            f'data-width="1920" data-height="1080" style="z-index:{10 + k}"></div>'
        )
    wins, t = [], 0.0
    for c in cards:
        if c['start'] - t > 0.6:
            wins.append([round(t, 3), round(c['start'] + 0.35 - t, 3)])
        t = max(t, c['end'] - 0.35)
    if DURATION - t > 0.6:
        wins.append([round(t, 3), round(DURATION - t, 3)])
    titles = ''.join(
        f'  <div id="bg-t{k}" class="clip bg-title" data-start="{w[0]}" data-duration="{w[1]}" data-track-index="0">'
        f'<div id="bg-t{k}-in" class="bg-tin"><div class="bg-artist">{esc(ARTIST)}</div>'
        f'<div class="bg-song">{esc(TITLE)}</div><div class="bg-sub">{esc(SUBTITLE)}</div></div></div>\n'
        for k, w in enumerate(wins)
    )
    bjson = json.dumps([round(b, 3) for b in beats if b < DURATION - 1])
    N = THEMES["night"]
    tint = lambda h: h.replace("#ff4a2e", N["a"]).replace("#2a1cff", N["b2"]).replace("#08080a", N["g"]).replace("#f3eee4", N["i"])
    ev = fx_events(cards, beats)
    if OPT["flashes"] == "off":
        ev = []
    elif OPT["flashes"] == "low":
        ev = [e for e in ev if e["k"] in ("leak", "leak2", "soft", "acc")]
    (PROJ / "compositions" / "bg.html").write_text(
        tint(BG_HTML).replace("__MONOFAM__", fam("mono")).replace("__GOTHFAM__", fam("goth") + ";text-transform:" + FONTSET["goth"][3])
        .replace("__SERIFFAM__", fam("serif"))
        .replace("__TSIZE__", str(int(min(210, W * 0.78 / (max(4, len(TITLE)) * (0.42 if FONTSET["goth"][0] in ("League Gothic", "Oswald") else 0.68))))))
        .replace("__ARTIST__", esc(ARTIST)).replace("__TITLE__", esc(TITLE)).replace("__DUR__", str(DURATION))
        .replace("__BEATS__", bjson).replace("__TITLES__", titles).replace("__TW__", json.dumps(wins)).replace('  tl.to("#bg-root-fade", { duration: 0.01 }, 0);\n', ""),
        encoding="utf-8",
    )
    bars = [[a + 0.2, min(b, DURATION) - 0.1] for a, b in SOFT] if OPT["bars"] else []
    (PROJ / "compositions" / "fx.html").write_text(
        tint(FX_HTML).replace("opacity:.06;mix-blend-mode:overlay", f"opacity:{float(OPT['grain']):.3f};mix-blend-mode:overlay")
        .replace("__DUR__", str(DURATION)).replace("__EVENTS__", json.dumps(ev))
        .replace("__BARS__", json.dumps(bars)),
        encoding="utf-8",
    )
    (PROJ / "index.html").write_text(tint(INDEX_HTML).format(D=DURATION, HOSTS="\n".join(hosts)), encoding="utf-8")
    make_grain()
    make_blobs()
    # review listing
    k = 0
    lines = []
    for c in cards:
        idx = f"{k}-{k + len(c['words']) - 1}"
        k += len(c["words"])
        lines.append(
            f"{c['n']:3d} {c['start']:7.2f}-{c['end']:7.2f} w[{idx:>7}] {c['section']:6} {c['theme']:5} {c['kind']:7} "
            f"{c['tr']:6} | {' '.join(c['texts'])}"
        )
    (WORK / "cards.txt").write_text("\n".join(lines), encoding="utf-8")
    apply_format()
    print(len(words), "words ->", len(cards), "cards")


if __name__ == "__main__":
    main()


