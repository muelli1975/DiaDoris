"""Stereo title editor using the same renderer as the exported show."""

from . import ui_standard as ui
import copy
import math
import tkinter as tk
from pathlib import Path
from tkinter import ttk, font, filedialog
from PIL import Image, ImageColor
from .model import Element, GRADIENTS
from .render import Renderer, preview_pair
from .widgets import Preview, GOLD
from .windows_dpi import pixels
from .dialogs import FormDialog, choices
from .controls_guide import show_guide

IMAGE_TYPES = [
    ("Images", "*.png *.jpg *.jpeg *.webp *.avif *.tif *.tiff *.bmp *.jps *.pns *.mpo")
]


class ColourDialog(FormDialog):
    def __init__(self, parent, colour, tr):
        super().__init__(parent, tr("Farbe auswählen", "Choose colour"), tr)
        self.rgb = []
        self.preview = tk.Canvas(self.form, height=48, highlightthickness=0)
        self.preview.grid(row=0, columnspan=2, sticky="ew", pady=ui.HALF_CONTROL)
        for i, (label, value) in enumerate(
            zip(
                (tr("Rot", "Red"), tr("Grün", "Green"), tr("Blau", "Blue")),
                ImageColor.getrgb(colour)[:3],
            ),
            1,
        ):
            ttk.Label(self.form, text=label).grid(row=i, column=0, sticky="w")
            var = tk.DoubleVar(self, value)
            self.rgb.append(var)
            ttk.Scale(
                self.form, from_=0, to=255, variable=var, command=lambda _: self.paint()
            ).grid(row=i, column=1, sticky="ew")
        self.paint()

    def paint(self):
        self.value = "#" + "".join(f"{round(v.get()):02x}" for v in self.rgb)
        self.preview.configure(background=self.value)

    def apply(self):
        self.paint()


class TitleEditor(FormDialog):
    def __init__(self, project, title, tr, parent):
        super().__init__(parent, tr("Titel gestalten", "Design title"), tr)
        self.project, self.design = project, title
        self.renderer = Renderer(project)
        pw = min(960, project.width)
        self.preview_renderer = Renderer(
            project, (pw, max(1, round(pw * project.height / project.width)))
        )
        self.history = []
        self.loading = True
        self.drag = None
        self.guides = []
        self.scroll.pack_forget()
        self.scroll.pack(side="left", fill="y")
        right = ttk.Frame(self.body)
        right.pack(side="left", expand=True, fill="both")
        px = pixels(self)
        self.canvas = Preview(right, width=px(650), height=px(420))
        self.canvas.pack(fill="both", expand=True)
        self.elements = tk.Listbox(
            self.form, selectmode="extended", exportselection=False, height=5
        )
        self.elements.grid(row=0, columnspan=2, sticky="ew")
        self.elements.bind("<<ListboxSelect>>", lambda _: self.load_element())
        self.keys = []

        def buttons(items):
            row = ttk.Frame(self.form)
            row.grid(row=self.form.grid_size()[1], columnspan=2, sticky="ew")
            for label, cb in items:
                ttk.Button(row, text=label, command=cb).pack(
                    side="left", padx=2, pady=2
                )

        buttons(
            [
                ("+ Text", self.add_text),
                (tr("+ Grafik", "+ Graphic"), self.add_graphic),
                ("−", self.remove_element),
            ]
        )
        buttons(
            [
                (tr("Ebene höher", "Layer up"), lambda: self.reorder(1)),
                (tr("Ebene tiefer", "Layer down"), lambda: self.reorder(-1)),
            ]
        )
        ttk.Label(self.form, text="Text").grid(
            row=self.form.grid_size()[1], columnspan=2, sticky="w"
        )
        self.text = tk.Text(self.form, height=3, width=20, wrap="word", undo=True)
        self.text.grid(row=self.form.grid_size()[1], columnspan=2, sticky="ew")
        self.text.bind("<<Modified>>", self.text_changed)
        families = sorted(set(font.families(self)) | {e.font for e in title.elements})
        self.field("font", tr("Schrift", "Font"), "Segoe UI", choices(families))
        fields = [
            ("size", "Schriftgröße (px)", "Font size (px)", 72.0, (0.1, 10000, 1)),
            ("bold", "Fett", "Bold", False, None),
            ("italic", "Kursiv", "Italic", False, None),
            (
                "color",
                "Textfarbe (#RGB / #RRGGBB)",
                "Text colour (#RGB / #RRGGBB)",
                "#ffffff",
                None,
            ),
            (
                "align",
                "Ausrichtung",
                "Alignment",
                "center",
                [
                    ("left", tr("Links", "Left")),
                    ("center", tr("Mitte", "Centre")),
                    ("right", tr("Rechts", "Right")),
                ],
            ),
            ("scale", "Grafikgröße (%)", "Graphic size (%)", 100.0, (0.1, 100000, 0.1)),
            ("width_px", "Grafikbreite (px)", "Graphic width (px)", 1.0, (0.1, 1e8, 1)),
            ("height_px", "Grafikhöhe (px)", "Graphic height (px)", 1.0, (0.1, 1e8, 1)),
            ("depth", "Tiefe (‰)", "Depth (‰)", 0.0, (-1000, 1000, 0.5)),
            ("shadow", "Schlagschatten", "Drop shadow", True, None),
            ("outline", "Umriss (px)", "Outline (px)", 0.0, (0, 100, 0.5)),
            ("shadow_opacity", "Schatten (%)", "Shadow (%)", 60.0, (0, 100, 1)),
            (
                "shadow_offset",
                "Schattenversatz (px)",
                "Shadow offset (px)",
                3.0,
                (-100, 100, 0.5),
            ),
            ("shadow_blur", "Weichzeichnung (px)", "Blur (px)", 6.0, (0, 100, 0.5)),
        ]
        for k, de, en, value, opts in fields:
            self.field(
                k,
                tr(de, en),
                value,
                choices=opts if isinstance(opts, list) else None,
                bounds=opts if isinstance(opts, tuple) else None,
            )
        self.element_fields = ["font"] + [f[0] for f in fields]
        buttons(
            [
                (
                    tr("Textfarbe wählen …", "Choose text colour …"),
                    lambda: self.pick_colour("color"),
                )
            ]
        )
        self.depth_slider = ttk.Scale(
            self.form, from_=-50, to=50, command=self.slide_depth
        )
        self.depth_slider.grid(row=self.form.grid_size()[1], columnspan=2, sticky="ew")
        buttons(
            [
                (tr("Originalgröße", "Original size"), self.original_size),
                (tr("In Titelbereich einpassen", "Fit title area"), self.fit_graphic),
            ]
        )
        positions = ttk.Frame(self.form)
        positions.grid(row=self.form.grid_size()[1], columnspan=2)
        for i, sym in enumerate(("↖", "↑", "↗", "←", "●", "→", "↙", "↓", "↘")):
            ttk.Button(
                positions, text=sym, width=3, command=lambda i=i: self.position(i)
            ).grid(row=i // 3, column=i % 3)
        self.field(
            "background",
            tr("Hintergrund", "Background"),
            title.background,
            [
                ("transparent", tr("Transparent", "Transparent")),
                ("solid", tr("Einfarbig", "Solid colour")),
                ("gradient", tr("Farbverlauf", "Gradient")),
                ("image", tr("Bild", "Image")),
            ],
        )
        self.field(
            "gradient",
            tr("Verlauf", "Gradient"),
            next(
                (
                    i
                    for i, (_, a, b) in enumerate(GRADIENTS)
                    if (a, b) == (title.top, title.bottom)
                ),
                0,
            ),
            list(enumerate(x[0] for x in GRADIENTS)),
        )
        for k, de, en in [("top", "Oben", "Top"), ("bottom", "Unten", "Bottom")]:
            self.field(k, tr(de, en) + " (#RRGGBB)", getattr(title, k))
        buttons(
            [
                (tr("Farbe oben …", "Top colour …"), lambda: self.pick_colour("top")),
                (
                    tr("Farbe unten …", "Bottom colour …"),
                    lambda: self.pick_colour("bottom"),
                ),
            ]
        )
        buttons(
            [
                (tr("Verlauf umkehren", "Reverse gradient"), self.reverse_gradient),
                (tr("Hintergrundbild …", "Background image …"), self.choose_background),
            ]
        )
        self.field(
            "fit",
            tr("Hintergrund einpassen", "Background fitting"),
            title.fit,
            [
                ("fit", tr("Mit Rändern", "Fit")),
                ("crop", tr("Bildfüllend", "Crop to fill")),
            ],
        )
        for k, label in [
            ("crop_x", tr("Ausschnitt horizontal (%)", "Crop horizontal (%)")),
            ("crop_y", tr("Ausschnitt vertikal (%)", "Crop vertical (%)")),
        ]:
            self.field(k, label, getattr(title, k) * 100, bounds=(0, 100, 1))
        self.field("safe", "Safe Area", True)
        self.field("magnet", tr("Magnet", "Snap"), True)
        self.field(
            "grid",
            tr("Raster", "Grid"),
            0,
            [(0, tr("Aus", "Off"))] + [(n, f"{n} × {n}") for n in (3, 4, 6, 9, 12)],
        )
        self.field(
            "reference",
            tr("Bezug", "Reference"),
            "safe",
            [
                ("safe", tr("Titelbereich", "Title area")),
                ("image", tr("Gesamtbild", "Whole image")),
            ],
        )
        self.note = ttk.Label(right)
        self.note.pack(fill="x")
        ttk.Button(
            right,
            text=tr("Tastaturbefehle · F1", "Keyboard shortcuts · F1"),
            command=self.help,
        ).pack(anchor="e")
        for k, var in self.variables.items():
            var.trace_add("write", lambda *_, k=k: self.field_changed(k))
        for seq, callback in [
            ("<Button-1>", self.press),
            ("<B1-Motion>", self.move),
            ("<ButtonRelease-1>", self.release),
            ("<KeyPress>", self.key),
            ("<Control-MouseWheel>", self.wheel),
            ("<Control-Button-4>", self.wheel),
            ("<Control-Button-5>", self.wheel),
            ("<Button-3>", self.context),
        ]:
            self.canvas.bind(seq, callback)
        self.canvas.bind("<Configure>", lambda _: self.draw_selection(), add="+")
        self.bind("<F1>", lambda _: self.help())
        self.loading = False
        self.reload_elements()

    def destroy(self):
        self.renderer.close()
        self.preview_renderer.close()
        super().destroy()

    def selected(self):
        ids = {self.keys[i] for i in self.elements.curselection() if i < len(self.keys)}
        return [v for v in self.design.elements if v.id in ids]

    def reload_elements(self, ids=None):
        ids = set(ids if ids is not None else (e.id for e in self.selected()))
        self.elements.delete(0, "end")
        self.keys = []
        for i, e in enumerate(self.design.elements):
            label = (
                (e.text.replace("\n", " ") or "Text")
                if e.kind == "text"
                else Path(self.project.resource(e.resource).path).name
            )
            self.elements.insert("end", label[:50])
            self.keys.append(e.id)
            if e.id in ids:
                self.elements.selection_set(i)
        if self.keys and not self.elements.curselection():
            self.elements.selection_set(0)
        self.load_element()

    def remember(self):
        snapshot = copy.deepcopy(self.design)
        if not self.history or self.history[-1] != snapshot:
            self.history.append(snapshot)
        self.history = self.history[-50:]

    def undo(self):
        if self.history:
            self.design.__dict__.update(self.history.pop().__dict__)
            self.loading = True
            for k in ("background", "fit", "top", "bottom", "crop_x", "crop_y"):
                v = getattr(self.design, k)
                self.set(k, v * 100 if k.startswith("crop_") else v)
            self.loading = False
            self.reload_elements()

    def load_element(self):
        self.loading = True
        sel = self.selected()
        e = sel[0] if sel else None
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        if e:
            self.text.insert("1.0", e.text)
        self.text.edit_modified(False)
        self.text.configure(state="normal" if e and e.kind == "text" else "disabled")
        for k in self.element_fields:
            graphic = k in ("scale", "width_px", "height_px")
            self.enable(
                k, bool(e and (k == "depth" or graphic == (e.kind == "graphic")))
            )
            if not e:
                continue
            if k in ("width_px", "height_px"):
                if e.kind != "graphic":
                    continue
                value = (
                    self.renderer.pair(e.resource)[0].size[k == "height_px"] * e.scale
                )
            else:
                value = getattr(e, k)
                if k in ("scale", "shadow_opacity"):
                    value *= 100
            self.set(k, value)
        if e:
            self.depth_slider.set(max(-50, min(50, e.depth)))
        self.loading = False
        self.refresh()

    def slide_depth(self, value):
        if not self.loading and self.selected():
            self.set("depth", round(float(value), 2))

    def text_changed(self, event):
        if not self.text.edit_modified():
            return
        self.text.edit_modified(False)
        selected = self.selected()
        if not self.loading and selected and selected[0].kind == "text":
            self.remember()
            selected[0].text = self.text.get("1.0", "end-1c")
            self.refresh()

    def field_changed(self, k):
        if self.loading:
            return
        try:
            v = self.get(k)
            if k in ("color", "top", "bottom"):
                ImageColor.getrgb(v)
        except (ValueError, tk.TclError):
            return
        if k not in ("safe", "magnet", "grid", "reference"):
            self.remember()
            if k in self.element_fields:
                sel = self.selected()
                for e in (
                    sel
                    if k
                    in (
                        "depth",
                        "shadow",
                        "outline",
                        "shadow_opacity",
                        "shadow_offset",
                        "shadow_blur",
                        "color",
                    )
                    else sel[:1]
                ):
                    if k in ("width_px", "height_px"):
                        if e.kind == "graphic":
                            e.scale = (
                                v
                                / self.renderer.pair(e.resource)[0].size[
                                    k == "height_px"
                                ]
                            )
                    else:
                        setattr(
                            e, k, v / 100 if k in ("scale", "shadow_opacity") else v
                        )
            elif k == "gradient":
                _, self.design.top, self.design.bottom = GRADIENTS[v]
                self.design.background = "gradient"
                self.loading = True
                for field in ("top", "bottom", "background"):
                    self.set(field, getattr(self.design, field))
                self.loading = False
            else:
                setattr(self.design, k, v / 100 if k.startswith("crop_") else v)
        if k in ("scale", "width_px", "height_px", "depth"):
            self.load_element()
        else:
            self.refresh()

    def apply(self):
        for k in ("color", "top", "bottom"):
            ImageColor.getrgb(self.get(k))

    def refresh(self):
        self.canvas.safe = self.get("safe")
        self.canvas.subdivisions = self.get("grid")
        self.canvas.reference = self.get("reference")
        try:
            eyes = []
            for image in self.preview_renderer.title(self.design):
                matte = Image.new("RGBA", image.size, "black")
                matte.alpha_composite(image)
                eyes.append(matte.convert("RGB"))
            self.canvas.set_image(preview_pair(eyes))
            self.draw_selection()
            self.note.configure(text="")
        except (OSError, ValueError) as error:
            self.note.configure(text=str(error))

    def draw_selection(self):
        self.canvas.delete("selection")
        x, y, w, h = self.canvas.picture_rect()
        sx = w / self.project.width
        sy = h / self.project.height
        for e in self.selected():
            a, b, c, d = self.renderer.element_rect(e)
            l, t, r, bot = x + a * sx, y + b * sy, x + (a + c) * sx, y + (b + d) * sy
            self.canvas.create_rectangle(l, t, r, bot, outline=GOLD, tags="selection")
            if e.kind == "graphic":
                for cx, cy in [(l, t), (l, bot), (r, t), (r, bot)]:
                    self.canvas.create_rectangle(
                        cx - 3,
                        cy - 3,
                        cx + 3,
                        cy + 3,
                        fill=GOLD,
                        outline="",
                        tags="selection",
                    )
        for axis, v in self.guides:
            line = (
                (x + v * sx, y, x + v * sx, y + h)
                if axis == 0
                else (x, y + v * sy, x + w, y + v * sy)
            )
            self.canvas.create_line(*line, fill=GOLD, tags="selection")

    def coords(self, event):
        x, y, w, h = self.canvas.picture_rect()
        return (event.x - x) * self.project.width / w, (
            event.y - y
        ) * self.project.height / h

    def press(self, event):
        self.canvas.focus_set()
        x, y = self.coords(event)
        tolerance = 8 * self.project.width / self.canvas.picture_rect()[2]
        for e in reversed(self.design.elements):
            a, b, w, h = self.renderer.element_rect(e)
            if (
                a - tolerance <= x <= a + w + tolerance
                and b - tolerance <= y <= b + h + tolerance
            ):
                selected = self.selected()
                resize = (
                    e in selected
                    and e.kind == "graphic"
                    and min(abs(x - a), abs(x - a - w)) < tolerance
                    and min(abs(y - b), abs(y - b - h)) < tolerance
                )
                if e not in selected:
                    self.reload_elements([e.id])
                self.remember()
                self.drag = (
                    x,
                    y,
                    [(v, v.x, v.y, v.scale) for v in self.selected()],
                    resize,
                )
                return

    def move(self, event):
        if not self.drag:
            return
        x, y = self.coords(event)
        px, py, states, resize = self.drag
        for e, ex, ey, scale in states:
            if resize and len(states) == 1:
                cx, cy = ex * self.project.width, ey * self.project.height
                e.scale = max(
                    0.001,
                    scale
                    * math.hypot(x - cx, y - cy)
                    / max(1, math.hypot(px - cx, py - cy)),
                )
            else:
                e.x = ex + (x - px) / self.project.width
                e.y = ey + (y - py) / self.project.height
        self.guides = []
        if not resize and self.get("magnet") and not event.state & (0x8 | 0x20000):
            self.snap([s[0] for s in states])
        self.refresh()

    def release(self, event):
        self.drag = None
        self.guides = []
        self.load_element()

    def key(self, event):
        k = event.keysym.lower()
        ctrl = bool(event.state & 4)
        shift = bool(event.state & 1)
        if k in ("up", "down", "right", "left"):
            self.remember()
            for e in self.selected():
                if ctrl and shift and k in ("up", "down"):
                    if e.kind == "graphic":
                        e.scale *= 1.05 if k == "up" else 1 / 1.05
                else:
                    step = 10 if ctrl else 5 if shift else 1
                    e.x += (
                        {"left": -step, "right": step}.get(k, 0)
                    ) / self.project.width
                    e.y += ({"up": -step, "down": step}.get(k, 0)) / self.project.height
            self.load_element()
        elif k == "g":
            values = list(self.options["grid"])
            self.set(
                "grid",
                0
                if shift
                else values[(values.index(self.get("grid")) + 1) % len(values)],
            )
        elif ctrl and k == "r":
            self.fit_graphic() if shift else self.original_size()
        elif ctrl and k == "z":
            self.undo()
        elif ctrl and shift and k == "h":
            self.set("safe", not self.get("safe"))
        else:
            return
        return "break"

    def wheel(self, event):
        self.remember()
        step = event.delta / 120 if event.delta else (1 if event.num == 4 else -1)
        for e in self.selected():
            if e.kind == "graphic":
                e.scale *= (1.01 if event.state & (8 | 0x20000) else 1.05) ** step
        self.load_element()
        return "break"

    def context(self, event):
        menu = tk.Menu(self, tearoff=False)
        menu.add_command(
            label=self.tr("Originalgröße", "Original size"), command=self.original_size
        )
        menu.add_command(
            label=self.tr("In Titelbereich einpassen", "Fit title area"),
            command=self.fit_graphic,
        )
        menu.tk_popup(event.x_root, event.y_root)

    def add_text(self):
        self.remember()
        e = Element(text=self.tr("Neuer Text", "New text"))
        self.design.elements.append(e)
        self.reload_elements([e.id])

    def add_graphic(self):
        path = filedialog.askopenfilename(
            parent=self,
            title=self.tr("Grafik auswählen", "Choose graphic"),
            filetypes=IMAGE_TYPES,
        )
        if path:
            self.remember()
            e = Element(
                kind="graphic",
                resource=self.project.add_resource(path, "graphic").id,
                shadow=False,
            )
            self.design.elements.append(e)
            self.reload_elements([e.id])
            self.fit_graphic()

    def remove_element(self):
        self.remember()
        sel = self.selected()
        self.design.elements[:] = [e for e in self.design.elements if e not in sel]
        self.reload_elements()

    def reorder(self, delta):
        sel = self.selected()
        self.remember()
        for e in reversed(sel) if delta > 0 else sel:
            i = self.design.elements.index(e)
            self.design.elements.insert(
                max(0, min(len(self.design.elements) - 1, i + delta)),
                self.design.elements.pop(i),
            )
        self.reload_elements([e.id for e in sel])

    def pick_colour(self, key):
        try:
            colour = ImageColor.getrgb(self.get(key))
        except ValueError:
            colour = (255, 255, 255)
        dialog = ColourDialog(self, "#%02x%02x%02x" % colour[:3], self.tr)
        if dialog.show():
            self.set(key, dialog.value)

    def choose_background(self):
        path = filedialog.askopenfilename(
            parent=self,
            title=self.tr("Hintergrundbild auswählen", "Choose background image"),
            filetypes=IMAGE_TYPES,
        )
        if path:
            self.remember()
            self.design.image = self.project.add_resource(path, "graphic").id
            self.set("background", "image")

    def reverse_gradient(self):
        self.remember()
        self.design.top, self.design.bottom = self.design.bottom, self.design.top
        self.loading = True
        self.set("top", self.design.top)
        self.set("bottom", self.design.bottom)
        self.loading = False
        self.refresh()

    def snap(self, items):
        e = self
        p = e.project
        w, h = p.width, p.height
        threshold = 6 / self.canvas.picture_rect()[2] * w
        targets = [
            [0, w * 0.1, w * 0.5, w * 0.9, w],
            [0, h * 0.1, h * 0.47, h * 0.5, h * 0.9, h],
        ]
        n = e.get("grid")
        if n:
            origin, span = (0.1, 0.8) if e.get("reference") == "safe" else (0, 1)
            for axis, size in enumerate((w, h)):
                targets[axis] += [(origin + span * i / n) * size for i in range(1, n)]
        for other in e.design.elements:
            if other in items:
                continue
            x, y, ow, oh = e.renderer.element_rect(other)
            targets[0] += [x, x + ow / 2, x + ow]
            targets[1] += [y, y + oh / 2, y + oh]
        rects = []
        for item in items:
            x, y, ow, oh = e.renderer.element_rect(item)
            extra = abs(item.depth) * w / 2000
            rects.append((x - extra, y, ow + 2 * extra, oh))
        left = min(r[0] for r in rects)
        top = min(r[1] for r in rects)
        right = max(r[0] + r[2] for r in rects)
        bottom = max(r[1] + r[3] for r in rects)
        for axis, edges, size in [
            (0, [left, (left + right) / 2, right], w),
            (1, [top, (top + bottom) / 2, bottom], h),
        ]:
            distance, target = min(
                ((t - v, t) for t in targets[axis] for v in edges),
                key=lambda x: abs(x[0]),
            )
            if abs(distance) <= threshold:
                for item in items:
                    setattr(
                        item,
                        "x" if axis == 0 else "y",
                        getattr(item, "x" if axis == 0 else "y") + distance / size,
                    )
                self.guides.append((axis, target))

    def fit_graphic(self):
        self.remember()
        p = self.project
        for e in self.selected():
            if e.kind != "graphic":
                continue
            original = self.renderer.pair(e.resource)
            width = max(a.width for a in original)
            height = max(a.height for a in original)
            space = p.width * 0.8 - abs(e.depth) * p.width / 1000
            e.scale = max(
                0.001,
                min(
                    1.0,
                    max(1, math.floor(space) - 1) / width,
                    max(1, math.floor(p.height * 0.8) - 1) / height,
                ),
            )
            self.clamp(e)
        self.load_element()

    def original_size(self):
        self.remember()
        for e in self.selected():
            if e.kind == "graphic":
                e.scale = 1.0
        self.load_element()

    def clamp(self, e):
        p = self.project
        _, _, w, h = self.renderer.element_rect(e)
        extra = abs(e.depth) * p.width / 2000
        low = 0.1 + (w / 2 + extra) / p.width
        high = 0.9 - (w / 2 + extra) / p.width
        e.x = max(low, min(high, e.x)) if low <= high else 0.5
        low = 0.1 + h / 2 / p.height
        high = 0.9 - h / 2 / p.height
        e.y = max(low, min(high, e.y)) if low <= high else 0.47

    def position(self, index):
        self.remember()
        p = self.project
        for e in self.selected():
            _, _, w, h = self.renderer.element_rect(e)
            extra = abs(e.depth) * p.width / 2000
            e.x = [
                0.1 + (w / 2 + extra) / p.width,
                0.5,
                0.9 - (w / 2 + extra) / p.width,
            ][index % 3]
            e.y = [0.1 + h / 2 / p.height, 0.47, 0.9 - h / 2 / p.height][index // 3]
        self.load_element()

    def help(self):
        tr = self.tr
        sections = (
            (tr('Titeleditor', 'Title editor'), (
                (tr('Pfeile', 'Arrows'), tr('1 Projektpixel', '1 project pixel')),
                (tr('Umschalt + Pfeile', 'Shift + arrows'), tr('5 Pixel', '5 pixels')),
                (tr('Strg + Pfeile', 'Ctrl + arrows'), tr('10 Pixel', '10 pixels')),
                (tr('Strg + Umschalt + ↑/↓', 'Ctrl + Shift + ↑/↓'), tr('Grafikgröße', 'graphic size')),
                (tr('Strg + R', 'Ctrl + R'), tr('Originalgröße', 'original size')),
                (tr('Strg + Umschalt + R', 'Ctrl + Shift + R'), tr('In Titelbereich einpassen', 'fit title area')),
                (tr('Strg + Mausrad', 'Ctrl + wheel'), tr('Grafikgröße, zusätzlich Alt: fein', 'graphic size, add Alt for fine steps')),
                (tr('G / Umschalt + G', 'G / Shift + G'), tr('Raster durchschalten / aus', 'cycle grid / off')),
                (tr('Alt beim Ziehen', 'Alt while dragging'), tr('ohne Magnet', 'no snapping')),
                (tr('Strg + Z', 'Ctrl + Z'), tr('Rückgängig', 'undo')),
            )),
            (tr('Stereotiefe', 'Stereo depth'), (
                (tr('Tiefe', 'Depth'), tr('Negative Tiefe: vor dem Scheinfenster. Positive Tiefe: dahinter. Ebenenreihenfolge und Tiefe bewusst aufeinander abstimmen.', 'Negative depth: in front of the screen. Positive depth: behind it. Arrange layer order and depth deliberately.')),
            )),
        )
        return show_guide(self, tr("Titel · Tastaturbefehle", "Title · keyboard shortcuts"), (sections,))
