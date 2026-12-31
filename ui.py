import math
import os
import threading
import time
from datetime import datetime
from tkinter import filedialog, messagebox, Canvas

import customtkinter as ctk
from PIL import Image, ImageDraw

from stego_engine import analyze_video, embed_file, extract_file
from binary_engine import (
    TaskController,
    estimate_all_presets,
    encode_file_to_binary_video,
    decode_binary_video_to_file,
)
from multipart_engine import (
    generate_package_options,
    encode_multipart_package,
    decode_multipart_folder,
)

BG = "#111722"
CARD = "#1A2230"
HOVER = "#243042"
LINE = "#2C3950"
TEXT = "#EAF0F6"
MUTED = "#94A3B8"
MINT = "#8FD8CB"
TEAL = "#2F7A72"
TEAL_H = "#3A938A"
ERROR_SOFT = "#F0A8A8"

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
VIDEOS = [("Video files", "*.mp4 *.avi *.mkv *.mov"), ("All files", "*.*")]
ICONS = {}


def font(size, bold=False):
    return ctk.CTkFont(family="Segoe UI", size=size, weight="bold" if bold else "normal")


def icon(name, size=24, color=MINT):
    """Line icons drawn once and cached, so no external icon files are needed."""
    key = (name, size, color)
    if key in ICONS:
        return ICONS[key]
    im = Image.new("RGBA", (96, 96))
    d = ImageDraw.Draw(im)
    line = lambda *p: d.line(p, fill=color, width=7, joint="curve")
    box = lambda *p: d.rounded_rectangle(p, 10, outline=color, width=7)
    if name == "lock":
        box(18, 42, 78, 86)
        d.arc((30, 10, 66, 58), 180, 360, color, 7)
        line(48, 58, 48, 70)
    elif name == "film":
        box(10, 18, 86, 78)
        d.polygon([(38, 34), (38, 62), (64, 48)], fill=color)
    elif name == "split":
        for x, y in ((12, 12), (54, 12), (12, 54), (54, 54)):
            box(x, y, x + 30, y + 30)
    elif name == "back":
        line(80, 48, 18, 48)
        line(42, 24, 18, 48, 42, 72)
    elif name == "info":
        d.ellipse((10, 10, 86, 86), outline=color, width=7)
        line(48, 44, 48, 68)
        line(48, 28, 48, 31)
    elif name == "file":
        line(58, 10, 22, 10, 22, 86, 74, 86, 74, 26, 58, 10, 58, 26, 74, 26)
    elif name == "folder":
        line(10, 76, 10, 22, 38, 22, 48, 34, 86, 34, 86, 76, 10, 76)
    elif name == "shield":
        line(48, 8, 82, 22, 76, 64, 48, 88, 20, 64, 14, 22, 48, 8)
        line(34, 46, 45, 58, 64, 36)
    elif name == "bolt":
        d.polygon([(54, 6), (20, 54), (44, 54), (36, 90), (76, 38), (50, 38)], fill=color)
    else:  # star
        d.polygon(
            [
                (48 + r * math.sin(i * math.pi / 5), 50 - r * math.cos(i * math.pi / 5))
                for i in range(10)
                for r in [42 if i % 2 == 0 else 19]
            ],
            fill=color,
        )
    ICONS[key] = ctk.CTkImage(im, size=(size, size))
    return ICONS[key]


def label(parent, text, size=13, color=TEXT, bold=False, wrap=760, **pack):
    w = ctk.CTkLabel(parent, text=text, font=font(size, bold), text_color=color, wraplength=wrap)
    w.pack(**pack)
    return w


def button(parent, text, command, primary=True, image=None, **kw):
    kw.setdefault("height", 46)
    return ctk.CTkButton(
        parent,
        text=text,
        command=command,
        image=image,
        corner_radius=14,
        fg_color=TEAL if primary else CARD,
        hover_color=TEAL_H if primary else HOVER,
        text_color=TEXT,
        font=font(14, True),
        **kw,
    )


def segmented_pills(parent, values, command, default=None, item_width=None, height=40):
    """Custom pill-style segmented control with rounded edges and proper spacing."""
    wrap = ctk.CTkFrame(
        parent,
        fg_color=CARD,
        corner_radius=height // 2,
        border_width=1,
        border_color=LINE,
    )
    btns = {}
    selected = [default or values[0]]

    def _apply(val):
        selected[0] = val
        for v, b in btns.items():
            active = v == val
            b.configure(
                fg_color=TEAL if active else "transparent",
                hover_color=TEAL_H if active else HOVER,
                text_color=TEXT if active else MUTED,
            )

    def _select(val):
        _apply(val)
        command(val)

    for v in values:
        kw = {"width": item_width} if item_width else {}
        b = ctk.CTkButton(
            wrap,
            text=v,
            height=height - 8,
            corner_radius=(height - 8) // 2,
            font=font(13, True),
            fg_color="transparent",
            hover_color=HOVER,
            text_color=MUTED,
            command=lambda val=v: _select(val),
            **kw,
        )
        b.pack(side="left", padx=4, pady=4)
        btns[v] = b

    _apply(selected[0])
    wrap.set_value = _apply
    return wrap


def card(parent, ico, text, command, **kw):
    return ctk.CTkButton(
        parent,
        text=text,
        image=icon(ico, 36),
        compound="top",
        command=command,
        corner_radius=18,
        fg_color=CARD,
        hover_color=HOVER,
        border_width=2,
        border_color=LINE,
        text_color=TEXT,
        font=font(13),
        **kw,
    )


class VideoStegoApp(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=BG)
        ctk.set_appearance_mode("dark")
        self.title("LyraFrame")

        win_w, win_h = 1040, 740
        self.minsize(920, 680)
        self._center_window(win_w, win_h)

        ico = os.path.join(ASSETS, "logo.ico")
        if os.name == "nt" and os.path.exists(ico):
            self.after(250, lambda: self.iconbitmap(ico))

        self.controller = TaskController()
        self.busy = False
        self.progress = 0.0
        self.screens = {}
        self.current = None
        self.paths = {}

        self.protocol("WM_DELETE_WINDOW", self.close)
        self.splash()

    def _center_window(self, w, h):
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")

    # ---------- splash and navigation ----------
    def logo(self, size):
        path = os.path.join(ASSETS, "logo.png")
        if os.path.exists(path):
            return ctk.CTkImage(Image.open(path), size=(size, size))
        return icon("star", size=size, color=MINT)

    def splash(self):
        s = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        s.place(relwidth=1, relheight=1)

        mid = ctk.CTkFrame(s, fg_color="transparent")
        mid.place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(mid, text="", image=self.logo(120)).pack()
        label(mid, "LyraFrame", 34, bold=True, pady=(16, 0))
        label(mid, "by Lyra Intelligence", 13, MUTED, pady=(2, 0))
        bar = ctk.CTkProgressBar(mid, width=240, height=5, progress_color=MINT, fg_color=LINE)
        bar.pack(pady=(28, 0))

        start = time.time()

        def tick():
            t = min((time.time() - start) / 1.5, 1.0)
            bar.set(t * t * (3 - 2 * t))
            if t < 1.0:
                self.after(16, tick)
            else:
                self.show("home")
                s.destroy()

        tick()

    def show(self, name):
        if name not in self.screens:
            frame = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
            getattr(self, "build_" + name)(frame)
            self.screens[name] = frame
        if self.current:
            self.current.pack_forget()
        self.current = self.screens[name]
        self.current.pack(fill="both", expand=True, padx=40, pady=26)

    def header(self, f, title, sub):
        top = ctk.CTkFrame(f, fg_color="transparent")
        top.pack(fill="x", pady=(0, 16))

        button(
            top, "Back", lambda: self.show("home"), False, icon("back", 16), width=92, height=36
        ).pack(side="left", anchor="n")

        title_box = ctk.CTkFrame(top, fg_color="transparent")
        title_box.pack(side="left", fill="x", expand=True, padx=(18, 0))

        ctk.CTkLabel(title_box, text=title, font=font(24, True), text_color=TEXT).pack(anchor="w")
        ctk.CTkLabel(title_box, text=sub, font=font(13), text_color=MUTED).pack(anchor="w", pady=(2, 0))

    # ---------- home ----------
    def build_home(self, f):
        f.grid_rowconfigure(0, weight=1)
        f.grid_rowconfigure(2, weight=1)
        f.grid_columnconfigure(0, weight=1)

        center = ctk.CTkFrame(f, fg_color="transparent")
        center.grid(row=1, column=0, sticky="ew")

        ctk.CTkLabel(center, text="", image=self.logo(74)).pack(pady=(0, 10))
        label(center, "What would you like to do?", 28, bold=True)
        label(center, "Choose a mode to begin", 13, MUTED, pady=(4, 28))

        row = ctk.CTkFrame(center, fg_color="transparent")
        row.pack(fill="x", padx=8)

        modes = (
            ("hide", "lock", "Hide in video", "Tuck a file inside a normal\nvideo. Picture and sound stay."),
            ("video", "film", "File to video", "Turn any file into a black &\nwhite video, and restore later."),
            ("split", "split", "Split into parts", "Break a large file into ordered\nvideo parts, then join again."),
        )
        for i, (key, ico, title, text) in enumerate(modes):
            row.grid_columnconfigure(i, weight=1, uniform="m")
            card(
                row,
                ico,
                f"\n{title}\n\n{text}",
                lambda k=key: self.show(k),
                height=230,
            ).grid(row=0, column=i, padx=10, sticky="ew")

        button(
            f, "About us", lambda: self.show("about"), False, icon("info", 18), width=136, height=40
        ).grid(row=3, column=0, pady=(16, 4))

    def build_about(self, f):
        self.header(f, "About us", "The people behind LyraFrame")
        wrap = ctk.CTkFrame(f, fg_color="transparent")
        wrap.pack(fill="both", expand=True)

        box = ctk.CTkFrame(wrap, fg_color=CARD, corner_radius=24, border_width=1, border_color=LINE)
        box.place(relx=0.5, rely=0.45, anchor="center", relwidth=0.52)

        ctk.CTkLabel(box, text="", image=self.logo(96)).pack(pady=(28, 12))
        label(box, "Waruna Dilshan", 22, bold=True)
        label(box, "Developer", 13, MUTED, pady=(2, 0))
        label(box, "Lyra Intelligence", 17, MINT, True, pady=(18, 28))

    # ---------- shared pieces (NO SCROLLBAR) ----------
    def tool(self, f, title, sub, first, second):
        self.header(f, title, sub)
        panes = {n: ctk.CTkFrame(f, fg_color=BG) for n in (first, second)}

        def pick(name):
            for p in panes.values():
                p.pack_forget()
            panes[name].pack(fill="both", expand=True, pady=(6, 0))

        seg = segmented_pills(
            f,
            values=[first, second],
            command=pick,
            default=first,
            item_width=155,
            height=44,
        )
        seg.pack(pady=(0, 18))
        pick(first)
        return panes[first], panes[second]

    def picker(self, parent, key, text, ico, types=None, folder=False, after=None):
        def choose():
            path = (
                filedialog.askdirectory()
                if folder
                else filedialog.askopenfilename(filetypes=types or [("All files", "*.*")])
            )
            if path:
                self.paths[key] = path
                display = os.path.basename(path) or path
                b.configure(text=f"  {display}", border_color=MINT, text_color=MINT)
                if after:
                    after(path)

        b = button(
            parent,
            f"  {text}",
            choose,
            False,
            icon(ico, 24),
            height=58,
            anchor="w",
            border_width=2,
            border_color=LINE,
        )
        b.pack(fill="x", pady=6)
        return b

    def need(self, *keys):
        if all(k in self.paths for k in keys):
            return True
        messagebox.showinfo("One more step", "Please choose the required file or folder first.")
        return False

    def save_as(self, name, ext):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return filedialog.asksaveasfilename(
            initialfile=f"LyraFrame_{name}_{stamp}{ext}", defaultextension=ext
        )

    # ---------- hide in video ----------
    def build_hide(self, f):
        a, b = self.tool(
            f, "Hide in video", "Your file is hidden inside the video without losing quality or sound", "Hide a file", "Recover a file"
        )
        info_lbl = [None]

        def inspect(path):
            meta = analyze_video(path)
            if meta:
                info_lbl[0].configure(
                    text=f"Available capacity: {meta['max_bytes'] / 1048576:.1f} MB  ({meta['width']}x{meta['height']}, {meta['fps']:.1f} FPS)",
                    text_color=MINT,
                )
            else:
                info_lbl[0].configure(text="Could not read this video.", text_color=ERROR_SOFT)

        self.picker(a, "carrier", "Choose a video to hold your file", "film", VIDEOS, after=inspect)
        info_lbl[0] = label(a, "Select a video to inspect available space.", 12, MUTED, pady=(2, 12))
        self.picker(a, "secret", "Choose the file to hide", "file")

        def hide():
            if not self.need("carrier", "secret"):
                return
            ext = os.path.splitext(self.paths["carrier"])[1].lower()
            out = self.save_as("Hidden", ext if ext in (".mp4", ".mkv", ".avi") else ".mp4")
            if out:
                self.run("Hiding your file", False, embed_file, self.paths["carrier"], out, self.paths["secret"], self.report)

        button(a, "Hide file and save video", hide, image=icon("shield", 20, TEXT)).pack(fill="x", pady=(20, 0))

        self.picker(b, "stego", "Choose the video with the hidden file", "film", VIDEOS)

        def recover():
            if self.need("stego"):
                out = filedialog.askdirectory()
                if out:
                    self.run("Recovering your file", False, extract_file, self.paths["stego"], out, self.report)

        button(b, "Recover hidden file", recover).pack(fill="x", pady=(20, 0))

    # ---------- file to video ----------
    def build_video(self, f):
        a, b = self.tool(
            f, "File to video", "Pick a file, then choose a video quality preset", "Create video", "Restore file"
        )
        cards = {}
        chosen = ["1080p Medium"]

        def select(name):
            chosen[0] = name
            for n, c in cards.items():
                c.configure(border_color=MINT if n == name else LINE, fg_color=HOVER if n == name else CARD)

        def estimate(path):
            for e in estimate_all_presets(path, fps=30):
                if e["name"] in cards:
                    cards[e["name"]].configure(
                        text=f"{e['name']}\n{e['desc']}\n~{e['est_size_mb']:.1f} MB  |  {e['duration_sec']:.1f}s"
                    )

        self.picker(a, "input", "Choose a file", "file", after=estimate)

        grid = ctk.CTkFrame(a, fg_color="transparent")
        grid.pack(fill="x", pady=(10, 8))
        names = [
            "480p Low", "480p Medium", "480p Ultra",
            "720p Medium", "720p Ultra", "1080p Medium",
            "1080p Mega", "2K Mega", "4K Ultimate",
        ]
        for i, n in enumerate(names):
            grid.grid_columnconfigure(i % 3, weight=1, uniform="q")
            ico = "shield" if n.endswith(("Low", "Medium")) else "star" if "4K" in n else "bolt"
            cards[n] = card(grid, ico, n, lambda n=n: select(n), height=112)
            cards[n].grid(row=i // 3, column=i % 3, padx=6, pady=6, sticky="ew")
        select(chosen[0])

        def create():
            if self.need("input"):
                out = self.save_as("Video", ".mp4")
                if out:
                    self.run(
                        "Creating your video", True, encode_file_to_binary_video,
                        self.paths["input"], out, chosen[0], 30, self.report, self.controller,
                    )

        button(a, "Create video", create).pack(fill="x", pady=(12, 0))

        self.picker(b, "packed", "Choose a LyraFrame video", "film", VIDEOS)

        def restore():
            if self.need("packed"):
                out = filedialog.askdirectory()
                if out:
                    self.run(
                        "Restoring your file", True, decode_binary_video_to_file,
                        self.paths["packed"], out, self.report, self.controller,
                    )

        button(b, "Restore file", restore).pack(fill="x", pady=(20, 0))

    # ---------- split ----------
    def build_split(self, f):
        a, b = self.tool(
            f, "Split into parts", "Pick a large file, a quality, and the number of video parts", "Create parts", "Join parts"
        )
        styles = {
            "480p Ultra": ("shield", "Small frame"),
            "720p Ultra": ("film", "HD"),
            "1080p Medium": ("star", "Recommended"),
            "1080p Mega": ("bolt", "Fast"),
            "2K Mega": ("split", "Fewest frames"),
        }
        packs = []
        cards = {}
        chosen = ["1080p Medium", 2]

        def refresh(*_):
            for name, c in cards.items():
                p = next((p for p in packs if p["preset_name"] == name and p["part_count"] == chosen[1]), None)
                extra = f"~{p['est_mb_per_video']:.1f} MB each" if p else "Choose a file"
                active = name == chosen[0]
                c.configure(
                    text=f"{name}\n{styles[name][1]}\n{extra}",
                    border_color=MINT if active else LINE,
                    fg_color=HOVER if active else CARD,
                )

        seg_holder = ctk.CTkFrame(a, fg_color="transparent")
        seg_ref = [None]

        def _build_count_pills(counts):
            if seg_ref[0] is not None:
                seg_ref[0].destroy()
            labels = [f"{n} videos" for n in counts]
            seg_ref[0] = segmented_pills(
                seg_holder,
                values=labels,
                command=lambda v: (chosen.__setitem__(1, int(v.split()[0])), refresh()),
                default=labels[0],
                item_width=102,
                height=40,
            )
            seg_ref[0].pack()

        def load(path):
            packs[:] = generate_package_options(path)
            counts = sorted({p["part_count"] for p in packs})
            if counts:
                chosen[1] = counts[0]
                _build_count_pills(counts)
            refresh()

        self.picker(a, "big", "Choose a large file", "file", after=load)
        seg_holder.pack(pady=(14, 16))
        _build_count_pills([2])

        grid = ctk.CTkFrame(a, fg_color="transparent")
        grid.pack(fill="x", pady=(0, 8))
        for i, name in enumerate(styles):
            grid.grid_columnconfigure(i, weight=1, uniform="p")
            cards[name] = card(
                grid, styles[name][0], name, lambda n=name: (chosen.__setitem__(0, n), refresh()), height=144
            )
            cards[name].grid(row=0, column=i, padx=5, sticky="ew")
        refresh()

        def create():
            if self.need("big"):
                out = filedialog.askdirectory()
                if out:
                    self.run(
                        "Creating video parts", True, encode_multipart_package,
                        self.paths["big"], out, chosen[0], chosen[1], 30, self.report, self.controller,
                    )

        button(a, "Create video parts", create).pack(fill="x", pady=(18, 0))

        self.picker(b, "parts", "Choose the folder with the parts", "folder", folder=True)

        def join():
            if self.need("parts"):
                out = filedialog.askdirectory()
                if out:
                    self.run(
                        "Joining your parts", True, decode_multipart_folder,
                        self.paths["parts"], out, self.report, self.controller,
                    )

        button(b, "Join and restore file", join).pack(fill="x", pady=(20, 0))

    # ---------- loading screen ----------
    def report(self, value):
        self.progress = value

    def run(self, title, stoppable, func, *args):
        self.busy = True
        self.progress = 0.0
        result = []
        self.controller.reset()

        o = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        o.place(relwidth=1, relheight=1)

        mid = ctk.CTkFrame(o, fg_color="transparent")
        mid.place(relx=0.5, rely=0.5, anchor="center")

        cv = Canvas(mid, width=320, height=240, bg=BG, highlightthickness=0)
        cv.pack(pady=(0, 6))
        ring = cv.create_arc(45, 5, 275, 235, style="arc", outline=MINT, width=5, extent=90)
        bars = [cv.create_line(0, 0, 0, 0, fill=MINT, width=9, capstyle="round") for _ in range(7)]

        head = label(mid, title, 24, bold=True)
        status = label(mid, "", 13, MUTED, pady=(6, 4))
        bar = ctk.CTkProgressBar(mid, width=420, height=8, progress_color=MINT, fg_color=LINE)
        bar.pack(pady=14)
        bar.set(0)

        row = ctk.CTkFrame(mid, fg_color="transparent")
        row.pack(pady=10)

        def pause():
            if self.controller.is_paused():
                self.controller.resume()
                pb.configure(text="Pause")
            else:
                self.controller.pause()
                pb.configure(text="Resume")

        if stoppable:
            pb = button(row, "Pause", pause, False, width=116)
            pb.pack(side="left", padx=6)
            button(row, "Stop", self.controller.stop, False, width=116).pack(side="left", padx=6)

        def work():
            try:
                result.extend(func(*args))
            except Exception as exc:
                result.extend((False, f"Something went wrong: {exc}"))

        threading.Thread(target=work, daemon=True).start()
        start = time.time()
        tips = [
            "Take a slow breath in...",
            "...and let it out.",
            "Relax your shoulders.",
            "Good time for a sip of water.",
            "Look far away and rest your eyes.",
        ]

        def animate():
            t = time.time() - start
            if not result:
                paused = self.controller.is_paused()
                if not paused:
                    cv.itemconfigure(ring, start=-t * 110 % 360)
                    for i, item in enumerate(bars):
                        x = 100 + i * 20
                        h = 18 + 32 * (1 + math.sin(t * 2.4 - i * 0.7)) / 2
                        cv.coords(item, x, 120 - h, x, 120 + h)
                bar.set(self.progress)
                status.configure(
                    text="Paused" if paused else f"{self.progress:.0%}   •   {int(t)}s   •   {tips[int(t / 6) % len(tips)]}"
                )
                self.after(33, animate)
                return

            ok, msg = result
            self.busy = False
            head.configure(text="All done" if ok else "That didn't finish", text_color=MINT if ok else ERROR_SOFT)
            status.configure(text=msg)
            bar.set(1.0 if ok else self.progress)
            cv.delete("all")
            cv.create_oval(90, 50, 230, 190, outline=MINT if ok else ERROR_SOFT, width=6)
            cv.create_line(
                *((125, 122, 152, 148, 198, 96) if ok else (160, 86, 160, 140)),
                fill=TEXT, width=9, capstyle="round",
            )
            for w in row.winfo_children():
                w.destroy()
            button(row, "Continue", o.destroy, width=180).pack()

        animate()

    def close(self):
        if not self.busy:
            self.destroy()
        elif messagebox.askyesno("Still working", "A task is running. Stop it and close?"):
            self.controller.stop()
            self.after(800, self.destroy)