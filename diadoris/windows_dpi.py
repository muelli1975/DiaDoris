"""Use the Windows display DPI before Tk measures fonts and window geometry."""
import ctypes
import sys


def enable_dpi():
    if sys.platform != 'win32':
        return
    user = ctypes.windll.user32
    # Per-monitor v2 must be requested before creating the first Tk window.
    set_context = getattr(user, 'SetProcessDpiAwarenessContext', None)
    if not set_context or not set_context(ctypes.c_void_p(-4)):
        ctypes.windll.shcore.SetProcessDpiAwareness(2)


def sync_dpi(root):
    if sys.platform == 'win32':
        user = ctypes.windll.user32
        dpi = user.GetDpiForWindow(ctypes.c_void_p(root.winfo_id()))
        if dpi:
            root.tk.call('tk', 'scaling', dpi / 72)
            root._display_dpi = dpi


def pixels(widget):
    """Scale only fixed layout distances. Tk scales point fonts itself."""
    dpi = getattr(widget._root(), '_display_dpi', 96)
    return lambda value: round(value * dpi / 96)


def scale_controls(root):
    px = pixels(root)
    if px(96) == 96:
        return
    from tkinter import ttk
    style = ttk.Style(root)
    for name in ('TCombobox', 'TScrollbar', 'TSpinbox'):
        style.configure(name, arrowsize=px(15))
    for name in ('TButton', 'TCombobox', 'TSpinbox', 'TEntry'):
        style.configure(name, padding=px(4))


class NormalPlacement:
    """Recover a Windows-clamped rectangle only on a same-display DPI round trip."""

    def __init__(self):
        self.home = self.last = None

    def observe(self, monitor, dpi, work, rect):
        current = (monitor, dpi, work, rect)
        if current == self.last:
            return
        previous = self.last
        self.last = current
        if previous is None or monitor != previous[0] or dpi == previous[1]:
            # A move or resize at constant DPI takes precedence. Never pull
            # the editor back to the display it has just been dragged from.
            self.home = current
        elif current[:3] == self.home[:3]:
            wanted = self.home[3]
            if rect != wanted:
                return wanted


def track_normal_placement(root):
    """Observe the native outer rectangle, including DiaDoris's menu bar."""
    from ctypes import wintypes as wt

    class MonitorInfo(ctypes.Structure):
        _fields_ = [('size', wt.DWORD), ('bounds', wt.RECT),
                    ('work', wt.RECT), ('flags', wt.DWORD)]

    user = ctypes.WinDLL('user32')
    user.GetAncestor.restype = wt.HWND
    user.MonitorFromWindow.restype = wt.HANDLE
    placement = NormalPlacement()
    pending = None

    def capture():
        nonlocal pending
        pending = None
        if root.state() != 'normal':
            return
        hwnd = wt.HWND(user.GetAncestor(wt.HWND(root.winfo_id()), 2))
        if not hwnd.value or user.IsZoomed(hwnd) or user.IsIconic(hwnd):
            return
        monitor = wt.HANDLE(user.MonitorFromWindow(hwnd, 2))
        info = MonitorInfo(ctypes.sizeof(MonitorInfo))
        outer = wt.RECT()
        dpi = user.GetDpiForWindow(hwnd)
        if not (monitor.value and dpi and user.GetMonitorInfoW(monitor, ctypes.byref(info))
                and user.GetWindowRect(hwnd, ctypes.byref(outer))):
            return
        work = (info.work.left, info.work.top, info.work.right, info.work.bottom)
        rect = (outer.left, outer.top, outer.right - outer.left, outer.bottom - outer.top)
        wanted = placement.observe(monitor.value, dpi, work, rect)
        if wanted:
            # SWP_NOZORDER | SWP_NOACTIVATE. Leave focus and stacking alone.
            user.SetWindowPos(hwnd, None, *wanted, 0x0004 | 0x0010)

    def configured(event):
        nonlocal pending
        if event.widget is root:
            # Let Windows finish changing the frame, menu and work area.
            if pending is not None:
                root.after_cancel(pending)
            pending = root.after(100, capture)

    capture()
    root.bind('<Configure>', configured, add='+')
