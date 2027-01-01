"""Dark desktop controls and stereoscopic preview."""

import math
import time
import tkinter as tk
from tkinter import ttk
from . import ui_standard
from .windows_dpi import pixels
from PIL import Image, ImageTk
from .titlebar import install_tk_titlebars

BG = "#111111"
PANEL = "#202020"
SURFACE = "#181818"
LINE = "#333333"
TEXT = "#f2f2f2"
GOLD = "#c6a95e"


def theme(root):
    root.configure(background=BG)
    install_tk_titlebars(root)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(
        ".",
        background=BG,
        foreground=TEXT,
        fieldbackground=PANEL,
        bordercolor=LINE,
        lightcolor=LINE,
        darkcolor=LINE,
        focuscolor=GOLD,
    )
    for name in ("TButton", "TCombobox", "TSpinbox", "TEntry", "Horizontal.TScale"):
        style.configure(
            name, background=SURFACE, foreground=TEXT, arrowcolor=GOLD, padding=4
        )
        style.map(
            name,
            background=[("active", "#282828")],
            foreground=[("disabled", "#888888")],
        )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", PANEL)],
        selectbackground=[("readonly", PANEL)],
        selectforeground=[("readonly", TEXT)],
    )
    style.configure("TCheckbutton", indicatorbackground=PANEL)
    style.map("TCheckbutton", indicatorbackground=[("selected", "#9c7c38")])
    style.configure("Horizontal.TProgressbar", background="#9c7c38", troughcolor=LINE)
    ui_standard.control_colors(style, numbers=True)
    for key, value in [
        ("background", PANEL),
        ("foreground", TEXT),
        ("selectBackground", GOLD),
        ("selectForeground", BG),
        ("insertBackground", TEXT),
    ]:
        root.option_add("*Listbox." + key, value)
        root.option_add("*Text." + key, value)
    for key, value in [
        ("background", SURFACE),
        ("foreground", TEXT),
        ("activeBackground", "#282828"),
        ("activeForeground", GOLD),
    ]:
        root.option_add("*Menu." + key, value)


def preview_border_px(displayed_image_width):
    return max(16, round(max(0, displayed_image_width) * .030) + 2)


def preview_size(image_size, viewport):
    """Fit in physical display pixels, reserving the complete black surround."""
    iw, ih = image_size
    w, h = (max(1, int(n)) for n in viewport)
    # A monotone search avoids rounding oscillations around the 3% boundary.
    low, high = 0., min(w/iw, h/ih)
    for _ in range(40):
        factor = (low + high)/2
        size = (max(1, round(iw*factor)), max(1, round(ih*factor)))
        border = preview_border_px(size[0])
        if size[0] + 2*border <= w and size[1] + 2*border <= h:
            low = factor
        else:
            high = factor
    size = (max(1, round(iw*low)), max(1, round(ih*low)))
    border = preview_border_px(size[0])
    return size, border


class Preview(tk.Canvas):
    def __init__(self, parent, **kwargs):
        super().__init__(
            parent, bg="black", highlightthickness=0, takefocus=True, **kwargs
        )
        self.image = None
        self.safe = True
        self.subdivisions = 0
        self.reference = "image"
        self.mode = "anaglyph"
        self.bind("<Configure>", lambda _: self.redraw())

    def picture_rect(self):
        w, h = self.winfo_width(), self.winfo_height()
        size = self.image.size if self.image else (16, 9)
        (width, height), _ = preview_size(size, (w, h))
        return (w - width) / 2, (h - height) / 2, width, height

    def set_image(self, image):
        self.image = image
        self.redraw()

    def redraw(self):
        self.delete("all")
        x, y, w, h = self.picture_rect()
        if self.image:
            self.photo = ImageTk.PhotoImage(
                self.image.resize((w, h), Image.Resampling.BILINEAR), master=self
            )
            self.create_image(x, y, image=self.photo, anchor="nw")
        eyes = 2 if self.mode in ("parallel", "cross") else 1
        for eye in range(eyes):
            width = w / eyes
            left = x + eye * width
            if self.safe:
                self.create_rectangle(
                    left + 0.1 * width,
                    y + 0.1 * h,
                    left + 0.9 * width,
                    y + 0.9 * h,
                    outline="#9c7c38",
                    dash=(4, 3),
                )
            start, length = (0.1, 0.8) if self.reference == "safe" else (0, 1)
            for i in range(1, self.subdivisions):
                pos = start + length * i / self.subdivisions
                for coords in [
                    (
                        left + width * pos,
                        y + start * h,
                        left + width * pos,
                        y + (start + length) * h,
                    ),
                    (
                        left + width * start,
                        y + h * pos,
                        left + width * (start + length),
                        y + h * pos,
                    ),
                ]:
                    self.create_line(*coords, fill="#999999", dash=(2, 3))


class Meter(tk.Canvas):
    def __init__(self, parent, preview):
        px = pixels(parent)
        super().__init__(parent, width=px(90), background=BG, highlightthickness=0)
        self.preview = preview
        self.bind("<Configure>", lambda _: self.redraw())
        self.bind("<Button-1>", lambda _: self.reset())
        self.reset()

    def reset(self):
        self.levels = [-60.0, -60.0]
        self.peaks = self.levels.copy()
        self.clip = [False, False]
        self.until = [0.0, 0.0]
        self.redraw()

    def set_levels(self, values):
        now = time.monotonic()
        for i, v in enumerate(values):
            self.levels[i] = max(-60.0, 20 * math.log10(max(1e-10, float(v))))
            self.clip[i] |= v >= 1.0
            if self.levels[i] >= self.peaks[i] or now > self.until[i]:
                self.peaks[i] = self.levels[i]
                self.until[i] = now + 1.5
        self.redraw()

    def redraw(self):
        self.delete("all")
        _, top, _, h = self.preview.picture_rect()
        px = pixels(self)
        self.create_text(px(32), top - px(18), text="dBFS", fill=TEXT)
        for i, x in enumerate((px(9), px(31))):
            self.create_rectangle(
                x,
                top - px(8),
                x + px(15),
                top - px(4),
                fill="#df4741" if self.clip[i] else "#402322",
                outline="",
            )
            for db in range(-60, 0):
                pos = top + (-db - 1) * h / 60
                col = "#df4741" if db >= -3 else "#d7b640" if db >= -12 else "#48ae66"
                self.create_rectangle(
                    x,
                    pos,
                    x + px(15),
                    pos + max(1, h / 60 - 1),
                    fill=col if self.levels[i] >= db else "#242a25",
                    outline="",
                )
            y = top + min(60, max(0, -self.peaks[i])) * h / 60
            self.create_line(x, y, x + px(15), y, fill=TEXT)
            self.create_text(x + px(7), top + h + px(9), text="LR"[i], fill=TEXT)
        # On short, high-DPI previews three dB can be less than one digit high.
        # Keep each number at its exact level and offset only the crowded label.
        for level in (0, -3, -6, -12, -18, -24, -36, -48, -60):
            x = px(80) if level == -3 and px(96) > 96 and h / 20 < px(12) else px(65)
            self.create_text(x, top - level * h / 60, text=str(level), fill=TEXT)


class ScrollPanel(ttk.Frame):
    def __init__(self, parent, width=420):
        super().__init__(parent)
        px = pixels(self)
        self.canvas = tk.Canvas(
            self, width=px(width), height=px(300), bg=BG, highlightthickness=0
        )
        bar = ttk.Scrollbar(self, command=self.canvas.yview)
        bar.pack(side="right", fill="y")
        self.canvas.configure(yscrollcommand=bar.set)
        self.canvas.pack(fill="both", expand=True)
        self.content = ttk.Frame(self.canvas, padding=7)
        item = self.canvas.create_window(0, 0, window=self.content, anchor="nw")
        self.canvas.bind(
            "<Configure>", lambda e: self.canvas.itemconfigure(item, width=e.width)
        )
        self.content.bind(
            "<Configure>",
            lambda _: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        top = self.winfo_toplevel()

        def wheel(event):
            widget = self.winfo_containing(event.x_root, event.y_root)
            if widget and str(widget).startswith(str(self) + "."):
                self.canvas.yview_scroll(
                    -1 if event.num == 4 or getattr(event, "delta", 0) > 0 else 1,
                    "units",
                )
                return "break"

        for key in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            top.bind(key, wheel, add="+")
