import time
import copy
import tempfile
from pathlib import Path
import unittest

from PIL import Image
from diadoris.app import MainWindow
from diadoris.model import Project, Slide, Title, Element, Clip
from diadoris.dialogs import PropertiesDialog, ExportDialog
from diadoris.titles import TitleEditor
from diadoris.widgets import Meter


def tr(de, en=None):
    return de


class GuiTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = MainWindow(temp.name)
        self.root.update()
        self.addCleanup(self.cleanup_window)

    def cleanup_window(self):
        self.root.dirty = False
        self.root.close()

    def pump(self, seconds):
        limit = time.monotonic() + seconds
        while time.monotonic() < limit:
            self.root.update()
            time.sleep(0.005)

    def test_finished_background_task_restores_ready_state(self):
        window = self.root
        results = []
        window.start_task(lambda cancel, progress: 42, results.append, "Working")
        for _ in range(40):
            self.pump(0.025)
            if window.task is None:
                break
        self.assertEqual(results, [42])
        self.assertIsNone(window.task)
        self.assertEqual(window.status.get(), window.tr("Bereit", "Ready"))
        self.assertTrue("disabled" not in window.play.state())

    def test_help_during_task(self):
        app = self.root
        for language in (0, 1):
            app.switch_language(language)
            app.start_task(lambda cancel, progress: cancel.wait(10), lambda _: None, "Working")
            assert "disabled" not in app.help_button.state()
            assert app.menu.entrycget(app.help_menu_index, "state") == "normal"
            app.shortcut(app.help)
            guide = app.controls_guide
            assert guide.winfo_exists() and app.grab_current() is None
            for width in (360, 860):
                guide.geometry(f"{width}x260")
                app.update()
                panels = guide.panels
                for key, action in panels.rows:
                    assert key.winfo_rootx() + key.winfo_width() <= action.winfo_rootx()
                    assert action.winfo_rootx() + action.winfo_width() <= panels.canvas.winfo_rootx() + panels.canvas.winfo_width()
                    assert action.winfo_height() >= action.winfo_reqheight()
                panels.canvas.yview_moveto(1)
                app.update_idletasks()
                assert panels.canvas.yview()[1] >= 0.99
            guide.destroy()
            self.assertIsNotNone(app.task)
            app.cancel_task()
            self.pump(0.15)

    def test_meter_calibration_is_dbfs(self):
        m = self.root.meter
        m.set_levels([0.5, 1.1])
        self.assertAlmostEqual(m.levels[0], -6.020599913, places=6)
        self.assertFalse(m.clip[0])
        self.assertTrue(m.clip[1])
        m.reset()
        self.assertEqual(m.clip, [False, False])

    def test_main_subcolumns_multiple_entries_and_language(self):
        window = self.root
        a = Slide(name="One", kind="black")
        b = Slide(name="Two", kind="black")
        window.project = Project(
            slides=[a, b],
            overlays=[
                Clip(anchor=a.id, title=Title()),
                Clip(anchor=a.id, title=Title()),
            ],
        )
        window.refresh()
        self.pump(0.15)
        self.assertEqual(len(window.table.xs) - 1, 13)
        self.assertEqual(len(window.rows), 3)
        self.assertEqual(window.rows[:2], [(a.id, 0), (a.id, 1)])
        window.lang_widget.current(1)
        window.lang_widget.event_generate("<<ComboboxSelected>>")
        self.pump(0.1)
        self.assertEqual(window.active["values"][0], "Track 1")

    def test_multi_edit_changes_only_explicit_field(self):
        a = Slide(kind="black", duration=8, transition_duration=0.5)
        b = Slide(kind="black", duration=10, transition_duration=1)
        p = Project(slides=[a, b])
        d = PropertiesDialog(p, [a, b], "slides", tr, self.root)
        d.flags["duration"].set(True)
        d.set("duration", 6)
        d.accept()
        self.assertEqual([a.duration, b.duration], [6, 6])
        self.assertEqual([a.transition_duration, b.transition_duration], [0.5, 1])

    def test_resource_interpretation_is_independent_per_use(self):
        p = Project()
        r = p.add_resource("/nonexistent/photo.png")
        a = Slide(resource=r.id)
        b = copy.deepcopy(a)
        b.id = "second"
        p.slides = [a, b]
        d = PropertiesDialog(p, [a], "slides", tr, self.root)
        d.set("layout", "full_sbs")
        d.accept()
        self.assertNotEqual(a.resource, b.resource)
        self.assertEqual(p.resource(a.resource).layout, "full_sbs")
        self.assertEqual(p.resource(b.resource).layout, "mono")

    def test_title_keyboard_uses_project_pixels_and_preserves_depth(self):
        p = Project()
        e = Element(text="Test", depth=-3)
        title = Title(elements=[e])
        d = TitleEditor(p, title, tr, self.root)
        try:
            d.deiconify()
            d.update()
            d.canvas.focus_force()
            d.update()
            x = e.x
            y = e.y
            d.canvas.event_generate("<Right>")
            d.update()
            self.assertAlmostEqual(e.x - x, 1 / p.width)
            d.canvas.event_generate("<Shift-Down>")
            d.update()
            self.assertAlmostEqual(e.y - y, 5 / p.height)
            d.canvas.event_generate("<Control-Left>")
            d.update()
            self.assertAlmostEqual(e.x - x, -9 / p.width)
            self.assertEqual(e.depth, -3)
            d.canvas.event_generate("<g>")
            d.update()
            self.assertEqual(d.get("grid"), 3)
        finally:
            d.destroy()

    def test_graphic_reciprocal_size_and_fit_both_eyes(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "logo.png"
            Image.new("RGBA", (2000, 500), "white").save(path)
            p = Project()
            r = p.add_resource(path, "graphic")
            e = Element(kind="graphic", resource=r.id, depth=-20, shadow=False)
            d = TitleEditor(p, Title(elements=[e]), tr, self.root)
            try:
                d.deiconify()
                d.update()
                d.canvas.focus_force()
                d.update()
                before = e.scale
                d.canvas.event_generate("<Control-Shift-Up>")
                d.update()
                d.canvas.event_generate("<Control-Shift-Down>")
                d.update()
                self.assertAlmostEqual(e.scale, before)
                d.fit_graphic()
                x, y, w, h = d.renderer.element_rect(e)
                self.assertLessEqual(
                    w + abs(e.depth) * p.width / 1000, p.width * 0.8 + 0.01
                )
                self.assertEqual(e.depth, -20)
            finally:
                d.destroy()

    def test_export_presets_apply_all_settings(self):
        d = ExportDialog(Project(), tr, self.root)
        d.set("preset", 6)
        s = d.settings()
        self.assertEqual(
            (s.target, s.container, s.audio, s.bitrate), ("bd3d", "iso", "pcm", 40)
        )
        d.set("preset", 0)
        s = d.settings()
        self.assertEqual(
            (s.target, s.container, s.audio, s.bitrate), ("full_sbs", "mp4", "aac", 20)
        )


if __name__ == "__main__":
    unittest.main()
