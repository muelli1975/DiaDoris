"""Tk project, clip and export forms."""

from . import ui_standard as ui
import copy
from dataclasses import asdict
import tkinter as tk
from tkinter import ttk
from .model import Slide, uid
from .export import PRESETS, ExportSettings
from .widgets import BG, ScrollPanel
from .windows_dpi import pixels
from .app_dialogs import showwarning


class FormDialog(tk.Toplevel):
    def __init__(self, parent, title, tr):
        super().__init__(parent, background=BG)
        self.withdraw()
        self.title(title)
        self.tr = tr
        self.accepted = False
        self.variables = {}
        self.controls = {}
        self.options = {}
        self.bounds = {}
        self.flags = {}
        self.body = ttk.Frame(self, padding=ui.GAP_CONTROL)
        self.body.pack(fill="both", expand=True)
        self.scroll = ScrollPanel(self.body)
        self.scroll.pack(fill="both", expand=True)
        self.form = self.scroll.content
        self.form.columnconfigure(1, weight=1)
        self.actions = ttk.Frame(self, padding=ui.GAP_CONTROL)
        self.actions.pack(fill="x")
        ttk.Button(
            self.actions, text=tr("Übernehmen", "Apply"), command=self.accept
        ).pack(side="right")
        ttk.Button(
            self.actions, text=tr("Abbrechen", "Cancel"), command=self.destroy
        ).pack(side="right", padx=ui.HALF_CONTROL)
        self.bind("<Escape>", lambda _: self.destroy())
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.transient(parent)

    def show(self):
        previous = self.grab_current()
        self.update_idletasks()
        px = pixels(self)
        w = min(self.winfo_screenwidth() - px(24), max(px(480), self.winfo_reqwidth()))
        h = min(
            self.winfo_screenheight() - px(90), max(px(250), self.form.winfo_reqheight() + px(100))
        )
        self.geometry(
            f"{w}x{h}+{max(0, self.master.winfo_rootx() + (self.master.winfo_width() - w) // 2)}+{max(0, self.master.winfo_rooty() + (self.master.winfo_height() - h) // 2)}"
        )
        self.deiconify()
        self.wait_visibility()
        self.grab_set()
        self.focus_set()
        self.wait_window()
        if previous is not None and previous.winfo_exists():
            previous.grab_set()
        return self.accepted

    def field(self, key, label, value, choices=None, bounds=None, optional=False):
        row = self.form.grid_size()[1]
        if choices is not None:
            self.options[key] = dict(choices)
            var = tk.StringVar(self, self.options[key].get(value, str(value)))
            widget = ttk.Combobox(
                self.form,
                textvariable=var,
                values=list(self.options[key].values()),
                state="readonly",
                width=23,
            )
        elif isinstance(value, bool):
            var = tk.BooleanVar(self, value)
            widget = ttk.Checkbutton(self.form, variable=var)
        elif bounds:
            var = tk.StringVar(self, str(value))
            self.bounds[key] = (
                bounds,
                int if key in ("width", "height") else float,
            )
            widget = ttk.Spinbox(
                self.form,
                textvariable=var,
                from_=bounds[0],
                to=bounds[1],
                increment=bounds[2],
            )
            # Tk infers precision from the step alone, so a valid lower
            # limit of 0.01 s or 0.1 px could otherwise display as zero.
            if bounds[0] == 0.01 and bounds[2] == 0.1:
                widget.configure(format="%.2f")
            elif bounds[0] == 0.1 and bounds[2] == 1:
                widget.configure(format="%.1f")
        else:
            var = tk.StringVar(self, str(value))
            widget = ttk.Entry(self.form, textvariable=var)
        self.variables[key], self.controls[key] = var, widget
        if optional:
            flag = tk.BooleanVar(self, False)
            self.flags[key] = flag
            desc = ttk.Checkbutton(
                self.form,
                text=label,
                variable=flag,
                command=lambda: self.enable(key, flag.get()),
            )
            self.enable(key, False)
        else:
            desc = ttk.Label(self.form, text=label, wraplength=230, justify="left")
        desc.grid(row=row, column=0, sticky="w", padx=(0, ui.GAP_CONTROL), pady=ui.HALF_CONTROL)
        widget.grid(row=row, column=1, sticky="ew", pady=ui.HALF_CONTROL)
        return widget

    def enable(self, key, enabled):
        self.controls[key].configure(
            state=("readonly" if key in self.options else "normal")
            if enabled
            else "disabled"
        )

    def get(self, key):
        value = self.variables[key].get()
        if key in self.options:
            return next(k for k, label in self.options[key].items() if label == value)
        if key in self.bounds:
            limits, kind = self.bounds[key]
            try:
                value = kind(str(value).replace(",", "."))
                if limits[0] <= value <= limits[1]:
                    return value
            except ValueError:
                pass
            raise ValueError(f"{limits[0]} ≤ {key} ≤ {limits[1]}")
        return value

    def set(self, key, value):
        self.variables[key].set(self.options.get(key, {}).get(value, value))

    def accept(self):
        try:
            self.apply()
        except (ValueError, TypeError, tk.TclError) as error:
            showwarning("DiaDoris", str(error), parent=self)
            return
        self.accepted = True
        self.destroy()


RATES = ["24000/1001", "24", "25", "30000/1001", "30", "50", "60000/1001", "60"]


def choices(values):
    return [(v, str(v)) for v in values]


class ProjectDialog(FormDialog):
    def __init__(self, project, tr, parent):
        super().__init__(parent, tr("Projekteinstellungen", "Project settings"), tr)
        self.project = project
        for key, de, en, bounds in [
            ("width", "Breite je Halbbild", "Width per view", (16, 7680, 2)),
            ("height", "Höhe je Halbbild", "Height per view", (16, 4320, 2)),
            (
                "default_duration",
                "Neue Bilder: Dauer (s)",
                "New images: duration (s)",
                (0.01, 1e10, 0.1),
            ),
            (
                "default_transition",
                "Neue Bilder: Übergang (s)",
                "New images: transition (s)",
                (0, 1e10, 0.1),
            ),
            ("start_fade", "Anfangsblende (s)", "Opening fade (s)", (0, 1e10, 0.1)),
            ("end_fade", "Schlussblende (s)", "Closing fade (s)", (0, 1e10, 0.1)),
        ]:
            self.field(key, tr(de, en), getattr(project, key), bounds=bounds)
        self.field("fps", tr("Bildrate", "Frame rate"), project.fps, choices(RATES))

    def apply(self):
        values = {k: self.get(k) for k in self.variables}
        if values["width"] % 2 or values["height"] % 2:
            raise ValueError(
                self.tr(
                    "Bitte gerade Bildmaße verwenden.",
                    "Please use even image dimensions.",
                )
            )
        ratio = values["height"] / self.project.height
        for obj in [*self.project.slides, *self.project.overlays]:
            for e in obj.title.elements if obj.title else ():
                e.size *= ratio
                if e.kind == "graphic":
                    e.scale *= ratio
        for k, v in values.items():
            setattr(self.project, k, v)


class PropertiesDialog(FormDialog):
    def __init__(self, project, objects, track, tr, parent, field=None):
        super().__init__(parent, tr("Eigenschaften", "Properties"), tr)
        self.project, self.objects, self.track = project, objects, track
        multi = len(objects) > 1
        if multi:
            ttk.Label(
                self.form,
                text=tr(
                    "Nur angehakte Felder übernehmen.", "Apply checked fields only."
                ),
            ).grid(row=0, columnspan=2, sticky="w")
        else:
            self.field("name", tr("Name", "Name"), objects[0].name)

        def add(key, de, en, bounds=None, options=None):
            data = [
                getattr(
                    project.resource(o.resource) if key in ("layout", "swap") else o,
                    key,
                )
                for o in objects
            ]
            label = tr(de, en) + (
                tr(" · Gemischt", " · Mixed") if any(v != data[0] for v in data) else ""
            )
            self.field(key, label, data[0], options, bounds, optional=multi)

        time = (0, 1e10, 0.1)
        if track == "slides":
            add(
                "duration",
                "Anzeigedauer (s)",
                "Display duration (s)",
                (0.01, 1e10, 0.1),
            )
            add(
                "transition",
                "Übergang",
                "Transition",
                options=[
                    ("fade", tr("Überblendung", "Crossfade")),
                    ("black", tr("Schwarzblende", "Fade through black")),
                    ("cut", tr("Schnitt", "Cut")),
                ],
            )
            add(
                "transition_duration",
                "Übergangsdauer (s)",
                "Transition duration (s)",
                time,
            )
            add(
                "fit",
                "Bild einpassen",
                "Image fitting",
                options=[
                    ("fit", tr("Schwarze Balken", "Black bars")),
                    ("crop", tr("Bildfüllend beschneiden", "Crop to fill")),
                ],
            )
            if all(o.kind == "video" for o in objects):
                for key, de, en in [
                    ("source_in", "Ausschnitt ab", "Source start"),
                    ("video_fade_in", "Video einblenden", "Video fade in"),
                    ("video_fade_out", "Video ausblenden", "Video fade out"),
                ]:
                    add(key, tr(de, en) + " (s)", en + " (s)", time)
                add(
                    "video_gain_db",
                    "Originalton (dB)",
                    "Original audio (dB)",
                    (-120, 24, 0.5),
                )
                add("video_mute", "Originalton stummschalten", "Mute original audio")
        else:
            add(
                "anchor",
                "Ankerbild",
                "Anchor image",
                options=[
                    (s.id, f"{i + 1:02d} · {s.name}")
                    for i, s in enumerate(project.slides)
                ],
            )
            add("offset", "Startversatz (s)", "Start offset (s)", (-1e10, 1e10, 0.1))
            for key, de, en in [
                ("fade_in", "Einblenden", "Fade in"),
                ("hold", "Standzeit", "Hold"),
                ("fade_out", "Ausblenden", "Fade out"),
            ]:
                add(key, de + " (s)", en + " (s)", time)
            if track in ("audio1", "audio2"):
                add("source_in", "Audiodatei ab (s)", "Audio source start (s)", time)
                add("gain_db", "Lautstärke (dB)", "Gain (dB)", (-120, 24, 0.5))
                add("mute", "Stummschalten", "Mute")
            if track == "audio2":
                add("duck", "Audio 1 absenken", "Lower Audio 1")
                add("duck_db", "Absenkung (dB)", "Reduction (dB)", (-60, 0, 0.5))
                add("duck_lead", "Vorlauf (s)", "Lead-in (s)", (0, 60, 0.1))
                add("duck_release", "Wiederanheben (s)", "Release (s)", (0, 60, 0.1))
        if all(o.resource for o in objects) and track not in ("audio1", "audio2"):
            add(
                "layout",
                "Quelllayout",
                "Source layout",
                options=list(
                    zip(
                        ["mono", "full_sbs", "half_sbs", "full_ou", "half_ou"],
                        ["2D", "Full-SBS", "Half-SBS", "Full-OU", "Half-OU"],
                    )
                ),
            )
            add("swap", "L/R tauschen", "Swap L/R")
        if track != "slides" and not multi:
            self.effective = ttk.Label(self.form)
            self.effective.grid(row=self.form.grid_size()[1], columnspan=2, sticky="w")

            def update(*_):
                try:
                    draft = copy.copy(objects[0])
                    for k in self.variables:
                        if k not in ("layout", "swap"):
                            setattr(draft, k, self.get(k))
                    a, b = project.clip_window(draft)
                    self.effective.configure(
                        text=tr("Wirksame Zeit", "Effective range")
                        + f"  {max(0, a):.3f} – {max(0, b):.3f} s"
                    )
                except (ValueError, tk.TclError):
                    pass

            for var in self.variables.values():
                var.trace_add("write", update)
            update()
        if field in self.controls:
            self.after_idle(self.controls[field].focus_set)

    def apply(self):
        values = {
            k: self.get(k)
            for k in self.variables
            if k not in self.flags or self.flags[k].get()
        }
        for obj in self.objects:
            draft = copy.copy(obj)
            for k, v in values.items():
                if k not in ("layout", "swap"):
                    setattr(draft, k, v)
            if isinstance(draft, Slide) and draft.kind == "video":
                if (
                    draft.source_in + draft.duration
                    > self.project.resource(draft.resource).info["duration"] + 0.0001
                    or draft.video_fade_in + draft.video_fade_out > draft.duration
                ):
                    raise ValueError(
                        self.tr(
                            "Ausschnitt und Videoblenden prüfen.",
                            "Check the selected range and video fades.",
                        )
                    )
            elif draft.duration <= 0:
                raise ValueError(
                    self.tr(
                        "Die Dauer muss größer als null sein.",
                        "Duration must be positive.",
                    )
                )
        source_fields = {"layout", "swap"} & values.keys()
        for obj in self.objects:
            if source_fields:
                original = self.project.resource(obj.resource)
                # A timing or name edit must preserve references, including
                # shared media. Detach only for a change in interpretation.
                if any(getattr(original, k) != values[k] for k in source_fields):
                    separate = copy.deepcopy(original)
                    separate.id = uid()
                    for key in source_fields:
                        setattr(separate, key, values[key])
                    self.project.resources.append(separate)
                    obj.resource = separate.id
            for key, value in values.items():
                if key not in source_fields:
                    setattr(obj, key, value)


class ExportDialog(FormDialog):
    def __init__(self, project, tr, parent):
        super().__init__(parent, tr("Video exportieren", "Export video"), tr)
        self.project = project
        self.field(
            "preset", tr("Vorgabe", "Preset"), 0, list(enumerate(n for n, _ in PRESETS))
        )
        from transcora.core.engine import methods

        fields = [
            (
                "target",
                "Ausgabe",
                "Output",
                [
                    (x, y)
                    for x, y in [
                        ("full_sbs", "Full-SBS"),
                        ("full_ou", "Full-OU"),
                        ("half_sbs", "Half-SBS"),
                        ("half_ou", "Half-OU"),
                        ("anaglyph", "Anaglyph"),
                        (
                            "row_interleaved",
                            tr("Zeilenverschachtelt", "Row-interleaved"),
                        ),
                        ("bd3d", "Blu-ray 3D"),
                    ]
                ],
            ),
            ("width", "Breite je Halbbild", "Width per view", (16, 7680, 2)),
            ("height", "Höhe je Halbbild", "Height per view", (16, 4320, 2)),
            ("fps", "Bildrate", "Frame rate", choices(RATES)),
            (
                "container",
                "Container",
                "Container",
                [(x, x.upper()) for x in ("mp4", "mkv", "iso", "m2ts")],
            ),
            ("codec", "Codec", "Codec", [("h264", "H.264"), ("h265", "H.265")]),
            ("quality", "Konstante Qualität (CRF)", "Constant quality (CRF)", None),
            (
                "bitrate",
                "Videobitrate gesamt (Mbit/s)",
                "Total bitrate (Mbit/s)",
                (1, 500, 1),
            ),
            ("crf", "CRF", "CRF", (0, 40, 1)),
            (
                "audio",
                "Ton",
                "Audio",
                [
                    ("aac", "AAC-LC"),
                    ("flac", "FLAC"),
                    ("pcm", "LPCM"),
                    ("none", tr("Ohne Ton", "No audio")),
                ],
            ),
            ("audio_bitrate", "AAC (kbit/s)", "AAC (kbit/s)", choices([192, 256, 320])),
            (
                "method",
                "Anaglyphenverfahren",
                "Anaglyph method",
                [(k, v["label"]) for k, v in methods().items()],
            ),
            (
                "profile",
                "Anaglyphenqualität",
                "Anaglyph quality",
                [
                    ("quality", "8 Bit · 4:4:4"),
                    ("quality10", "10 Bit · 4:4:4"),
                    ("compatible", "8 Bit · 4:2:0"),
                ],
            ),
            (
                "bd_mode",
                "Blu-ray 3D",
                "Blu-ray 3D",
                [
                    ("1080p", "1080p · 23,976 fps"),
                    ("720p50", "720p · 50 fps"),
                    ("720p5994", "720p · 59,94 fps"),
                ],
            ),
            ("clip_audio", "Übersteuerten Ton zulassen", "Allow clipped audio", None),
        ]
        settings = ExportSettings()
        for key, de, en, values in fields:
            self.field(
                key,
                tr(de, en),
                getattr(settings, key),
                choices=values if isinstance(values, list) else None,
                bounds=values if isinstance(values, tuple) else None,
            )
        self.variables["preset"].trace_add(
            "write", lambda *_: self.apply_preset(self.get("preset"))
        )
        for k in ("target", "quality", "audio"):
            self.variables[k].trace_add("write", lambda *_: self.dependencies())
        self.apply_preset(0)

    def apply_preset(self, index):
        values = asdict(PRESETS[index][1])
        if values["target"] != "bd3d":
            values["fps"] = self.project.fps
        for k, v in values.items():
            self.set(k, v)
        self.dependencies()

    def dependencies(self):
        bd = self.get("target") == "bd3d"
        ana = self.get("target") == "anaglyph"
        for k in ("width", "height", "fps", "codec", "quality"):
            self.enable(k, not bd)
        self.enable("bitrate", bd or not self.get("quality"))
        self.enable("crf", not bd and self.get("quality"))
        self.enable("bd_mode", bd)
        self.enable("method", ana)
        self.enable("profile", ana)
        self.enable("audio_bitrate", self.get("audio") == "aac")

    def settings(self):
        return ExportSettings(
            **{k: self.get(k) for k in ExportSettings.__dataclass_fields__}
        )

    def apply(self):
        s = self.settings()
        if s.width % 2 or s.height % 2:
            raise ValueError(
                self.tr(
                    "Bitte gerade Bildmaße verwenden.",
                    "Please use even image dimensions.",
                )
            )
        if s.target == "bd3d":
            if (
                s.container not in ("iso", "m2ts")
                or s.audio not in ("pcm", "none")
                or s.bitrate not in (20, 25, 30, 35, 40)
            ):
                raise ValueError(
                    self.tr(
                        "Blu-ray erfordert ISO/M2TS, LPCM oder ohne Ton und 20/25/30/35/40 Mbit/s.",
                        "Blu-ray requires ISO/M2TS, LPCM or no audio and 20/25/30/35/40 Mbit/s.",
                    )
                )
        elif (
            s.container not in ("mp4", "mkv")
            or s.audio == "pcm"
            or (s.container == "mp4" and (s.audio == "flac" or s.codec == "h265"))
        ):
            raise ValueError(
                self.tr(
                    "Container, Codec und Tonformat sind nicht kompatibel.",
                    "Container, codec and audio format are incompatible.",
                )
            )
