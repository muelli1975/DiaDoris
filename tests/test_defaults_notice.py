"""Check the real track canvas without opening files or starting playback."""
from types import SimpleNamespace
import tkinter as tk
import unittest
from unittest.mock import Mock


class DefaultsNotice(unittest.TestCase):
    def test_notice_follows_success_and_stays_inside_track(self):
        from diadoris.app import MainWindow
        from diadoris.tracks import TrackTable
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        table = object.__new__(TrackTable)
        tk.Frame.__init__(table, root)
        table._notice_timer = None
        table.px = int
        table.canvas = canvas = tk.Canvas(root, width=350, height=160)
        canvas.pack()
        root.update()
        canvas.focus_force()
        root.update()
        app = SimpleNamespace(table=table, project=SimpleNamespace(), remember=Mock(),
                              changed=Mock(), selected_objects=lambda: ("slides", []))
        MainWindow.use_defaults(app, 1, 1)
        self.assertFalse(canvas.find_withtag("defaults_notice"))
        slide = SimpleNamespace(duration=6, transition_duration=.75)
        app.selected_objects = lambda: ("slides", [slide])
        for lang, expected in enumerate(("Vorgabe übernommen", "Defaults applied")):
            app.tr = lambda de, en: (de, en)[lang]
            MainWindow.use_defaults(app, 349, 159)
            root.update()
            self.assertEqual((app.project.default_duration, app.project.default_transition), (6,.75))
            rect, label = canvas.find_withtag("defaults_notice")
            self.assertEqual(canvas.itemcget(label, "text"), expected)
            self.assertIs(root.focus_get(), canvas)
            x, y, r, b = canvas.bbox(label)
            self.assertTrue(0 <= x < r <= canvas.winfo_width() and 0 <= y < b <= canvas.winfo_height())
        flag = tk.BooleanVar(root)
        root.after(1750, flag.set, True)
        root.wait_variable(flag)
        self.assertFalse(canvas.find_withtag("defaults_notice"))
