"""DiaDoris desktop application."""

from __future__ import annotations
from . import ui_standard as ui, windows_dpi
import copy
import json
import os
from pathlib import Path
import queue
import sys
import tempfile
import threading
import time
import traceback
import tkinter as tk
from tkinter import ttk, filedialog
import webbrowser
import numpy as np
from tkinterdnd2 import TkinterDnD
from . import __version__, app_dialogs
from .model import (
    Project,
    Slide,
    Clip,
    Title,
    uid,
    save_project,
    load_project,
    backup_project,
    atomic_json,
)
from .render import Renderer, preview_pair
from . import animation_input as anim
from .video import VIDEO_EXTENSIONS, inspect_video
from .audio import audio_duration, mix_audio, pcm16, RATE
from .export import export_project
from .log_retention import expire_logs
from transcora.core.model import app_root
from .controls_guide import show_guide
from .dialogs import PropertiesDialog, ProjectDialog, ExportDialog
from .titles import TitleEditor
from .widgets import BG, GOLD, Preview, Meter, theme
from .tracks import TrackTable
from .playback import Playback
from transcora.core.engine import Cancelled
from transcora.core.toolchain import Toolchain

TRACKS = ["slides", "overlays", "audio1", "audio2"]
IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".jps",
    ".png",
    ".pns",
    ".tif",
    ".tiff",
    ".bmp",
    ".webp",
    ".avif",
    ".mpo",
    ".heic",
    ".heif",
}
AUDIO_EXTENSIONS = {
    ".wav",
    ".aif",
    ".aiff",
    ".flac",
    ".mp3",
    ".aac",
    ".m4a",
    ".alac",
    ".ogg",
    ".opus",
    ".wma",
    ".mka",
}


def timestamp(seconds):
    minutes, seconds = divmod(max(0, float(seconds)), 60)
    hours, minutes = divmod(int(minutes), 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:06.3f}"


class PreviewWorker(threading.Thread):
    def __init__(self, events):
        super().__init__(daemon=True)
        self.events = events
        self.condition = threading.Condition()
        self.pending = None
        self.closing = False

    def request(self, project, revision, seconds, mode):
        with self.condition:
            self.pending = project, revision, seconds, mode
            self.condition.notify()

    def close(self):
        with self.condition:
            self.closing = True
            self.condition.notify()
        self.join()

    def run(self):
        renderer = None
        current = None
        try:
            while True:
                with self.condition:
                    self.condition.wait_for(
                        lambda: self.closing or self.pending is not None
                    )
                    if self.closing:
                        return
                    project, revision, seconds, mode = self.pending
                    self.pending = None
                try:
                    if current != revision:
                        if renderer:
                            renderer.close()
                        w = min(960, project.width)
                        renderer = Renderer(
                            project,
                            (w, max(1, round(w * project.height / project.width))),
                        )
                        current = revision
                    self.events.put(
                        (
                            "picture",
                            revision,
                            preview_pair(renderer.frame(seconds), mode),
                        )
                    )
                except Exception as error:
                    self.events.put(("preview_error", revision, str(error)))
        finally:
            if renderer:
                renderer.close()


class MainWindow(TkinterDnD.Tk):
    timestamp = staticmethod(timestamp)

    def __init__(self, configdir=None):
        windows_dpi.enable_dpi()
        super().__init__()
        windows_dpi.sync_dpi(self)
        self.px = px = windows_dpi.pixels(self)
        ui.install(self)
        if sys.platform == "win32":
            self.withdraw()
            self.attributes("-alpha", 0.0)
        theme(self)
        windows_dpi.scale_controls(self)
        ui.field_metrics(self)
        width = min(px(1480), self.winfo_screenwidth() - px(40))
        height = min(px(980), self.winfo_screenheight() - px(90))
        self.geometry(f"{width}x{height}")
        self.minsize(min(px(980), width), min(px(680), height))
        expire_logs(app_root() / "logs")
        self.project = Project()
        self.path = None
        self.dirty = False
        self.revision = 0
        self.history = []
        self.future = []
        self.rows = []
        self.task = None
        self.playing = False
        self.position = 0.0
        self.play_base = 0.0
        self.sink = None
        self.audio_map = None
        self.mix_revision = -1
        self.fullscreen = None
        self.tick_id = None
        self.snapshot = None
        self.snapshot_revision = -1
        self.temp = tempfile.TemporaryDirectory(prefix="diadoris-preview-")
        if configdir is None:
            configdir = app_root()
            if not os.access(configdir, os.W_OK):
                configdir = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local/share")) / "StereoTools/DiaDoris"
        self.configdir = Path(configdir)
        self.configdir.mkdir(parents=True, exist_ok=True)
        self.settings_path = self.configdir / "settings.json"
        self.recovery = self.configdir / "recovery.dido"
        try:
            self.settings = json.loads(self.settings_path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            self.settings = {}
        self.language = self.settings.get("language", "de")
        self.input_dir = self.settings.get("input_dir", "")
        self.output_dir = self.settings.get("output_dir", "")
        self.events = queue.Queue()
        self.worker = PreviewWorker(self.events)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.build_ui()
        ui.fit_window(self, px(1480), px(980), (px(980), px(680)), menu=True)
        self.worker.start()
        self.refresh()
        self.poll_id = self.after(30, self.poll)
        self.autosave_id = self.after(30000, self.autosave)
        self.after_idle(self.offer_recovery)

        if sys.platform == "win32":
            # Realize the client area and lay out its children before the first visible frame.
            self.deiconify()
            self.update()
            if self.tk.call("info", "commands", str(self)):
                self.update_idletasks()
                ui.fit_initial_position(self)
                self.attributes("-alpha", 1.0)
                windows_dpi.track_normal_placement(self)

    def tr(self, de, en=None):
        return de if self.language == "de" else en or de

    def _display_error(self, error):
        message = str(error)
        if message == 'Ein Einzelbild wählen.':
            return self.tr(message, 'Select a still image.')
        return message

    def build_ui(self):
        if hasattr(self, "body"):
            self.body.destroy()
            self.menu.destroy()
        self.body = ttk.Frame(self, padding=self.px(ui.INSET))
        self.body.pack(fill="both", expand=True)
        self.menu = tk.Menu(self, tearoff=False)
        self.configure(menu=self.menu)

        def group(de, en):
            menu = tk.Menu(self.menu, tearoff=False)
            self.menu.add_cascade(label=self.tr(de, en), menu=menu)
            return menu

        def action(menu, de, en, shortcut, seq, callback):
            menu.add_command(
                label=self.tr(de, en), accelerator=shortcut, command=callback
            )
            if seq:
                self.bind(seq, lambda e: self.shortcut(callback))

        file = group("Projekt", "Project")
        for de, en, shortcut, seq, fn in [
            ("Neu", "New", "Ctrl+N", "<Control-n>", self.new_project),
            ("Öffnen …", "Open …", "Ctrl+O", "<Control-o>", self.open_project),
            ("Speichern", "Save", "Ctrl+S", "<Control-s>", self.save),
            (
                "Speichern unter …",
                "Save as …",
                "Ctrl+Shift+S",
                "<Control-S>",
                lambda: self.save(True),
            ),
            (
                "ZIP-Sicherung …",
                "ZIP backup …",
                "Ctrl+Shift+B",
                "<Control-B>",
                self.backup,
            ),
            (
                "Projekteinstellungen …",
                "Project settings …",
                "",
                "",
                self.project_settings,
            ),
            (
                "Fehlende Dateien zuordnen …",
                "Relink missing files …",
                "",
                "",
                self.relink,
            ),
            (
                "Dateizuordnung einrichten …",
                "Set up file association …",
                "",
                "",
                self.file_association,
            ),
        ]:
            action(file, de, en, shortcut, seq, fn)
        edit = group("Bearbeiten", "Edit")
        action(edit, "Rückgängig", "Undo", "Ctrl+Z", "<Control-z>", self.undo)
        action(edit, "Wiederholen", "Redo", "Ctrl+Y", "<Control-y>", self.redo)
        insert = group("Einfügen", "Insert")
        action(insert, "Dateien …", "Files …", "Ctrl+I", "<Control-i>", self.add_files)
        action(
            insert, "Titel …", "Title …", "Ctrl+Shift+T", "<Control-T>", self.add_title
        )
        action(insert, "Schwarzbild", "Black image", "", "", self.add_black)
        action(insert, "L/R-Bildpaar …", "L/R image pair …", "", "", self.add_pair)
        view = group("Ansicht", "View")
        action(view, "Vollbild", "Fullscreen", "F11", "<F11>", self.toggle_fullscreen)
        action(
            view,
            "Safe Area",
            "Safe area",
            "Ctrl+Shift+H",
            "<Control-H>",
            self.toggle_safe,
        )
        action(view, "Raster durchschalten", "Cycle grid", "G", "<g>", self.cycle_grid)
        helpmenu = group("Hilfe", "Help")
        self.help_menu_index = self.menu.index("end")
        self.help_menu = helpmenu
        action(
            helpmenu, "Tastaturbefehle", "Keyboard shortcuts", "F1", "<F1>", self.help
        )
        action(
            helpmenu,
            "Über DiaDoris",
            "About DiaDoris",
            "",
            "",
            lambda: app_dialogs.showinfo(
                "DiaDoris", f"DiaDoris {__version__}", parent=self
            ),
        )
        header = ttk.Frame(self.body)
        header.pack(fill="x")
        title = ttk.Label(header, text="DiaDoris", foreground=GOLD, font=ui.heading_font(self))
        title.pack(side="left")
        gap = self.px(ui.INSET)
        subtitle = ttk.Label(
            header, text=self.tr("Stereoschauen gestalten", "Create stereo slide shows"),
            foreground="#b8b8b8", font=ui.heading_font(self, subtitle=True),
        )
        self.info = tk.StringVar(self)
        self.lang_widget = ttk.Combobox(
            header, values=["Deutsch", "English"], state="readonly", width=10
        )
        ui.field_width(self.lang_widget, 96, ("Deutsch", "English"))
        self.lang_widget.current(self.language == "en")
        self.lang_widget.pack(side="right")
        details = ttk.Label(header, textvariable=self.info, anchor="e")
        details.pack(side="right", padx=(0, gap))

        def fit_description(*_):
            required = (title.winfo_reqwidth() + subtitle.winfo_reqwidth()
                        + details.winfo_reqwidth() + self.lang_widget.winfo_reqwidth() + 3 * gap)
            if header.winfo_width() >= required:
                if not subtitle.winfo_manager():
                    subtitle.pack(side="left", padx=gap, pady=(self.px(ui.GAP_CONTROL), 0))
            elif subtitle.winfo_manager():
                subtitle.pack_forget()

        header.bind("<Configure>", fit_description, add="+")
        details.bind("<Configure>", fit_description, add="+")
        self.lang_widget.bind(
            "<<ComboboxSelected>>",
            lambda _: self.switch_language(self.lang_widget.current()),
        )
        split = ttk.Panedwindow(self.body, orient="vertical")
        # Allocate the fixed export row before giving the remaining space to the panes.
        upper = ttk.Frame(split)
        lower = ttk.Frame(split)
        split.add(upper, weight=3)
        split.add(lower, weight=2)
        previewrow = ttk.Frame(upper)

        self.preview = Preview(previewrow, width=self.px(640), height=self.px(350))
        self.preview.pack(side="left", fill="both", expand=True)
        self.preview.bind("<Double-1>", lambda _: self.toggle_play())
        self.meter = Meter(previewrow, self.preview)
        self.meter.pack(side="left", fill="y")
        controls = ttk.Frame(upper)
        controls.pack(side="bottom", fill="x", pady=self.px(ui.HALF_CONTROL))
        previewrow.pack(fill="both", expand=True)
        self.play = ttk.Button(
            controls, text=self.tr("Wiedergabe", "Play"), command=self.toggle_play
        )
        self.play.pack(side="left")
        self.clock = tk.StringVar(self)
        ttk.Label(controls, textvariable=self.clock).pack(side="left", padx=self.px(ui.GAP_CONTROL))
        self.seeking = False
        self.seek_value = tk.DoubleVar(self, 0)
        self.seek = ttk.Scale(
            controls, from_=0, to=100000, variable=self.seek_value, command=self.seek_to
        )
        self.seek.pack(side="left", fill="x", expand=True, padx=self.px(ui.HALF_CONTROL))
        self.seek.bind("<ButtonPress-1>", lambda _: self.stop())
        self.seek.bind(
            "<ButtonRelease-1>", lambda _: self.seek_to(self.seek_value.get())
        )
        self.mode = ttk.Combobox(
            controls,
            state="readonly",
            width=14,
            values=[
                "Anaglyph",
                self.tr("Parallelblick", "Parallel view"),
                self.tr("Kreuzblick", "Cross view"),
                self.tr("Linkes Halbbild", "Left view"),
            ],
        )
        self.mode.current(0)
        self.mode.pack(side="right")
        self.mode.bind("<<ComboboxSelected>>", self.request_preview)
        toolbar = ttk.Frame(lower)
        toolbar.pack(fill="x", pady=self.px(ui.HALF_CONTROL))
        self.active = ttk.Combobox(
            toolbar,
            state="readonly",
            width=10,
            values=[
                self.tr("Spur 1", "Track 1"),
                self.tr("Spur 2", "Track 2"),
                "Audio 1",
                "Audio 2",
            ],
        )
        self.active.current(0)
        self.active.pack(side="left")
        for de, en, fn in [
            ("Dateien hinzufügen", "Add files", self.add_files),
            ("Titel", "Title", self.add_title),
            ("Schwarzbild", "Black image", self.add_black),
            ("Eigenschaften", "Properties", self.properties),
        ]:
            ttk.Button(toolbar, text=self.tr(de, en), command=fn).pack(
                side="left", padx=self.px(ui.HALF_CONTROL)
            )
        help_slot = ttk.Frame(toolbar)
        help_slot.pack(side="right")
        help_slot.columnconfigure(0, minsize=self.px(112))
        help_slot.rowconfigure(0, minsize=self.px(28))
        self.help_button = ttk.Button(
            help_slot,
            text=self.tr("F1 · Bedienhilfe", "F1 · Controls"),
            command=self.help,
        )
        self.help_button.grid(row=0, column=0, sticky="nsew")
        self.table = TrackTable(lower, self)
        self.table.pack(fill="both", expand=True)
        bottom = ttk.Frame(self.body)
        bottom.pack(side="bottom", fill="x")
        split.pack(fill="both", expand=True, pady=self.px(ui.HALF_CONTROL))
        self.status = tk.StringVar(self, self.tr("Bereit", "Ready"))
        ttk.Label(bottom, textvariable=self.status).pack(
            side="left", expand=True, fill="x"
        )
        self.export_button = ttk.Button(
            bottom,
            text=self.tr("Video exportieren …", "Export video …"),
            command=self.export,
        )
        ui.action(self.export_button, "start")
        self.export_button.pack(side="right")
        self.cancel_button = ttk.Button(
            bottom, text=self.tr("Abbrechen", "Cancel"), command=self.cancel_task
        )
        ui.action(self.cancel_button, "danger")
        self.progress = ttk.Progressbar(bottom, length=160, maximum=100)
        for seq, fn in [
            ("<space>", self.toggle_play),
            ("<Delete>", self.remove),
            ("<Return>", self.properties),
            ("<Alt-Up>", lambda: self.move_selected(-1)),
            ("<Alt-Down>", lambda: self.move_selected(1)),
            ("<Prior>", lambda: self.navigate(-1)),
            ("<Next>", lambda: self.navigate(1)),
            ("<Control-a>", self.select_all),
            ("<G>", lambda: self.cycle_grid(True)),
        ]:
            self.bind(seq, lambda e, fn=fn: self.shortcut(fn))

    def shortcut(self, command):
        if not self.task or command == self.help:
            command()
        return "break"

    def switch_language(self, index):
        self.stop()
        guide = getattr(self, "controls_guide", None)
        reopen_guide = guide is not None and guide.winfo_exists()
        if reopen_guide:
            guide.destroy()
        self.language = "en" if index else "de"
        if reopen_guide:
            self.help()
        self.build_ui()
        self.refresh()
        self.persist_settings()

    def navigate(self, delta):
        if self.rows:
            row = min(len(self.rows) - 1, max(0, self.table.current_row + delta))
            self.table.select(row, self.table.column)
            y = self.table.ys[row]
            top = self.table.canvas.canvasy(0)
            if not top <= y < top + self.table.canvas.winfo_height() - 50:
                self.table.canvas.yview_moveto(y / self.table.ys[-1])

    def select_all(self):
        self.table.selected = {
            o.id for o in getattr(self.project, TRACKS[self.active.current()])
        }
        self.table.highlight()

    def selected_objects(self):
        track = TRACKS[self.active.current()]
        return track, [
            o for o in getattr(self.project, track) if o.id in self.table.selected
        ]

    def refresh(self):
        self.info.set(
            f"{len(self.project.slides)} "
            + self.tr("Einträge", "entries")
            + f" · {timestamp(self.project.duration)} · {self.project.width} × {self.project.height} / "
            + self.tr("Halbbild", "view")
        )
        self.title(
            f"DiaDoris – {__version__} · "
            + (self.path.name if self.path else self.tr("Neues Projekt", "New project"))
            + (" *" if self.dirty else "")
        )
        self.table.refresh()
        self.request_preview()

    def request_preview(self, *_):
        if self.snapshot_revision != self.revision:
            self.snapshot = copy.deepcopy(self.project)
            self.snapshot_revision = self.revision
        mode = ("anaglyph", "parallel", "cross", "left")[self.mode.current()]
        self.preview.mode = mode
        self.worker.request(self.snapshot, self.revision, self.position, mode)
        self.clock.set(
            f"{timestamp(self.position)} / {timestamp(self.project.duration)}"
        )
        self.seek_value.set(100000 * self.position / max(0.001, self.project.duration))

    def confirm(self, text, action):
        return app_dialogs.askyesno(
            "DiaDoris", text, parent=self, language=self.language, action=action
        )

    def ensure_saved(self):
        self.stop()
        if not self.dirty:
            return True
        result = []
        box = tk.Toplevel(self, bg=BG)
        box.withdraw()
        box.title("DiaDoris")
        box.transient(self)
        ttk.Label(
            box, text=self.tr("Änderungen speichern?", "Save changes?"), padding=16
        ).pack(anchor="w")
        actions = ttk.Frame(box, padding=self.px(ui.GAP_CONTROL))
        actions.pack()

        def choose(value):
            result.append(value)
            box.destroy()

        for key, text in [
            ("cancel", self.tr("Abbrechen", "Cancel")),
            ("discard", self.tr("Verwerfen", "Discard")),
            ("save", self.tr("Speichern", "Save")),
        ]:
            b = ttk.Button(actions, text=text, command=lambda k=key: choose(k))
            b.pack(side="left", padx=self.px(ui.HALF_CONTROL))
            if key == "cancel":
                b.focus_set()
        box.bind("<Escape>", lambda _: box.destroy())
        ui.place_dialog(box, 'confirm-save')
        box.deiconify()
        box.wait_visibility()
        box.grab_set()
        box.wait_window()
        return bool(
            result and (self.save() if result[0] == "save" else result[0] == "discard")
        )

    def start_task(self, function, done, label):
        if self.task:
            return
        self.stop()
        self.task = threading.Event()
        cancel = self.task
        self.done = done
        self.task_label = label
        self.status.set(label)
        self.progress.configure(value=0)
        self.cancel_button.pack(side="right")
        self.progress.pack(side="right", padx=self.px(ui.HALF_CONTROL))
        self.set_busy(True)

        def run():
            try:
                self.events.put(
                    (
                        "done",
                        function(cancel, lambda p: self.events.put(("progress", p))),
                    )
                )
            except Cancelled:
                self.events.put(("cancelled",))
            except Exception as exc:
                self.events.put(("error", str(exc)))

        threading.Thread(target=run, daemon=True).start()

    def set_busy(self, busy):
        def visit(w):
            if (
                isinstance(w, (ttk.Button, ttk.Combobox, ttk.Scale))
                and w not in (self.cancel_button, self.help_button)
            ):
                w.state(["disabled"] if busy else ["!disabled"])
            for c in w.winfo_children():
                visit(c)

        visit(self.body)
        for i in range(self.menu.index("end") + 1):
            if i != self.help_menu_index:
                self.menu.entryconfigure(i, state="disabled" if busy else "normal")
        self.help_menu.entryconfigure(1, state="disabled" if busy else "normal")

    def cancel_task(self):
        if self.task:
            self.task.set()
            self.status.set(self.tr("Abbrechen …", "Cancelling …"))

    def poll(self):
        self.poll_id = self.after(30, self.poll)
        for _ in range(150):
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            kind, *args = event
            if kind == "picture":
                if args[0] == self.revision:
                    self.preview.set_image(args[1])
                    self.meter.redraw()
                    if self.fullscreen:
                        self.full_preview.set_image(args[1])
            elif kind == "preview_error":
                if args[0] == self.revision:
                    self.stop()
                    self.status.set(self.tr("Vorschau: ", "Preview: ") + self._display_error(args[1]))
            elif kind == "progress":
                self.progress.configure(value=args[0])
            else:
                self.task = None
                self.progress.pack_forget()
                self.cancel_button.pack_forget()
                self.set_busy(False)
                if kind == "done":
                    self.done(args[0])
                    if self.status.get() == self.task_label:
                        self.status.set(self.tr("Bereit", "Ready"))
                elif kind == "cancelled":
                    self.status.set(self.tr("Abgebrochen", "Cancelled"))
                else:
                    message = self._display_error(args[0])
                    self.status.set(message)
                    app_dialogs.showerror("DiaDoris", message, parent=self)

    def autosave(self):
        self.recover_save()
        self.autosave_id = self.after(30000, self.autosave)

    def begin_play(self):
        self.stop()
        folder = Path(self.temp.name)
        self.audio_map = np.memmap(folder / "mix.f32", dtype="<f4", mode="r").reshape(
            -1, 2
        )
        self.play_base = self.position
        self.play_started = time.monotonic()
        try:
            self.sink = Playback(folder / "mix.s16", self.position)
        except Exception as error:
            self.status.set(self.tr("Tonausgabe: ", "Audio output: ") + str(error))
        else:
            self.status.set(self.tr("Wiedergabe", "Playing"))
        self.playing = True
        self.play.configure(text="Pause")
        self.tick()

    def tick(self):
        self.tick_id = None
        if not self.playing:
            return
        self.position = self.play_base + (
            self.sink.elapsed() if self.sink else time.monotonic() - self.play_started
        )
        if self.position >= self.project.duration:
            self.position = self.project.duration
            self.stop()
            self.request_preview()
            return
        start = round(self.position * RATE)
        data = self.audio_map[start : start + RATE // 30]
        if len(data):
            self.meter.set_levels(np.max(np.abs(data), axis=0))
        self.request_preview()
        self.tick_id = self.after(33, self.tick)

    def stop(self, *_):
        self.playing = False
        if self.tick_id is not None:
            self.after_cancel(self.tick_id)
            self.tick_id = None
        if self.sink:
            self.sink.close()
            self.sink = None
        if self.audio_map is not None:
            self.audio_map._mmap.close()
            self.audio_map = None
        if hasattr(self, "play"):
            self.play.configure(text=self.tr("Wiedergabe", "Play"))

    def seek_to(self, value):
        self.position = self.project.duration * float(value) / 100000
        self.request_preview()

    def toggle_safe(self):
        self.preview.safe = not self.preview.safe
        self.preview.redraw()
        if self.fullscreen:
            self.full_preview.safe = self.preview.safe
            self.full_preview.redraw()

    def cycle_grid(self, clear=False):
        grids = [0, 3, 4, 6, 9, 12]
        self.preview.subdivisions = (
            0
            if clear
            else grids[(grids.index(self.preview.subdivisions) + 1) % len(grids)]
        )
        self.preview.redraw()
        if self.fullscreen:
            self.full_preview.subdivisions = self.preview.subdivisions
            self.full_preview.redraw()

    def toggle_fullscreen(self):
        if self.fullscreen:
            self.fullscreen.destroy()
            self.fullscreen = None
            return
        win = self.fullscreen = tk.Toplevel(self)
        win.attributes("-fullscreen", True)
        view = self.full_preview = Preview(win)
        view.pack(fill="both", expand=True)
        view.mode = self.preview.mode
        view.safe = self.preview.safe
        view.subdivisions = self.preview.subdivisions
        view.set_image(self.preview.image)
        for seq in ("<Escape>", "<F11>"):
            win.bind(seq, lambda _: self.toggle_fullscreen())
        win.bind("<space>", lambda _: self.toggle_play())
        win.protocol("WM_DELETE_WINDOW", self.toggle_fullscreen)
        view.focus_set()

    def close(self):
        if self.task:
            self.cancel_task()
            return
        if not self.ensure_saved():
            return
        self.stop()
        self.after_cancel(self.poll_id)
        self.after_cancel(self.autosave_id)
        self.worker.close()
        self.recovery.unlink(missing_ok=True)
        self.persist_settings()
        self.temp.cleanup()
        self.destroy()

    def select_file(
        self, title, initial="", file_filter=None, *, save=False, multiple=False
    ):
        initial = Path(initial or ".")
        options = {
            "parent": self,
            "title": title,
            "initialdir": str(initial if initial.is_dir() else initial.parent),
        }
        if file_filter:
            name, patterns = file_filter.rstrip(")").split(" (")
            options["filetypes"] = [
                (name, patterns),
                (self.tr("Alle Dateien", "All files"), "*"),
            ]
            if save:
                options["defaultextension"] = patterns.split()[0].lstrip("*")
        if save:
            options["initialfile"] = initial.name
            return filedialog.asksaveasfilename(**options)
        return (
            filedialog.askopenfilenames if multiple else filedialog.askopenfilename
        )(**options)

    def warning(self, title, message):
        app_dialogs.showwarning(title, message, parent=self)

    def inform(self, title, message):
        app_dialogs.showinfo(title, message, parent=self)

    def persist_settings(self):
        atomic_json(
            self.settings_path,
            {
                "language": self.language,
                "input_dir": self.input_dir,
                "output_dir": self.output_dir,
            },
        )

    def remember(self):
        self.stop()
        self.history.append(self.project.to_dict())
        self.history = self.history[-50:]
        self.future.clear()

    def changed(self):
        self.revision += 1
        self.dirty = True
        self.mix_revision = -1
        self.position = min(self.position, self.project.duration)
        self.refresh()

    def undo(self):
        if not self.history:
            return
        self.stop()
        self.future.append(self.project.to_dict())
        self.project = Project.from_dict(self.history.pop())
        self.changed()

    def redo(self):
        if not self.future:
            return
        self.stop()
        self.history.append(self.project.to_dict())
        self.project = Project.from_dict(self.future.pop())
        self.changed()

    def group_for_column(self, col):
        return min(3, max(0, col) // 3)

    def anchor(self, row=None):
        row = self.table.current_row if row is None else row
        if 0 <= row < len(self.rows):
            return self.rows[row][0]
        return self.project.slides[-1].id if self.project.slides else ""

    def cell_selected(self, row, col, *args):
        if col < 12:
            self.active.current(self.group_for_column(col))
        if 0 <= row < len(self.rows) and not self.playing:
            self.position = self.project.starts()[self.rows[row][0]]
            self.request_preview()

    def double_click(self, row, col):
        if row >= len(self.rows):
            self.active.current(self.group_for_column(col))
            self.add_files()
            return
        if col in {4, 5, 7, 8, 10, 11}:
            self.timings()
            return
        self.properties(
            field="duration" if col == 1 else "transition" if col == 2 else None
        )

    def add_files(self, checked=False, paths=None, group=None, row=None):
        group = self.active.current() if group is None else group
        if paths is None:
            filt = (
                "Audio (*.wav *.aif *.aiff *.flac *.mp3 *.aac *.m4a *.alac *.ogg *.opus *.wma *.mka)"
                if group >= 2
                else "Images / video (*.jpg *.jpeg *.jps *.png *.pns *.tif *.tiff *.bmp *.webp *.avif *.mpo *.heic *.heif *.gif *.mp4 *.mkv *.mov *.avi *.m4v *.mts *.m2ts *.webm *.wmv *.mpg *.mpeg)"
            )
            paths = self.select_file(
                self.tr("Dateien hinzufügen", "Add files"),
                self.input_dir,
                filt,
                multiple=True,
            )
        if not paths:
            return
        self.input_dir = str(Path(paths[0]).parent)
        self.persist_settings()
        if group and not self.project.slides:
            self.inform(
                "DiaDoris",
                self.tr(
                    "Zuerst einen Eintrag in Spur 1 hinzufügen.",
                    "Add an entry to Track 1 first.",
                ),
            )
            return
        self.remember()
        project = copy.deepcopy(self.project)
        anchor = self.anchor(row)
        insertion = (
            next(
                (i for i, s in enumerate(project.slides) if s.id == anchor),
                len(project.slides),
            )
            if row is not None and 0 <= row < len(self.rows)
            else len(project.slides)
        )

        def import_files(cancel, progress):
            failures = []
            added = []
            sequences = set()
            for i, path in enumerate(paths):
                if cancel.is_set():
                    raise Cancelled()
                try:
                    suffix = Path(path).suffix.lower()
                    if group >= 2:
                        duration, channels = audio_duration(path)
                        r = project.add_resource(path, "audio")
                        c = Clip(
                            anchor=anchor,
                            kind="audio",
                            resource=r.id,
                            name=Path(path).name,
                            fade_in=0,
                            fade_out=0,
                            hold=duration,
                        )
                        getattr(project, TRACKS[group]).append(c)
                        added.append(c.id)
                    elif suffix in VIDEO_EXTENSIONS or anim.is_animation(path):
                        if anim.is_sequence(path):
                            path = anim.first_frame(path)
                            if path in sequences:
                                continue
                            sequences.add(path)
                        if group != 0:
                            raise ValueError(
                                self.tr(
                                    "Videos bitte in Spur 1 einfügen.",
                                    "Insert videos into Track 1.",
                                )
                            )
                        info = inspect_video(path, cancel)
                        r = project.add_resource(path, "video")
                        r.info = info
                        s = Slide(
                            name=Path(path).parent.name if anim.is_sequence(path) else Path(path).name,
                            kind="video",
                            resource=r.id,
                            duration=info["duration"],
                            transition="cut",
                        )
                        project.slides.insert(insertion + len(added), s)
                        added.append(s.id)
                    elif suffix in IMAGE_EXTENSIONS:
                        r = project.add_resource(path)
                        test = Renderer(project, (96, 54))
                        test.pair(r.id)
                        test.close()
                        if group == 0:
                            s = Slide(
                                name=Path(path).name,
                                resource=r.id,
                                duration=project.default_duration,
                                transition_duration=project.default_transition,
                            )
                            project.slides.insert(insertion + len(added), s)
                            added.append(s.id)
                        else:
                            c = Clip(
                                anchor=anchor,
                                kind="image",
                                resource=r.id,
                                name=Path(path).name,
                            )
                            project.overlays.append(c)
                            added.append(c.id)
                    else:
                        raise ValueError(
                            self.tr(
                                "Nicht unterstützte Dateiendung",
                                "Unsupported extension",
                            )
                        )
                except Cancelled:
                    raise
                except Exception as error:
                    failures.append(Path(path).name + ": " + self._display_error(error))
                progress((i + 1) / len(paths) * 100)
            return project, failures, added

        def done(result):
            self.project, failures, added = result
            self.changed()
            if failures:
                self.warning("DiaDoris", "\n".join(failures))

        self.start_task(
            import_files, done, self.tr("Dateien prüfen …", "Inspecting files …")
        )

    def add_pair(self):
        group = self.active.current()
        if group >= 2:
            return
        if group == 1 and not self.project.slides:
            return
        left = self.select_file(
            self.tr("Linkes Halbbild auswählen", "Choose left view"),
            self.input_dir,
        )
        if not left:
            return
        right = self.select_file(
            self.tr("Rechtes Halbbild auswählen", "Choose right view"),
            str(Path(left).parent),
        )
        if not right:
            return
        draft = copy.deepcopy(self.project)
        r = draft.add_resource(left)
        r.right = str(Path(right).resolve())
        anchor = self.anchor()

        def prepare(cancel, progress):
            renderer = Renderer(draft, (96, 54))
            try:
                renderer.pair(r.id)
            finally:
                renderer.close()
            if group == 0:
                draft.slides.append(
                    Slide(
                        name=Path(left).stem + " / " + Path(right).stem,
                        resource=r.id,
                        duration=draft.default_duration,
                        transition_duration=draft.default_transition,
                    )
                )
            else:
                draft.overlays.append(
                    Clip(
                        anchor=anchor,
                        kind="image",
                        resource=r.id,
                        name=Path(left).stem + " / " + Path(right).stem,
                    )
                )
            return draft

        self.remember()
        self.start_task(
            prepare,
            lambda p: (setattr(self, "project", p), self.changed()),
            self.tr("Bildpaar prüfen …", "Inspecting image pair …"),
        )

    def dropped(self, paths, col, row):
        self.add_files(paths=paths, group=self.group_for_column(col), row=row)

    def add_black(self):
        self.remember()
        s = Slide(
            name=self.tr("Schwarzbild", "Black image"),
            kind="black",
            duration=self.project.default_duration,
            transition_duration=self.project.default_transition,
        )
        index = next(
            (i + 1 for i, v in enumerate(self.project.slides) if v.id == self.anchor()),
            len(self.project.slides),
        )
        self.project.slides.insert(index, s)
        self.changed()

    def add_title(self):
        track = "slides" if self.active.current() == 0 else "overlays"
        if track == "overlays" and not self.project.slides:
            self.inform(
                "DiaDoris", self.tr("Zuerst Spur 1 anlegen.", "Create Track 1 first.")
            )
            return
        draft = copy.deepcopy(self.project)
        title = Title(background="gradient" if track == "slides" else "transparent")
        if not TitleEditor(draft, title, self.tr, self).show():
            return
        self.remember()
        self.project = draft
        if track == "slides":
            self.project.slides.append(
                Slide(
                    name=self.tr("Titelseite", "Title page"),
                    kind="title",
                    title=title,
                    duration=self.project.default_duration,
                    transition_duration=self.project.default_transition,
                )
            )
        else:
            self.project.overlays.append(
                Clip(anchor=self.anchor(), name=self.tr("Titel", "Title"), title=title)
            )
        self.changed()

    def properties(self, checked=False, field=None):
        track, objects = self.selected_objects()
        if not objects:
            return
        draft = copy.deepcopy(self.project)
        selected = [o for o in getattr(draft, track) if o.id in {v.id for v in objects}]
        if field is None and len(selected) == 1 and selected[0].title:
            if not TitleEditor(draft, selected[0].title, self.tr, self).show():
                return
        elif not PropertiesDialog(draft, selected, track, self.tr, self, field).show():
            return
        self.remember()
        self.project = draft
        self.changed()

    def timings(self):
        track, objects = self.selected_objects()
        if not objects:
            return
        draft = copy.deepcopy(self.project)
        selected = [o for o in getattr(draft, track) if o.id in {v.id for v in objects}]
        if PropertiesDialog(draft, selected, track, self.tr, self).show():
            self.remember()
            self.project = draft
            self.changed()

    def remove(self):
        track, objects = self.selected_objects()
        if not objects:
            return
        keys = {o.id for o in objects}
        linked = (
            [
                c
                for t in TRACKS[1:]
                for c in getattr(self.project, t)
                if c.anchor in keys
            ]
            if track == "slides"
            else []
        )
        if linked and not self.confirm(
            self.tr(
                f"{len(linked)} verankerte Titel/Audioclips ebenfalls entfernen?",
                f"Also remove {len(linked)} anchored title/audio clips?",
            ),
            ("Entfernen", "Remove"),
        ):
            return
        self.remember()
        getattr(self.project, track)[:] = [
            o for o in getattr(self.project, track) if o.id not in keys
        ]
        if track == "slides":
            for t in TRACKS[1:]:
                getattr(self.project, t)[:] = [
                    c for c in getattr(self.project, t) if c.anchor not in keys
                ]
        self.changed()

    def duplicate(self):
        track, objects = self.selected_objects()
        if not objects:
            return
        self.remember()
        entries = getattr(self.project, track)
        for o in reversed(objects):
            duplicate = copy.deepcopy(o)
            duplicate.id = uid()
            entries.insert(entries.index(o) + 1, duplicate)
        self.changed()

    def move_entry(self, key, col, row):
        target_anchor = self.anchor(row)
        for track in TRACKS:
            entries = getattr(self.project, track)
            obj = next((o for o in entries if o.id == key), None)
            if obj:
                if TRACKS[self.group_for_column(col)] != track:
                    return
                self.remember()
                if track == "slides":
                    target = (
                        next(
                            (i for i, s in enumerate(entries) if s.id == target_anchor),
                            len(entries),
                        )
                        if 0 <= row < len(self.rows)
                        else len(entries)
                    )
                    old = entries.index(obj)
                    entries.remove(obj)
                    entries.insert(target - (old < target), obj)
                else:
                    obj.anchor = target_anchor
                self.changed()
                return

    def move_selected(self, direction):
        track, objects = self.selected_objects()
        if not objects:
            return
        self.remember()
        entries = getattr(self.project, track)
        for o in objects if direction < 0 else objects[::-1]:
            i = entries.index(o)
            j = max(0, min(len(entries) - 1, i + direction))
            entries.insert(j, entries.pop(i))
        self.changed()

    def context_menu(self, pos):
        menu = tk.Menu(self, tearoff=False)
        track, objects = self.selected_objects()

        def add(label, command):
            menu.add_command(label=label, command=command)

        add(self.tr("Dateien hinzufügen …", "Add files …"), self.add_files)
        if self.active.current() < 2:
            add(self.tr("Titel hinzufügen …", "Add title …"), self.add_title)
        if track == "slides":
            add(
                self.tr("Schwarzbild danach einfügen", "Insert black image after"),
                self.add_black,
            )
        if objects:
            menu.add_separator()
            add(self.tr("Eigenschaften …", "Properties …"), self.properties)
            if track == "slides":
                add(
                    self.tr("Bilddauer …", "Display duration …"),
                    lambda: self.properties(field="duration"),
                )
                add(
                    self.tr(
                        "Übergang zum nächsten Bild …", "Transition to next image …"
                    ),
                    lambda: self.properties(field="transition"),
                )
            else:
                add(self.tr("Zeiten und Blenden …", "Timing and fades …"), self.timings)
            add(self.tr("Duplizieren", "Duplicate"), self.duplicate)
            add(self.tr("Entfernen", "Remove"), self.remove)
            if track == "slides":
                add(
                    self.tr(
                        "Als Vorgabe für neue Bilder übernehmen",
                        "Use as defaults for new images",
                    ),
                    lambda: self.use_defaults(pos.x, pos.y),
                )
            if len(objects) == 1 and objects[0].resource:
                add(
                    self.tr("Datei ersetzen …", "Replace file …"), self.replace_resource
                )
                add(self.tr("Im Ordner anzeigen", "Show in folder"), self.reveal)
        menu.tk_popup(pos.x_root, pos.y_root)

    def use_defaults(self, x, y):
        _, objects = self.selected_objects()
        if not objects:
            return
        self.remember()
        self.project.default_duration = objects[0].duration
        self.project.default_transition = objects[0].transition_duration
        self.changed()
        self.table.show_defaults_notice(x, y, self.tr("Vorgabe übernommen", "Defaults applied"))

    def replace_resource(self):
        _, objects = self.selected_objects()
        if not objects or not objects[0].resource:
            return
        path = self.select_file(
            self.tr("Datei ersetzen", "Replace file"), self.input_dir
        )
        if not path:
            return
        try:
            old = self.project.resource(objects[0].resource)
            info = inspect_video(path) if old.kind == "video" else old.info
            self.remember()
            r = copy.deepcopy(old)
            r.id = uid()
            r.path = str(Path(path).resolve())
            r.info = info
            self.project.resources.append(r)
            objects[0].resource = r.id
            if old.kind == "video":
                objects[0].source_in = 0
                objects[0].duration = info["duration"]
            self.changed()
        except Exception as error:
            self.warning("DiaDoris", self._display_error(error))

    def reveal(self):
        _, objects = self.selected_objects()
        if objects and objects[0].resource:
            webbrowser.open(
                Path(self.project.resource(objects[0].resource).path)
                .resolve()
                .parent.as_uri()
            )

    def project_settings(self):
        draft = copy.deepcopy(self.project)
        if ProjectDialog(draft, self.tr, self).show():
            self.remember()
            self.project = draft
            self.changed()

    def new_project(self):
        if not self.ensure_saved():
            return
        self.project = Project()
        self.path = None
        self.history = []
        self.future = []
        self.position = 0.0
        self.revision += 1
        self.dirty = False
        self.mix_revision = -1
        self.recovery.unlink(missing_ok=True)
        self.refresh()

    def open_project(self, checked=False, path=None):
        if not self.ensure_saved():
            return
        if not path:
            path = self.select_file(
                self.tr("Projekt öffnen", "Open project"),
                self.input_dir,
                "DiaDoris (*.dido)",
            )
        if not path:
            return
        try:
            self.project = load_project(path)
            self.path = Path(path)
            self.dirty = False
            self.position = 0
            self.revision += 1
            self.mix_revision = -1
            self.history = []
            self.future = []
            self.refresh()
            if self.project.missing():
                self.relink()
        except Exception as error:
            self.warning("DiaDoris", self._display_error(error))

    def save(self, save_as=False):
        path = self.path
        if not path or save_as:
            chosen = self.select_file(
                self.tr("Projekt speichern", "Save project"),
                str(path or Path(self.input_dir or ".") / "DiaDoris.dido"),
                "DiaDoris (*.dido)",
                save=True,
            )
            if not chosen:
                return False
            path = Path(chosen).with_suffix(".dido")
        try:
            save_project(self.project, path)
            self.path = path
            self.dirty = False
            self.recovery.unlink(missing_ok=True)
            self.refresh()
            return True
        except Exception as error:
            self.warning("DiaDoris", self._display_error(error))
            return False

    def backup(self):
        path = self.select_file(
            self.tr("ZIP-Sicherung", "ZIP backup"),
            str(Path(self.output_dir or ".") / "DiaDoris.zip"),
            "ZIP (*.zip)",
            save=True,
        )
        if path:
            self.start_task(
                lambda cancel, progress: backup_project(
                    copy.deepcopy(self.project), path
                ),
                lambda _: self.status.set(
                    self.tr("ZIP-Sicherung gespeichert.", "ZIP backup saved.")
                ),
                self.tr("ZIP-Sicherung erstellen …", "Creating ZIP backup …"),
            )

    def recover_save(self):
        if self.dirty:
            try:
                save_project(self.project, self.recovery)
            except OSError:
                pass

    def offer_recovery(self):
        if self.recovery.exists() and not self.path:
            if self.confirm(
                self.tr(
                    "Nicht gespeichertes Projekt wiederherstellen?",
                    "Recover unsaved project?",
                ),
                ("Wiederherstellen", "Recover"),
            ):
                try:
                    self.project = load_project(self.recovery)
                    self.changed()
                except Exception as error:
                    self.warning("DiaDoris", self._display_error(error))

    def relink(self):
        missing = self.project.missing()
        if not missing:
            self.inform(
                "DiaDoris",
                self.tr("Alle Dateien sind verfügbar.", "All files are available."),
            )
            return
        self.remember()
        modified = False
        for resource, attr in missing:
            path = self.select_file(
                self.tr("Fehlende Datei zuordnen: ", "Locate missing file: ")
                + Path(getattr(resource, attr)).name,
                self.input_dir,
            )
            if not path:
                break
            setattr(resource, attr, str(Path(path).resolve()))
            modified = True
        if modified:
            self.changed()

    def export(self):
        if not self.project.slides:
            return
        self.stop()
        dialog = ExportDialog(self.project, self.tr, self)
        if not dialog.show():
            return
        settings = dialog.settings()
        path = self.select_file(
            self.tr("Video exportieren", "Export video"),
            str(Path(self.output_dir or ".") / ("DiaDoris." + settings.container)),
            f"{settings.container.upper()} (*.{settings.container})",
            save=True,
        )
        if not path:
            return
        self.output_dir = str(Path(path).parent)
        self.persist_settings()
        draft = copy.deepcopy(self.project)
        self.start_task(
            lambda cancel, progress: export_project(
                draft, path, settings, cancel, progress
            ),
            lambda log: self.status.set(
                self.tr("Export fertig: ", "Export complete: ") + str(path)
            ),
            self.tr("Video exportieren …", "Exporting video …"),
        )

    def toggle_play(self):
        if self.task:
            return
        if self.playing:
            self.stop()
            return
        if not self.project.slides:
            return
        if self.position >= self.project.duration - 0.02:
            self.position = 0.0
        if self.mix_revision != self.revision:
            draft = copy.deepcopy(self.project)
            revision = self.revision
            folder = Path(self.temp.name)

            def prepare(cancel, progress):
                peak = mix_audio(
                    draft,
                    folder / "mix.f32",
                    cancel,
                    lambda fraction: progress(fraction * 100),
                )
                pcm16(folder / "mix.f32", folder / "mix.s16")
                return revision

            def done(revision):
                self.mix_revision = revision
                self.after_idle(self.begin_play)

            self.start_task(
                prepare,
                done,
                self.tr("Tonvorschau vorbereiten …", "Preparing audio preview …"),
            )
            return
        self.begin_play()

    def help(self):
        tr = self.tr
        groups = (
            (
                (tr('Projekt', 'Project'), (
                    (tr('Strg+N / Strg+O', 'Ctrl+N / Ctrl+O'), tr('Neu / Öffnen', 'New / Open')),
                    (tr('Strg+S / Strg+Umschalt+S', 'Ctrl+S / Ctrl+Shift+S'), tr('Speichern / Speichern unter', 'Save / Save as')),
                    (tr('Strg+Umschalt+B', 'Ctrl+Shift+B'), tr('ZIP-Sicherung', 'ZIP backup')),
                    (tr('Strg+Z / Strg+Y', 'Ctrl+Z / Ctrl+Y'), tr('Rückgängig / Wiederholen', 'Undo / Redo')),
                )),
                (tr('Liste', 'List'), (
                    (tr('Strg+I', 'Ctrl+I'), tr('Dateien zur aktiven Spur hinzufügen', 'Add files to active track')),
                    (tr('Strg+Umschalt+T', 'Ctrl+Shift+T'), tr('Titel hinzufügen', 'Add title')),
                    (tr('Strg+A', 'Ctrl+A'), tr('Aktive Spur markieren', 'Select active track')),
                    ('Alt+↑/↓', tr('Auswahl umordnen', 'Reorder selection')),
                    (tr('Bild auf / Bild ab', 'Page Up / Page Down'), tr('Vorheriger / nächster Eintrag', 'Previous / next entry')),
                    (tr('Enter / Doppelklick', 'Enter / double click'), tr('Eigenschaften', 'Properties')),
                    (tr('Entf', 'Delete'), tr('Aus Projekt entfernen', 'Remove from project')),
                    (tr('Rechtsklick', 'Right click'), tr('Dauer, Übergänge, Zeiten und Blenden', 'Duration, transitions, timing and fades')),
                )),
            ),
            (
                (tr('Vorschau', 'Preview'), (
                    (tr('Leertaste', 'Space'), tr('Wiedergabe / Pause', 'Play / pause')),
                    ('F11 / Esc', tr('Vollbild / verlassen', 'Fullscreen / leave')),
                    (tr('G / Umschalt+G', 'G / Shift+G'), tr('Raster durchschalten / aus', 'Cycle grid / off')),
                    (tr('Strg+Umschalt+H', 'Ctrl+Shift+H'), tr('Safe Area', 'Safe area')),
                    (tr('Pegelanzeige', 'Meter'), tr('Sample-Peak in dBFS; Klick löscht Spitzen und Übersteuerungsanzeige.', 'sample peak in dBFS; click resets held peaks and clip indicators.')),
                )),
                (tr('Titel', 'Title'), (
                    ('F1', tr('Eigene F1-Hilfe im Titeleditor. Tiefenwirkung und Ebenenreihenfolge bewusst aufeinander abstimmen.', 'Separate F1 help in the title editor. Arrange stereo depth and layer order deliberately.')),
                )),
            ),
        )
        return show_guide(self, tr("Tastaturbefehle", "Keyboard shortcuts"), groups)

    def file_association(self):
        if os.name != "nt":
            self.inform(
                "DiaDoris",
                self.tr(
                    "Die Dateizuordnung ist hier für Windows vorgesehen.",
                    "This file association action is intended for Windows.",
                ),
            )
            return
        import winreg

        exe = str(Path(sys.executable).resolve())
        command = (
            f'"{exe}" "%1"'
            if getattr(sys, "frozen", False)
            else f'"{exe}" "{Path(__file__).resolve().parents[2] / "run_diadoris.py"}" "%1"'
        )
        for key, value in [
            (r"Software\Classes\.dido\OpenWithProgids\DiaDoris.Project", ""),
            (r"Software\Classes\DiaDoris.Project", "DiaDoris project"),
            (r"Software\Classes\DiaDoris.Project\shell\open\command", command),
        ]:
            if "OpenWithProgids" in key:
                parent, name = key.rsplit("\\", 1)
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, parent) as k:
                    winreg.SetValueEx(k, name, 0, winreg.REG_SZ, "")
            else:
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
                    winreg.SetValueEx(k, "", 0, winreg.REG_SZ, value)
        os.startfile("ms-settings:defaultapps")


def main():
    if "--self-test" in sys.argv:
        report = Path(sys.argv[sys.argv.index("--self-test") + 1])
        try:
            from transcora.core.engine import methods

            tools = Toolchain.find()
            capabilities = tools.inspect()
            p = Project(
                width=160,
                height=90,
                slides=[
                    Slide(
                        kind="title", title=Title(background="gradient"), duration=0.1
                    )
                ],
            )
            assert Renderer(p).frame(0.05)[0].size == (160, 90)
            with tempfile.TemporaryDirectory() as folder:
                window = MainWindow(Path(folder) / "config")
                if getattr(sys, "frozen", False):
                    demo = Path(sys.executable).parent / "examples" / "Example.dido"
                    if not demo.is_file() or load_project(demo).missing():
                        raise ValueError("Missing portable example or project media")
                    window.open_project(path=demo)
                    assert window.path == demo and window.project.audio1
                    window.position = window.project.duration / 2
                    window.request_preview()
                window.update()
                window.close()
                file = Path(folder) / "test.dido"
                save_project(p, file)
                assert load_project(file).duration == 0.1
                from .export import ExportSettings

                export_project(
                    p,
                    Path(folder) / "test.mp4",
                    ExportSettings(width=160, height=90, audio="none"),
                )
            atomic_json(
                report,
                {
                    "ok": True,
                    "version": __version__,
                    "methods": len(methods()),
                    "ffmpeg": capabilities["version"],
                },
            )
            return 0
        except Exception:
            atomic_json(report, {"ok": False, "error": traceback.format_exc()})
            return 1
    window = MainWindow()
    if len(sys.argv) > 1 and Path(sys.argv[1]).suffix.lower() == ".dido":
        window.open_project(path=sys.argv[1])
    window.mainloop()
    return 0
