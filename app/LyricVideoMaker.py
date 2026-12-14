"""Lyric Video Maker - drop an audio file, get a kinetic lyric video.

GUI only: the heavy lifting is app/pipeline.py, run with the Python on this machine.
"""
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
import zipfile
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

try:
    from tkinterdnd2 import DND_FILES, DND_TEXT, TkinterDnD

    HAS_DND = True
except Exception:  # drag and drop is optional; Browse still works
    HAS_DND = False

FROZEN = getattr(sys, "frozen", False)
ROOT = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent.parent
RES = Path(getattr(sys, "_MEIPASS", ROOT / "app"))  # bundled inside the EXE, or the app folder
PIPELINE = ROOT / "app" / "pipeline.py"
SETTINGS = ROOT / "app" / "settings.json"
REPO = "iqam101/lyric-video-maker"  # updates come only from this repository's releases
VERSION_FILE = ROOT / "app" / "version.json"


def current_version():
    try:
        return json.load(open(VERSION_FILE, encoding="utf-8"))["version"]
    except Exception:
        return "0.0.0"


def vkey(v):
    return [int(x) for x in re.findall(r"\d+", v)][:3]
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac", ".wma", ".opus", ".mp4", ".mov", ".mkv", ".webm"}

BG, PANEL, PANEL2, LINE, INK, DIM, ACC, ACC2 = "#0c0c11", "#15151c", "#1e1e28", "#2c2c3a", "#f3eee4", "#8f8c99", "#ff4a2e", "#ff6a52"
FONT = "Segoe UI"
try:
    LIB = json.load(open(ROOT / "app" / "templates.json", encoding="utf-8"))
except Exception:
    LIB = {"palettes": {"ember": ["#08080a", "#ebe5d8", "#ff4a2e", "#2a1cff", "#ffd23f"]}, "templates": []}
PALETTES = LIB["palettes"]
TEMPLATES = {t["name"]: t for t in LIB["templates"]}
SHAPES = {"Landscape 16:9": "landscape", "Portrait 9:16": "portrait", "Post 4:5": "post"}
SHAPE_HINT = {"Landscape 16:9": "YouTube", "Portrait 9:16": "Reels, Shorts, TikTok", "Post 4:5": "Instagram feed"}
FLASH = {"Off": "off", "Gentle": "low", "Full": "full"}
QUALITY = {"Draft": "draft", "Standard": "standard", "High": "high"}
AUTO, RANDOM = "Auto", "Surprise me"
DEFAULTS = dict(template=AUTO, subtitle="official lyric video", palette="ember", grain=0.06, flashes="full", camera=True, pulse=True,
                labels=True, bars=True, soft_intro=0.0, isolate_vocals=True, model="small.en", quality="standard", format="landscape",
                output_dir="", reuse_lyrics=False)


def key_of(d, value, default):
    return next((k for k, v in d.items() if v == value), default)


def guess_names(path):
    stem = re.sub(r"[\[\(].*?[\]\)]", " ", Path(path).stem)
    stem = re.sub(r"\b(official|audio|video|lyrics?|hd|hq|copyright free|no\.?\s*\d+)\b", " ", stem, flags=re.I)
    stem = re.sub(r"\s+", " ", stem).strip(" -_")
    if " - " in stem:
        a, t = stem.split(" - ", 1)
        return a.strip(), t.strip()
    return "", stem


def find_python():
    for name in ("python", "py"):
        p = shutil.which(name)
        if p and "WindowsApps" not in p:
            return p
    return None


class App(ctk.CTk, *((TkinterDnD.DnDWrapper,) if HAS_DND else ())):
    def __init__(self, files):
        ctk.set_appearance_mode("dark")
        super().__init__(fg_color=BG)
        self.dnd = False
        if HAS_DND:
            try:
                self.TkdndVersion = TkinterDnD._require(self)
                self.dnd = True
            except Exception:
                pass
        self.title("Lyric Video Maker")
        sc = ctk.ScalingTracker.get_window_scaling(self)  # fit the window to the screen, whatever the display zoom
        try:
            import ctypes

            px_w, px_h = ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)
        except Exception:
            px_w, px_h = self.winfo_screenwidth(), self.winfo_screenheight()
        w = int(min(1280, px_w / sc - 40))
        h = int(min(800, px_h / sc - 90))
        self.geometry(f"{w}x{h}+{int((px_w - w * sc) / 2)}+{int(8 * sc)}")
        self.minsize(min(w, 900), min(h, 560))
        try:
            self.iconbitmap(str(RES / "logo.ico"))
            self.after(250, lambda: self.iconbitmap(str(RES / "logo.ico")))  # customtkinter resets it once
        except Exception:
            pass
        self.files, self.proc, self.q, self.last_out, self._cur, self.cards = [], None, queue.Queue(), None, None, {}
        self.cfg = dict(DEFAULTS)
        if SETTINGS.exists():
            try:
                self.cfg.update(json.load(open(SETTINGS, encoding="utf-8")))
            except Exception:
                pass
        if self.cfg["template"] not in TEMPLATES and self.cfg["template"] != RANDOM:
            self.cfg["template"] = AUTO
        self._ui()
        for f in files:
            self.add_file(f)
        self.after(120, self._pump)
        self.protocol("WM_DELETE_WINDOW", self._close)

    # ------------------------------------------------------------------ small builders
    def _f(self, size=13, bold=False):
        return ctk.CTkFont(FONT, size, "bold" if bold else "normal")

    def _card(self, parent, **kw):
        return ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=16, **kw)

    def _step(self, parent, n, text):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        ctk.CTkLabel(row, text=str(n), width=26, height=26, corner_radius=13, fg_color=ACC, text_color="#0a0a0a", font=self._f(13, True)).pack(side="left")
        ctk.CTkLabel(row, text=text, font=self._f(16, True), text_color=INK).pack(side="left", padx=10)
        return row

    def _btn(self, parent, text, cmd, **kw):
        kw.setdefault("fg_color", PANEL2)
        kw.setdefault("hover_color", LINE)
        kw.setdefault("text_color", INK)
        return ctk.CTkButton(parent, text=text, command=cmd, corner_radius=10, height=36, font=self._f(13), **kw)

    def _entry(self, parent, var, hint="", **kw):
        return ctk.CTkEntry(parent, textvariable=var, placeholder_text=hint, fg_color=PANEL2, border_color=LINE, border_width=1,
                            corner_radius=10, height=36, text_color=INK, font=self._f(13), **kw)

    def _seg(self, parent, values, var, **kw):
        return ctk.CTkSegmentedButton(parent, values=values, variable=var, fg_color=PANEL2, selected_color=ACC, selected_hover_color=ACC2,
                                      unselected_color=PANEL2, unselected_hover_color=LINE, text_color=INK, corner_radius=10, height=34,
                                      font=self._f(12), **kw)

    def _switch(self, parent, text, var):
        s = ctk.CTkSwitch(parent, text=text, variable=var, progress_color=ACC, button_color="#e9e4da", button_hover_color="#ffffff",
                          fg_color=LINE, text_color=INK, font=self._f(12))
        s.pack(anchor="w", pady=4)
        return s

    def _label(self, parent, text, dim=True, **kw):
        lab = ctk.CTkLabel(parent, text=text, text_color=DIM if dim else INK, font=self._f(12 if dim else 14, not dim), anchor="w", justify="left")
        lab.pack(anchor="w", **kw)
        return lab

    # ------------------------------------------------------------------ window
    def _ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, columnspan=2, sticky="ew", padx=24, pady=(18, 10))
        try:
            self._logo = tk.PhotoImage(file=str(RES / "logo64.png")).subsample(1)
            tk.Label(head, image=self._logo, bg=BG).pack(side="left", padx=(0, 14))
        except Exception:
            pass
        t = ctk.CTkFrame(head, fg_color="transparent")
        t.pack(side="left")
        ctk.CTkLabel(t, text="Lyric Video Maker", font=self._f(24, True), text_color=INK).pack(anchor="w")
        ctk.CTkLabel(t, text="Add a song, pick a style, press Make. English songs only.", font=self._f(13), text_color=DIM).pack(anchor="w")
        self.b_more = self._btn(head, "More options", self._toggle_options, width=130)
        self.b_more.pack(side="right")

        main = ctk.CTkFrame(self, fg_color="transparent")
        main.grid(row=1, column=0, sticky="nsew", padx=(24, 24))
        main.grid_columnconfigure(0, weight=0, minsize=400)
        main.grid_columnconfigure(1, weight=1)
        main.grid_rowconfigure(0, weight=1)

        # ---- 1 song
        c1 = self._card(main)
        c1.grid(row=0, column=0, sticky="nsew", pady=(0, 14))
        self._step(c1, 1, "Add your song").pack(anchor="w", padx=18, pady=(16, 10))
        self.drop = ctk.CTkFrame(c1, fg_color=PANEL2, corner_radius=14, border_width=2, border_color=LINE, height=110, cursor="hand2")
        self.drop.pack(fill="x", padx=18)
        self.drop.pack_propagate(False)
        d1 = ctk.CTkLabel(self.drop, text="Drop audio files here", font=self._f(16, True), text_color=INK)
        d1.pack(pady=(28, 0))
        d2 = ctk.CTkLabel(self.drop, text="or click to browse", font=self._f(12), text_color=DIM)
        d2.pack()
        for w in (self.drop, d1, d2):
            w.bind("<Button-1>", lambda e: self.browse())
            w.bind("<Enter>", lambda e: self.drop.configure(border_color=ACC))
            w.bind("<Leave>", lambda e: self.drop.configure(border_color=LINE))
        if self.dnd:
            self.drop_target_register(DND_FILES, DND_TEXT)
            self.dnd_bind("<<Drop>>", self._on_drop)

        ur = ctk.CTkFrame(c1, fg_color="transparent")
        ur.pack(fill="x", padx=18, pady=(10, 0))
        ue = self.e_url = ctk.CTkEntry(ur, placeholder_text="or paste a song link here", fg_color=PANEL2, border_color=LINE,
                                       border_width=1, corner_radius=10, height=36, text_color=INK, placeholder_text_color=DIM, font=self._f(13))
        ue.pack(side="left", fill="x", expand=True)
        ue.bind("<Return>", lambda e: self.add_link())
        self._btn(ur, "Add link", self.add_link, width=90).pack(side="left", padx=(8, 0))

        self.names = ctk.CTkFrame(c1, fg_color="transparent")
        self.v_artist, self.v_title, self.v_sub = tk.StringVar(), tk.StringVar(), tk.StringVar(value=self.cfg["subtitle"])
        for col, (var, hint) in enumerate(((self.v_artist, "Artist"), (self.v_title, "Song title"))):
            self.names.grid_columnconfigure(col, weight=1, uniform="n")
            ctk.CTkLabel(self.names, text=hint + " (shown in the video)", font=self._f(11), text_color=DIM, anchor="w").grid(
                row=0, column=col, sticky="w", padx=(0, 8))
            e = self._entry(self.names, var)
            e.grid(row=1, column=col, sticky="ew", padx=(0, 8) if col == 0 else 0)
            e.bind("<FocusOut>", lambda ev: self._store_names())
        self.songs = ctk.CTkScrollableFrame(c1, fg_color="transparent", scrollbar_button_color=LINE, scrollbar_button_hover_color=DIM)
        self.songs.pack(fill="both", expand=True, padx=10, pady=(8, 0))
        self.empty = ctk.CTkLabel(self.songs, text="No songs yet.\nAdd several and they are made one after another.", font=self._f(12),
                                  text_color=DIM, justify="left", anchor="w")

        # ---- 2 style
        c2 = self._card(main)
        c2.grid(row=0, column=1, sticky="nsew", padx=(14, 0), pady=(0, 14))
        top = ctk.CTkFrame(c2, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(16, 4))
        self._step(top, 2, "Pick a style").pack(side="left")
        self.v_shape = tk.StringVar(value=key_of(SHAPES, self.cfg.get("format"), "Landscape 16:9"))
        self._seg(top, list(SHAPES), self.v_shape, command=lambda v: self._describe()).pack(side="right")
        self.v_desc = tk.StringVar()
        ctk.CTkLabel(c2, textvariable=self.v_desc, font=self._f(12), text_color=DIM, anchor="w", justify="left").pack(fill="x", padx=18, pady=(0, 6))
        self.gallery = ctk.CTkScrollableFrame(c2, fg_color="transparent", scrollbar_button_color=LINE, scrollbar_button_hover_color=DIM)
        self.gallery.pack(fill="both", expand=True, padx=8, pady=(0, 10))
        self.v_tpl = tk.StringVar(value=self.cfg["template"])
        cols = 4
        for k in range(cols):
            self.gallery.grid_columnconfigure(k, weight=1, uniform="g")
        accents = [PALETTES[t["palette"]][2] for t in LIB["templates"][:10]] or [ACC]
        items = [(AUTO, accents, "New look for every song"), (RANDOM, accents[::-1], "Random each time")]
        items += [(n, PALETTES.get(t["palette"], ["#111"] * 5), "") for n, t in TEMPLATES.items()]
        for k, (name, colours, sub) in enumerate(items):
            self._style_card(name, colours, sub).grid(row=k // cols, column=k % cols, sticky="ew", padx=5, pady=5)

        # ---- 3 make
        c3 = self._card(self)
        c3.grid(row=2, column=0, columnspan=2, sticky="ew", padx=24, pady=(0, 18))
        r = ctk.CTkFrame(c3, fg_color="transparent")
        r.pack(fill="x", padx=18, pady=(14, 6))
        self.b_go = ctk.CTkButton(r, text="Make lyric video", command=self.start, fg_color=ACC, hover_color=ACC2, text_color="#0a0a0a",
                                  corner_radius=12, height=46, width=200, font=self._f(15, True))
        self.b_go.pack(side="left")
        self.b_cancel = self._btn(r, "Cancel", self.cancel, width=80, state="disabled")
        self.b_cancel.pack(side="left", padx=8)
        self.b_open = self._btn(r, "Play video", self.open_video, width=100, state="disabled")
        self.b_open.pack(side="right")
        self.b_folder = self._btn(r, "Show in folder", self.open_folder, width=120, state="disabled")
        self.b_folder.pack(side="right", padx=8)
        self.v_status = tk.StringVar(value="Waiting for a song")
        ctk.CTkLabel(r, textvariable=self.v_status, font=self._f(12), text_color=DIM, anchor="w", justify="left", wraplength=520).pack(
            side="left", fill="x", expand=True, padx=8)
        self.bar = ctk.CTkProgressBar(c3, progress_color=ACC, fg_color=PANEL2, height=8, corner_radius=4)
        self.bar.set(0)
        self.bar.pack(fill="x", padx=18, pady=(4, 16))

        self._build_options()
        self.v_tpl.trace_add("write", lambda *a: self._pick(self.v_tpl.get(), fill=True))
        self._pick(self.v_tpl.get(), fill=False)
        self._songs_ui()

    def _style_card(self, name, colours, sub):
        f = ctk.CTkFrame(self.gallery, fg_color=PANEL2, corner_radius=12, border_width=2, border_color=PANEL2, cursor="hand2")
        sw = tk.Canvas(f, height=46, bg=colours[0] if name in TEMPLATES else PANEL2, highlightthickness=0, cursor="hand2")
        sw.pack(fill="x", padx=8, pady=(8, 4))

        def draw(e=None, sw=sw):
            sw.delete("all")
            w = max(sw.winfo_width(), 60)
            if name in TEMPLATES:  # dark ground, light type bar, three accents
                sw.create_rectangle(10, 10, w * 0.62, 20, fill=colours[1], outline="")
                sw.create_rectangle(10, 26, w * 0.4, 36, fill=colours[2], outline="")
                sw.create_oval(w - 40, 8, w - 10, 38, fill=colours[3], outline="")
                sw.create_oval(w - 58, 20, w - 40, 38, fill=colours[4], outline="")
            else:
                step = w / len(colours)
                for i, c in enumerate(colours):
                    sw.create_rectangle(i * step, 0, (i + 1) * step + 1, 46, fill=c, outline="")
        sw.bind("<Configure>", draw)
        lab = ctk.CTkLabel(f, text=name, font=self._f(12, True), text_color=INK, anchor="w")
        lab.pack(fill="x", padx=10, pady=(0, 0 if sub else 8))
        kids = [f, sw, lab]
        if sub:
            s = ctk.CTkLabel(f, text=sub, font=self._f(10), text_color=DIM, anchor="w", height=14)
            s.pack(fill="x", padx=10, pady=(0, 8))
            kids.append(s)
        for w in kids:
            w.bind("<Button-1>", lambda e: self.v_tpl.set(name))
        self.cards[name] = f
        return f

    def _build_options(self):
        self.opts_wrap = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=16, border_width=1, border_color=ACC)
        o = self.opts = ctk.CTkScrollableFrame(self.opts_wrap, fg_color="transparent", width=310, scrollbar_button_color=LINE,
                                               scrollbar_button_hover_color=DIM)
        o.pack(fill="both", expand=True, padx=8, pady=8)
        self.opts_open = False
        self._label(o, "Look", dim=False, pady=(8, 2))
        self._label(o, "Colours")
        self.v_pal = tk.StringVar(value=self.cfg["palette"])
        ctk.CTkOptionMenu(o, variable=self.v_pal, values=list(PALETTES), fg_color=PANEL2, button_color=LINE, button_hover_color=DIM,
                          text_color=INK, dropdown_fg_color=PANEL2, dropdown_text_color=INK, dropdown_hover_color=LINE, corner_radius=10,
                          height=34, font=self._f(12), command=lambda v: self._swatch()).pack(fill="x", pady=(2, 4))
        self.sw = tk.Canvas(o, height=22, bg=PANEL, highlightthickness=0)
        self.sw.pack(fill="x", pady=(0, 8))
        self.sw.bind("<Configure>", lambda e: self._swatch())
        self.v_pal.trace_add("write", lambda *a: self._swatch())
        self._label(o, "Film grain (more grain = bigger file)")
        self.v_grain = tk.DoubleVar(value=self.cfg["grain"])
        ctk.CTkSlider(o, from_=0, to=0.2, variable=self.v_grain, progress_color=ACC, button_color="#e9e4da", button_hover_color="#ffffff",
                      fg_color=LINE).pack(fill="x", pady=(2, 10))
        self._label(o, "Flashes and light leaks")
        self.v_flash = tk.StringVar(value=key_of(FLASH, self.cfg["flashes"], "Full"))
        self._seg(o, list(FLASH), self.v_flash).pack(fill="x", pady=(2, 10))
        self.v_cam, self.v_pulse = tk.BooleanVar(value=self.cfg["camera"]), tk.BooleanVar(value=self.cfg["pulse"])
        self.v_labels, self.v_bars = tk.BooleanVar(value=self.cfg["labels"]), tk.BooleanVar(value=self.cfg["bars"])
        self._switch(o, "3D camera moves", self.v_cam)
        self._switch(o, "Pulse on the beat in choruses", self.v_pulse)
        self._switch(o, "Corner labels (artist, timecode)", self.v_labels)
        self._label(o, "Tagline under the title", pady=(8, 0))
        self._entry(o, self.v_sub).pack(fill="x", pady=(2, 8))
        self._label(o, "Quiet cinematic intro (seconds, 0 = none)")
        self.v_soft = tk.StringVar(value=str(self.cfg["soft_intro"]))
        self._entry(o, self.v_soft).pack(fill="x", pady=(2, 4))
        self._switch(o, "Cinema bars during that intro", self.v_bars)

        self._label(o, "Lyrics", dim=False, pady=(16, 2))
        self.v_iso, self.v_reuse = tk.BooleanVar(value=self.cfg["isolate_vocals"]), tk.BooleanVar(value=False)
        self._switch(o, "Isolate vocals first (slower, better)", self.v_iso)
        self._switch(o, "Reuse lyric timings from last run", self.v_reuse)
        self._label(o, "Listening model (medium.en downloads 1.5 GB)", pady=(6, 0))
        self.v_model = tk.StringVar(value=self.cfg["model"])
        self._seg(o, ["base.en", "small.en", "medium.en"], self.v_model).pack(fill="x", pady=(2, 8))

        self._label(o, "Output", dim=False, pady=(16, 2))
        self._label(o, "Video quality")
        self.v_q = tk.StringVar(value=key_of(QUALITY, self.cfg["quality"], "Standard"))
        self._seg(o, list(QUALITY), self.v_q).pack(fill="x", pady=(2, 8))
        self._label(o, "Save videos to (empty = next to the song)")
        of = ctk.CTkFrame(o, fg_color="transparent")
        of.pack(fill="x", pady=(2, 8))
        self.v_out = tk.StringVar(value=self.cfg["output_dir"])
        self._entry(of, self.v_out).pack(side="left", fill="x", expand=True)
        self._btn(of, "Browse", self._pick_out, width=70).pack(side="left", padx=(6, 0))

        self._label(o, "App", dim=False, pady=(16, 2))
        self.v_ver = tk.StringVar(value=f"Version {current_version()}")
        ctk.CTkLabel(o, textvariable=self.v_ver, text_color=DIM, font=self._f(12), anchor="w", justify="left", wraplength=290).pack(anchor="w")
        self.b_upd = self._btn(o, "Check for updates", self.check_update)
        self.b_upd.pack(fill="x", pady=(6, 4))

        self._label(o, "Activity", dim=False, pady=(16, 2))
        self.log = ctk.CTkTextbox(o, height=150, fg_color="#101016", text_color=DIM, corner_radius=10, font=ctk.CTkFont("Consolas", 11),
                                  state="disabled", wrap="word")
        self.log.pack(fill="x", pady=(2, 10))

    def _toggle_options(self):
        self.opts_open = not self.opts_open
        if self.opts_open:
            self.opts_wrap.place(relx=1.0, x=-24, rely=0.125, anchor="ne", relheight=0.74)
            self.opts_wrap.lift()
            self.b_more.configure(text="Close options", fg_color=ACC, hover_color=ACC2, text_color="#0a0a0a")
        else:
            self.opts_wrap.place_forget()
            self.b_more.configure(text="More options", fg_color=PANEL2, hover_color=LINE, text_color=INK)

    # ------------------------------------------------------------------ style
    def _describe(self):
        name = self.v_tpl.get()
        t = TEMPLATES.get(name)
        what = (t["desc"] if t else f"Each song gets one of {len(TEMPLATES)} styles; the same song always gets the same one." if name == AUTO
                else f"One of {len(TEMPLATES)} styles, picked at random each time.")
        self.v_desc.set(f"{name}  ·  {what}\n{self.v_shape.get()}  ·  for {SHAPE_HINT[self.v_shape.get()]}")

    def _pick(self, name, fill):
        for n, f in self.cards.items():
            f.configure(border_color=ACC if n == name else PANEL2)
        self._describe()
        t = TEMPLATES.get(name)
        if t and fill:
            self.v_pal.set(t["palette"])
            self.v_grain.set(t.get("grain", 0.06))
            self.v_flash.set(key_of(FLASH, t.get("flashes", "full"), "Full"))
            self.v_cam.set(t.get("cam") != "none")
            self.v_pulse.set(t.get("pulse", True))
            self.v_labels.set(t.get("labels", True))

    def _swatch(self):
        self.sw.delete("all")
        cols = PALETTES.get(self.v_pal.get(), [])
        w = max(self.sw.winfo_width(), 100) / max(1, len(cols))
        for k, c in enumerate(cols):
            self.sw.create_rectangle(k * w, 0, (k + 1) * w - 4, 22, fill=c, outline=LINE)

    # ------------------------------------------------------------------ files
    def _on_drop(self, event):
        data = event.data.strip()
        if re.match(r"^https?://\S+$", data):
            return self.add_file(data)
        for f in self.tk.splitlist(event.data):
            self.add_file(f)

    def browse(self):
        for f in filedialog.askopenfilenames(title="Choose songs", filetypes=[("Audio", " ".join("*" + e for e in sorted(AUDIO_EXT))), ("All files", "*.*")]):
            self.add_file(f)

    def add_link(self):
        u = self.e_url.get().strip()
        if not re.match(r"^https?://\S+$", u):
            messagebox.showinfo("Lyric Video Maker", "Paste a full link starting with http:// or https://")
            return
        if not any(x["path"] == u for x in self.files):
            self._store_names()
            self.files.append(dict(path=u, artist="", title=""))
            self._cur = len(self.files) - 1
            self._songs_ui()
            self.v_status.set("Link added. Type the artist and title if you want them shown properly.")
        self.e_url.delete(0, "end")

    def add_file(self, f):
        if re.match(r"^https?://", str(f).strip()):
            self.e_url.delete(0, "end")
            self.e_url.insert(0, str(f).strip())
            return self.add_link()
        p = Path(f)
        if not p.is_file() or p.suffix.lower() not in AUDIO_EXT:
            self._log(f"Skipped (not an audio file): {p.name}")
            self.v_status.set(f"Skipped {p.name}: not an audio file")
            return
        if any(x["path"] == p for x in self.files):
            return
        self._store_names()
        a, t = guess_names(p)
        self.files.append(dict(path=p, artist=a, title=t))
        self._cur = len(self.files) - 1
        self._songs_ui()
        self.v_status.set(f"{len(self.files)} song(s) ready")

    def _songs_ui(self):
        for w in self.songs.winfo_children():
            if w is not self.empty:
                w.destroy()
        self.empty.pack_forget()
        for k, f in enumerate(self.files):
            sel = k == self._cur
            row = ctk.CTkFrame(self.songs, fg_color=PANEL2, corner_radius=10, border_width=1, border_color=ACC if sel else PANEL2, height=36)
            row.pack(fill="x", pady=2)
            name = f["path"].name if isinstance(f["path"], Path) else "Link:  " + f["path"]
            lab = ctk.CTkLabel(row, text=("♪  " + name)[:44], font=self._f(12), text_color=INK, anchor="w", cursor="hand2")
            lab.pack(side="left", fill="x", expand=True, padx=12, pady=4)
            lab.bind("<Button-1>", lambda e, k=k: self._select(k))
            ctk.CTkButton(row, text="✕", width=28, height=24, fg_color="transparent", hover_color=LINE, text_color=DIM, corner_radius=8,
                          command=lambda k=k: self._remove(k)).pack(side="right", padx=6)
        if self.files:
            self.names.pack(side="bottom", fill="x", padx=18, pady=(4, 16), before=self.songs._parent_frame)
            f = self.files[self._cur]
            self.v_artist.set(f["artist"])
            self.v_title.set(f["title"])
        else:
            self.names.pack_forget()
            self.empty.pack(anchor="w", padx=8, pady=6)

    def _select(self, k):
        self._store_names()
        self._cur = k
        self._songs_ui()

    def _store_names(self):
        k = self._cur
        if k is not None and k < len(self.files):
            self.files[k]["artist"], self.files[k]["title"] = self.v_artist.get().strip(), self.v_title.get().strip()

    def _remove(self, k):
        if self.proc:
            return
        self._store_names()
        self.files.pop(k)
        self._cur = (len(self.files) - 1) if self.files else None
        self._songs_ui()
        self.v_status.set(f"{len(self.files)} song(s) ready" if self.files else "Waiting for a song")

    def _pick_out(self):
        d = filedialog.askdirectory(title="Save videos to")
        if d:
            self.v_out.set(d)

    # ------------------------------------------------------------------ run
    def _settings(self):
        try:
            soft = max(0.0, float(self.v_soft.get() or 0))
        except ValueError:
            soft = 0.0
        tpl = self.v_tpl.get()
        auto = tpl in (AUTO, RANDOM)
        return dict(template=("auto" if tpl == AUTO else "random" if tpl == RANDOM else tpl), template_label=tpl,
                    use_template_defaults=auto,
                    subtitle=self.v_sub.get().strip(), palette=("" if auto else self.v_pal.get()), grain=round(self.v_grain.get(), 3),
                    flashes=FLASH[self.v_flash.get()], camera=self.v_cam.get(), pulse=self.v_pulse.get(), labels=self.v_labels.get(),
                    bars=self.v_bars.get(), soft_intro=soft, isolate_vocals=self.v_iso.get(), model=self.v_model.get(),
                    quality=QUALITY[self.v_q.get()], format=SHAPES[self.v_shape.get()], output_dir=self.v_out.get().strip(),
                    reuse_lyrics=self.v_reuse.get())

    def _busy(self, on):
        self.b_go.configure(state="disabled" if on else "normal", text="Making your video..." if on else "Make lyric video")
        self.b_cancel.configure(state="normal" if on else "disabled")

    def start(self):
        self._store_names()
        if not self.files:
            messagebox.showinfo("Lyric Video Maker", "Add a song first: drop a file, browse, or paste a link.")
            return
        py = find_python()
        if not py or not PIPELINE.exists():
            messagebox.showerror("Lyric Video Maker", "This app needs the Lyrics folder it was built in (app\\pipeline.py) and Python on this PC.\n"
                                 f"Looked in: {ROOT}")
            return
        cfg = self._settings()
        try:
            keep = {k: v for k, v in cfg.items() if k not in ("reuse_lyrics", "template_label", "use_template_defaults")}
            keep["template"] = cfg["template_label"]
            keep["palette"] = self.v_pal.get()
            json.dump(keep, open(SETTINGS, "w", encoding="utf-8"), indent=1)
        except Exception:
            pass
        self._busy(True)
        self.b_open.configure(state="disabled")
        self.b_folder.configure(state="disabled")
        self.bar.set(0)
        self.cancelled = False
        threading.Thread(target=self._work, args=(py, cfg, list(self.files)), daemon=True).start()

    def _work(self, py, cfg, files):
        ok = 0
        for n, f in enumerate(files):
            if self.cancelled:
                break
            job = dict(cfg, artist=f["artist"], title=f["title"])
            tmp = Path(tempfile.gettempdir()) / f"lyricvideo_job_{os.getpid()}_{n}.json"
            json.dump(job, open(tmp, "w", encoding="utf-8"))
            head = f"Song {n + 1} of {len(files)}: " if len(files) > 1 else ""
            self.q.put(("status", 0, head + "starting"))
            env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
            self.proc = subprocess.Popen([py, str(PIPELINE), "--audio", str(f["path"]), "--config", str(tmp)], stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env,
                                         creationflags=0x08000000)
            err = None
            for line in self.proc.stdout:
                line = line.rstrip()
                if line.startswith("@@ "):
                    _, pct, msg = line.split(" ", 2)
                    if pct == "-1":
                        err = msg
                    elif msg.startswith("DONE "):
                        self.q.put(("done", 100, msg[5:]))
                    else:
                        self.q.put(("status", int(pct), head + msg))
                elif line and "UserWarning" not in line and "warnings.warn" not in line and "symlinks" not in line:
                    self.q.put(("log", 0, line[:300]))
            code = self.proc.wait()
            self.proc = None
            try:
                tmp.unlink()
            except Exception:
                pass
            if code == 0:
                ok += 1
            elif not self.cancelled:
                self.q.put(("error", 0, head + (err or "stopped with an error; open More options to see the activity log")))
        self.q.put(("end", ok, len(files)))

    def _pump(self):
        try:
            while True:
                kind, a, b = self.q.get_nowait()
                if kind == "upd":
                    self._on_update(a, b)
                elif kind == "status":
                    self.bar.set(a / 100)
                    self.v_status.set(f"{a}%  ·  {b}")
                elif kind == "log":
                    self._log(b)
                elif kind == "done":
                    self.last_out = Path(b)
                    self._log("Saved: " + b)
                elif kind == "error":
                    self._log("ERROR " + b)
                    self.v_status.set(b)
                elif kind == "end":
                    self._busy(False)
                    if self.cancelled:
                        self.v_status.set("Cancelled")
                    elif a:
                        self.bar.set(1)
                        self.v_status.set(f"Done. Saved {a} of {b}: {self.last_out.name if self.last_out else ''}")
                    if self.last_out and self.last_out.exists():
                        self.b_open.configure(state="normal", fg_color=ACC, hover_color=ACC2, text_color="#0a0a0a")
                        self.b_folder.configure(state="normal")
        except queue.Empty:
            pass
        self.after(120, self._pump)

    # ------------------------------------------------------------------ updates
    def check_update(self):
        if self.proc:
            messagebox.showinfo("Lyric Video Maker", "Wait until the current video is finished, then update.")
            return
        self.b_upd.configure(state="disabled", text="Checking...")
        threading.Thread(target=self._update_check, daemon=True).start()

    def _get(self, url, dest=None):
        req = urllib.request.Request(url, headers={"User-Agent": "lyric-video-maker", "Accept": "application/octet-stream" if dest else "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            if dest is None:
                return json.load(r)
            with open(dest, "wb") as f:
                shutil.copyfileobj(r, f)

    def _update_check(self):
        try:
            rel = self._get(f"https://api.github.com/repos/{REPO}/releases/latest")
            tag = rel["tag_name"].lstrip("v")
            if vkey(tag) <= vkey(current_version()):
                self.q.put(("upd", "none", f"Version {current_version()}  ·  you have the latest"))
                return
            self.q.put(("upd", "ask", rel))
        except Exception as e:
            self.q.put(("upd", "none", f"Version {current_version()}  ·  could not check ({str(e)[:60]})"))

    def _update_install(self, rel):
        try:
            assets = {a["name"]: a["browser_download_url"] for a in rel["assets"]}
            tmp = Path(tempfile.mkdtemp(prefix="lvm_update_"))
            if "app.zip" in assets:  # pipeline, generator, templates
                self._get(assets["app.zip"], tmp / "app.zip")
                with zipfile.ZipFile(tmp / "app.zip") as z:
                    for n in z.namelist():
                        if n.startswith(("/", "\\")) or ".." in n or not n.startswith("app/"):
                            raise RuntimeError("unexpected file in update: " + n)
                    z.extractall(ROOT)
            if FROZEN and "LyricVideoMaker.exe" in assets:  # the window itself: swap the running program
                exe = Path(sys.executable)
                new = exe.with_name("LyricVideoMaker.new.exe")
                self._get(assets["LyricVideoMaker.exe"], new)
                old = exe.with_name("LyricVideoMaker.old.exe")
                if old.exists():
                    old.unlink()
                exe.rename(old)
                new.rename(exe)
            self.q.put(("upd", "done", rel["tag_name"]))
        except Exception as e:
            self.q.put(("upd", "none", f"Update failed: {str(e)[:120]}"))

    def _on_update(self, what, data):
        self.b_upd.configure(state="normal", text="Check for updates")
        if what == "none":
            self.v_ver.set(data)
        elif what == "ask":
            notes = (data.get("body") or "").strip()[:400]
            if messagebox.askyesno("Lyric Video Maker", f"Version {data['tag_name'].lstrip('v')} is available (you have {current_version()}).\n\n{notes}\n\nInstall it now?"):
                self.b_upd.configure(state="disabled", text="Downloading update...")
                threading.Thread(target=self._update_install, args=(data,), daemon=True).start()
        elif what == "done":
            self.v_ver.set(f"Updated to {data.lstrip('v')}. Close and reopen the app to use it.")
            messagebox.showinfo("Lyric Video Maker", f"Updated to {data.lstrip('v')}. Close and reopen the app to use it.")

    def _log(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def cancel(self):
        self.cancelled = True
        if self.proc:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)], capture_output=True, creationflags=0x08000000)

    def open_video(self):
        if self.last_out and self.last_out.is_file():
            os.startfile(self.last_out)

    def open_folder(self):
        if self.last_out and self.last_out.exists():
            subprocess.Popen(["explorer", "/select,", str(self.last_out)])

    def _close(self):
        if self.proc and not messagebox.askyesno("Lyric Video Maker", "A video is still being made. Stop it and quit?"):
            return
        self.cancel()
        self.destroy()


if __name__ == "__main__":
    App(sys.argv[1:]).mainloop()
