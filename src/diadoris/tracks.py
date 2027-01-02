"""Vertical four-track timeline with per-track cells and linked thumbnails."""

import bisect
from itertools import accumulate
import tkinter as tk
from tkinter import ttk, font
from PIL import ImageTk
from tkinterdnd2 import DND_FILES
from .render import Renderer, fit_image
from .ui_standard import hint_origin
from .windows_dpi import pixels
from .widgets import BG, PANEL, TEXT, GOLD, LINE


class TrackTable(ttk.Frame):
    def __init__(self, parent, owner):
        super().__init__(parent)
        self.owner = owner
        self.px = px = pixels(self)
        self.xs = [
            0,
            *accumulate(map(px, (245, 80, 116, 205, 75, 75, 180, 75, 75, 180, 75, 75, 125))),
        ]
        self.ys = [0]
        self.data = {}
        self.selected = set()
        self.current_row = -1
        self.column = 0
        self.drag = None
        self._notice_timer = None
        self.header = tk.Canvas(self, height=px(51), bg=PANEL, highlightthickness=0)
        self.canvas = tk.Canvas(self, bg=BG, takefocus=True, highlightthickness=0)
        self.header.grid(row=0, column=0, sticky="ew")
        self.canvas.grid(row=1, column=0, sticky="nsew")
        h = ttk.Scrollbar(self, orient="horizontal", command=self.scroll_x)
        v = ttk.Scrollbar(self, command=self.canvas.yview)
        h.grid(row=2, column=0, sticky="ew")
        v.grid(row=1, column=1, sticky="ns")
        self.canvas.configure(xscrollcommand=h.set, yscrollcommand=v.set)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.canvas.bind("<Button-1>", self.press)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind(
            "<Double-Button-1>",
            lambda e: (
                self.owner.double_click(*self.cell(e.x, e.y))
                if not owner.task
                else None
            ),
        )
        self.canvas.bind("<Button-3>", self.context)
        self.canvas.bind(
            "<MouseWheel>",
            lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"),
        )
        self.canvas.bind("<Button-4>", lambda _: self.canvas.yview_scroll(-1, "units"))
        self.canvas.bind("<Button-5>", lambda _: self.canvas.yview_scroll(1, "units"))
        self.canvas.drop_target_register(DND_FILES)
        self.canvas.dnd_bind("<<Drop>>", self.drop)
        tr = owner.tr
        labels = [
            tr("Bild / Video", "Image / video"),
            tr("Dauer", "Duration"),
            tr("Übergang", "Transition"),
            tr("Titel / Bild", "Title / image"),
            tr("Versatz", "Offset"),
            tr("Dauer", "Duration"),
            tr("Datei", "File"),
            tr("Versatz", "Offset"),
            tr("Dauer", "Duration"),
            tr("Datei", "File"),
            tr("Versatz", "Offset"),
            tr("Dauer", "Duration"),
            tr("Anfang", "Start"),
        ]
        for c, label in enumerate(labels):
            self.header.create_text(
                self.xs[c] + px(6), px(38), anchor="w", text=label, fill=TEXT
            )
            self.header.create_line(self.xs[c], px(26), self.xs[c], px(51), fill=LINE)
        for c, label in [
            (0, tr("Spur 1 · Hauptbilder und Videos", "Track 1 · Images and videos")),
            (
                3,
                tr(
                    "Spur 2 · Titel und Überlagerungen", "Track 2 · Titles and overlays"
                ),
            ),
            (6, "Audio 1"),
            (9, "Audio 2"),
            (12, tr("Zeit", "Time")),
        ]:
            self.header.create_text(
                self.xs[c] + px(6), px(13), anchor="w", text=label, fill=GOLD
            )
        self.header.configure(scrollregion=(0, 0, self.xs[-1], px(51)))

    def scroll_x(self, *args):
        self.canvas.xview(*args)
        self.header.xview_moveto(self.canvas.xview()[0])

    def cell(self, x, y):
        return (
            min(
                len(self.ys) - 2,
                max(0, bisect.bisect_right(self.ys, self.canvas.canvasy(y)) - 1),
            ),
            min(12, max(0, bisect.bisect_right(self.xs, self.canvas.canvasx(x)) - 1)),
        )

    def drop(self, event):
        if not self.owner.task:
            r, c = self.cell(
                event.x_root - self.canvas.winfo_rootx(),
                event.y_root - self.canvas.winfo_rooty(),
            )
            self.owner.dropped(self.tk.splitlist(event.data), c, r)
        return "copy"

    def press(self, event):
        if self.owner.task:
            return
        self.canvas.focus_set()
        r, c = self.cell(event.x, event.y)
        self.select(r, c, event.state)
        self.drag = (r, c, event.x, event.y)

    def _clear_defaults_notice(self):
        if self._notice_timer is not None:
            self.after_cancel(self._notice_timer)
            self._notice_timer = None
        self.canvas.delete("defaults_notice")

    def show_defaults_notice(self, x, y, message):
        # Canvas items leave clicks, wheel input and keyboard focus on the track.
        self._clear_defaults_notice()
        canvas = self.canvas
        px = self.px
        tag = "defaults_notice"
        label = canvas.create_text(0, 0, text=message, anchor="nw", fill=TEXT, tags=tag)
        l, t, r, b = canvas.bbox(label)
        w, h = r - l + 2 * px(8), b - t + 2 * px(4)
        left, top = hint_origin((0, 0, canvas.winfo_width(), canvas.winfo_height()),
                                (x, y, 1, 1), (w, h), px(6))
        left, top = canvas.canvasx(left), canvas.canvasy(top)
        back = canvas.create_rectangle(left, top, left+w-1, top+h-1, fill="#303030",
                                       outline="#858585", tags=tag)
        canvas.tag_lower(back, label)
        canvas.move(label, left+px(8)-l, top+px(4)-t)
        self._notice_timer = self.after(1600, self._clear_defaults_notice)

    def select(self, r, c, modifiers=0):
        self._clear_defaults_notice()
        group = self.owner.group_for_column(c)
        key = self.data.get((r, c))
        if modifiers & 1 and self.current_row >= 0:
            self.selected = {
                self.data.get((i, group * 3))
                for i in range(min(r, self.current_row), max(r, self.current_row) + 1)
            }
        elif modifiers & 4 and key:
            self.selected.symmetric_difference_update([key])
        else:
            self.selected = {key} if key else set()
        self.selected.discard(None)
        self.current_row, self.column = r, c
        self.highlight()
        self.owner.cell_selected(r, c)

    def highlight(self):
        for (r, c), key in self.data.items():
            color = (
                "#584a2c"
                if key in self.selected
                else (PANEL if r % 2 == 0 else "#181818")
            )
            self.canvas.itemconfigure(f"cell-{r}-{c}", fill=color)

    def release(self, event):
        if self.owner.task or not self.drag:
            return
        r, c, x, y = self.drag
        self.drag = None
        if abs(event.y - y) + abs(event.x - x) > 6 and (key := self.data.get((r, c))):
            row, col = self.cell(event.x, event.y)
            self.owner.move_entry(key, col, row)

    def context(self, event):
        self._clear_defaults_notice()
        if self.owner.task:
            return
        r, c = self.cell(event.x, event.y)
        if self.data.get((r, c)) not in self.selected:
            self.select(r, c)
        self.owner.context_menu(event)

    def refresh(self):
        self._clear_defaults_notice()
        o = self.owner
        p = o.project
        starts = p.starts()
        tr = o.tr
        self.canvas.delete("all")
        self.data.clear()
        self.photos = []
        self.ys = [0]
        o.rows = []
        px = self.px
        thumb_size = px(96), px(54)
        thumbnail = Renderer(p, thumb_size)
        font_ = font.nametofont("TkDefaultFont", root=self)

        def draw(row, col, text, key=None, picture=None):
            l, r = self.xs[col : col + 2]
            t, b = self.ys[-2:]
            self.canvas.create_rectangle(
                l,
                t,
                r,
                b,
                fill=PANEL if row % 2 == 0 else "#181818",
                outline=LINE,
                tags=f"cell-{row}-{col}",
            )
            if key:
                self.data[row, col] = key
            if picture is not None:
                photo = ImageTk.PhotoImage(picture, master=self)
                self.photos.append(photo)
                self.canvas.create_image(l + px(4), (t + b) / 2, image=photo, anchor="w")
                l += photo.width() + px(6)
            label = text
            if font_.measure(label) > r - l - px(8):
                while label and font_.measure(label + "…") > r - l - px(8):
                    label = label[:-1]
                label += "…"
            self.canvas.create_text(
                l + px(4), (t + b) / 2, anchor="w", text=label, fill=TEXT
            )

        try:
            for i, s in enumerate(p.slides):
                tracks = [
                    [c for c in seq if c.anchor == s.id]
                    for seq in (p.overlays, p.audio1, p.audio2)
                ]
                for sub in range(max(1, *map(len, tracks))):
                    row = len(o.rows)
                    o.rows.append((s.id, sub))
                    self.ys.append(self.ys[-1] + px(78 if sub == 0 else 46))
                    if sub == 0:
                        try:
                            pic = thumbnail.slide(s, min(1, s.duration / 2))[0]
                        except (OSError, ValueError, RuntimeError):
                            pic = None
                        draw(row, 0, f"{i + 1:02d} · {s.name}", s.id, pic)
                        draw(row, 1, f"{s.duration:g} s", s.id)
                        cut = s.kind == "video" or (
                            i + 1 < len(p.slides) and p.slides[i + 1].kind == "video"
                        )
                        transition = "cut" if cut else s.transition
                        name = {
                            "cut": tr("Schnitt", "Cut"),
                            "fade": tr("Blende", "Fade"),
                            "black": tr("Schwarz", "Black"),
                        }[transition]
                        draw(
                            row,
                            2,
                            name
                            + (
                                f" · {s.transition_duration:g} s"
                                if transition != "cut"
                                else ""
                            ),
                            s.id,
                        )
                        draw(row, 12, o.timestamp(starts[s.id]), s.id)
                    for group, entries in enumerate(tracks, 1):
                        col = group * 3
                        if sub >= len(entries):
                            if sub == 0:
                                seq = (p.overlays, p.audio1, p.audio2)[group - 1]
                                names = [
                                    c.name
                                    for c in seq
                                    if starts[c.anchor]
                                    < starts[s.id]
                                    < p.clip_window(c)[1]
                                ]
                                if names:
                                    draw(row, col, "↳ " + ", ".join(names))
                            continue
                        c = entries[sub]
                        pic = None
                        if group == 1:
                            try:
                                pic = (
                                    thumbnail.title(c.title)[0]
                                    if c.title
                                    else fit_image(
                                        thumbnail.pair(c.resource)[0], thumb_size
                                    )
                                )
                            except (OSError, ValueError, RuntimeError):
                                pass
                        draw(row, col, c.name, c.id, pic)
                        draw(row, col + 1, f"{c.offset:+g} s", c.id)
                        draw(row, col + 2, f"{c.duration:g} s", c.id)
            self.ys.append(self.ys[-1] + px(56))
            for col in (0, 3):
                draw(len(o.rows), col, "＋ " + tr("Hinzufügen", "Add"))
        finally:
            thumbnail.close()
        self.canvas.configure(scrollregion=(0, 0, self.xs[-1], self.ys[-1]))
        self.current_row = min(self.current_row, len(o.rows) - 1)
        self.selected.intersection_update(self.data.values())
        self.highlight()
