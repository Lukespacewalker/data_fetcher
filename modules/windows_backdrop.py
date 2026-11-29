"""Windows 11 material and extended client title bar for the Qt main window."""

import ctypes
import sys
from ctypes import wintypes
from functools import lru_cache
from math import ceil, floor

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtWidgets import QAbstractButton, QApplication, QMainWindow, QWidget


DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMWCP_ROUND = 2
DWMWA_COLOR_NONE = 0xFFFFFFFE
DWMSBT_MAINWINDOW = 2

GWL_STYLE = -16
WS_CAPTION = 0x00C00000
WM_CANCELMODE = 0x001F
WM_GETMINMAXINFO = 0x0024
WM_NCCALCSIZE = 0x0083
WM_NCHITTEST = 0x0084
WM_NCMOUSEMOVE = 0x00A0
WM_NCLBUTTONDOWN = 0x00A1
WM_NCLBUTTONUP = 0x00A2
WM_NCLBUTTONDBLCLK = 0x00A3
WM_NCRBUTTONUP = 0x00A5
WM_SYSCHAR = 0x0106
WM_SYSCOMMAND = 0x0112
WM_MOUSEMOVE = 0x0200
WM_LBUTTONUP = 0x0202
WM_CAPTURECHANGED = 0x0215
WM_NCMOUSELEAVE = 0x02A2
SC_SIZE = 0xF000
SC_MOVE = 0xF010
SC_MINIMIZE = 0xF020
SC_MAXIMIZE = 0xF030
SC_KEYMENU = 0xF100
SC_RESTORE = 0xF120
MF_ENABLED = 0x0000
MF_GRAYED = 0x0001
TPM_RIGHTBUTTON = 0x0002
TPM_RETURNCMD = 0x0100
MONITOR_DEFAULTTONEAREST = 2
VK_SPACE = 0x20
TME_LEAVE = 0x00000002
TME_NONCLIENT = 0x00000010

HTCLIENT = 1
HTCAPTION = 2
HTMAXBUTTON = 9
HTLEFT = 10
HTRIGHT = 11
HTTOP = 12
HTTOPLEFT = 13
HTTOPRIGHT = 14
HTBOTTOM = 15
HTBOTTOMLEFT = 16
HTBOTTOMRIGHT = 17
RESIZE_HITS = (
    (HTTOPLEFT, HTTOP, HTTOPRIGHT),
    (HTLEFT, 0, HTRIGHT),
    (HTBOTTOMLEFT, HTBOTTOM, HTBOTTOMRIGHT),
)

SM_CXSIZEFRAME = 32
SM_CYSIZEFRAME = 33
SM_CXPADDEDBORDER = 92
SWP_FRAMECHANGED = 0x0020
SWP_NOZORDER = 0x0004
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010


class Margins(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_int),
        ("right", ctypes.c_int),
        ("top", ctypes.c_int),
        ("bottom", ctypes.c_int),
    ]


class TrackMouseEvent(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("window", wintypes.HWND),
        ("hover_time", wintypes.DWORD),
    ]


class MinMaxInfo(ctypes.Structure):
    _fields_ = [
        ("reserved", wintypes.POINT),
        ("max_size", wintypes.POINT),
        ("max_position", wintypes.POINT),
        ("min_track", wintypes.POINT),
        ("max_track", wintypes.POINT),
    ]


class MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("monitor", wintypes.RECT),
        ("work", wintypes.RECT),
        ("flags", wintypes.DWORD),
    ]


@lru_cache(maxsize=1)
def _native_libraries():
    if sys.platform != "win32" or sys.getwindowsversion().build < 22000:
        return None
    try:
        dwm = ctypes.WinDLL("dwmapi")
        user = ctypes.WinDLL("user32", use_last_error=True)
        for library, name, args, result in (
            (dwm, "DwmSetWindowAttribute", (wintypes.HWND, wintypes.DWORD, wintypes.LPCVOID, wintypes.DWORD), wintypes.LONG),
            (dwm, "DwmExtendFrameIntoClientArea", (wintypes.HWND, ctypes.POINTER(Margins)), wintypes.LONG),
            (user, "GetWindowLongPtrW", (wintypes.HWND, ctypes.c_int), ctypes.c_ssize_t),
            (user, "SetWindowLongPtrW", (wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t), ctypes.c_ssize_t),
            (user, "GetDpiForWindow", (wintypes.HWND,), wintypes.UINT),
            (user, "GetSystemMetricsForDpi", (ctypes.c_int, wintypes.UINT), ctypes.c_int),
            (user, "IsZoomed", (wintypes.HWND,), wintypes.BOOL),
            (user, "IsIconic", (wintypes.HWND,), wintypes.BOOL),
            (user, "MonitorFromWindow", (wintypes.HWND, wintypes.DWORD), wintypes.HANDLE),
            (user, "GetMonitorInfoW", (wintypes.HANDLE, ctypes.POINTER(MonitorInfo)), wintypes.BOOL),
            (user, "GetWindowRect", (wintypes.HWND, ctypes.POINTER(wintypes.RECT)), wintypes.BOOL),
            (user, "ScreenToClient", (wintypes.HWND, ctypes.POINTER(wintypes.POINT)), wintypes.BOOL),
            (user, "ClientToScreen", (wintypes.HWND, ctypes.POINTER(wintypes.POINT)), wintypes.BOOL),
            (user, "GetSystemMenu", (wintypes.HWND, wintypes.BOOL), wintypes.HMENU),
            (user, "EnableMenuItem", (wintypes.HMENU, wintypes.UINT, wintypes.UINT), wintypes.UINT),
            (user, "TrackPopupMenu", (wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     wintypes.HWND, ctypes.POINTER(wintypes.RECT)), wintypes.UINT),
            (user, "TrackMouseEvent", (ctypes.POINTER(TrackMouseEvent),), wintypes.BOOL),
            (user, "SetCapture", (wintypes.HWND,), wintypes.HWND),
            (user, "GetCapture", (), wintypes.HWND),
            (user, "ReleaseCapture", (), wintypes.BOOL),
            (user, "PostMessageW", (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM), wintypes.BOOL),
            (user, "SetWindowPos", (wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, wintypes.UINT), wintypes.BOOL),
        ):
            function = getattr(library, name)
            function.argtypes = args
            function.restype = result
    except (AttributeError, OSError):
        return None
    return dwm, user


def _set_attribute(dwm, hwnd, attribute, value):
    data = ctypes.c_int(value)
    return dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(data), ctypes.sizeof(data)) == 0


def _frame_borders(user, dpi):
    padded = user.GetSystemMetricsForDpi(SM_CXPADDEDBORDER, dpi)
    return (
        user.GetSystemMetricsForDpi(SM_CXSIZEFRAME, dpi) + padded,
        user.GetSystemMetricsForDpi(SM_CYSIZEFRAME, dpi) + padded,
    )


def caption_height(window: QMainWindow) -> int:
    """Return the extended caption's height in Qt logical pixels."""
    return 48 if window.property("extendedTitleBar") else 0


def install_window_chrome(window: QMainWindow, dark: bool) -> bool:
    """Extend the client area before showing the window. Keep a standard frame if unavailable."""
    libraries = _native_libraries()
    if not libraries or QApplication.platformName() != "windows" or window.windowHandle() is not None:
        return False

    dwm, user = libraries
    # Keep an alpha raster buffer and the sizing/system-menu HWND styles.
    # Removing only WS_CAPTION keeps Qt's non-layered DWM redirection surface.
    size = window.size()
    window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    hwnd = int(window.winId())
    style = user.GetWindowLongPtrW(hwnd, GWL_STYLE)
    recalculate = SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
    ctypes.set_last_error(0)
    previous_style = user.SetWindowLongPtrW(hwnd, GWL_STYLE, style & ~WS_CAPTION)
    if not previous_style and ctypes.get_last_error():
        return False
    window.setProperty("extendedTitleBar", True)
    if (
        dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(Margins(-1, -1, -1, -1))) != 0
        or not user.SetWindowPos(hwnd, None, 0, 0, 0, 0, recalculate)
    ):
        window.setProperty("extendedTitleBar", False)
        user.SetWindowLongPtrW(hwnd, GWL_STYLE, style)
        dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(Margins()))
        user.SetWindowPos(hwnd, None, 0, 0, 0, 0, recalculate)
        window.resize(size)
        return False
    _set_attribute(dwm, hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND)
    _set_attribute(dwm, hwnd, DWMWA_BORDER_COLOR, DWMWA_COLOR_NONE)
    window.resize(size)
    apply_mica(window, dark)
    return True


def apply_mica(window: QMainWindow, dark: bool) -> bool:
    """Refresh the DWM theme and opt into Windows' Mica base material."""
    if not window.property("extendedTitleBar"):
        return False
    dwm, _ = _native_libraries()
    hwnd = int(window.winId())
    _set_attribute(dwm, hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, int(dark))
    enabled = sys.getwindowsversion().build >= 22621 and _set_attribute(
        dwm, hwnd, DWMWA_SYSTEMBACKDROP_TYPE, DWMSBT_MAINWINDOW
    )
    # DWM handles solid fallback automatically when transparency is disabled
    # or the window deactivates, and follows the user's contrast theme.
    workspace = window.centralWidget()
    if workspace is not None and workspace.property("mica") != enabled:
        workspace.setProperty("mica", enabled)
        workspace.style().unpolish(workspace)
        workspace.style().polish(workspace)
        workspace.update()
    return enabled


def _message_point(lparam):
    return wintypes.POINT(ctypes.c_short(lparam & 0xFFFF).value, ctypes.c_short((lparam >> 16) & 0xFFFF).value)


def _logical_point(window, point):
    scale = window.devicePixelRatioF()
    return QPoint(floor(point.x / scale), floor(point.y / scale))


def _set_window_bounds(window, user, msg):
    monitor = user.MonitorFromWindow(msg.hWnd, MONITOR_DEFAULTTONEAREST)
    limits = MonitorInfo(ctypes.sizeof(MonitorInfo))
    if not user.GetMonitorInfoW(monitor, ctypes.byref(limits)):
        return False
    bounds = MinMaxInfo.from_address(msg.lParam)
    bounds.max_position.x = limits.work.left - limits.monitor.left
    bounds.max_position.y = limits.work.top - limits.monitor.top
    bounds.max_size.x = limits.work.right - limits.work.left
    bounds.max_size.y = limits.work.bottom - limits.work.top
    scale = window.devicePixelRatioF()
    bounds.min_track.x = max(bounds.min_track.x, ceil(window.minimumWidth() * scale))
    bounds.min_track.y = max(bounds.min_track.y, ceil(window.minimumHeight() * scale))
    return True


def _show_system_menu(user, hwnd, point):
    menu = user.GetSystemMenu(hwnd, False)
    if not menu:
        return
    zoomed = bool(user.IsZoomed(hwnd))
    minimized = bool(user.IsIconic(hwnd))
    for command, enabled in (
        (SC_RESTORE, zoomed or minimized),
        (SC_MOVE, not zoomed),
        (SC_SIZE, not zoomed and not minimized),
        (SC_MINIMIZE, not minimized),
        (SC_MAXIMIZE, not zoomed),
    ):
        user.EnableMenuItem(menu, command, MF_ENABLED if enabled else MF_GRAYED)
    command = user.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_RETURNCMD, point.x, point.y, 0, hwnd, None)
    if command:
        user.PostMessageW(hwnd, WM_SYSCOMMAND, command, 0)


def _resize_hit(user, hwnd, point):
    if user.IsZoomed(hwnd):
        return 0
    rect = wintypes.RECT()
    if not user.GetWindowRect(hwnd, ctypes.byref(rect)):
        return 0
    if not (rect.left <= point.x < rect.right and rect.top <= point.y < rect.bottom):
        return 0
    border_x, border_y = _frame_borders(user, user.GetDpiForWindow(hwnd) or 96)
    column = 0 if point.x < rect.left + border_x else 2 if point.x >= rect.right - border_x else 1
    row = 0 if point.y < rect.top + border_y else 2 if point.y >= rect.bottom - border_y else 1
    return RESIZE_HITS[row][column]


def _hit_test(window, user, msg):
    point = _message_point(msg.lParam)
    hit = _resize_hit(user, msg.hWnd, point)
    if hit:
        return hit
    if not user.ScreenToClient(msg.hWnd, ctypes.byref(point)):
        return HTCLIENT
    pos = _logical_point(window, point)
    if not (0 <= pos.y() < caption_height(window)):
        return HTCLIENT
    caption = window.findChild(QWidget, "captionRow")
    if caption is None:
        return HTCAPTION
    pos = caption.mapFrom(window, pos)
    if not caption.rect().contains(pos):
        return HTCLIENT
    control = caption.childAt(pos)
    if isinstance(control, QAbstractButton):
        if control.objectName() == "captionMaximize" and control.isEnabled():
            return HTMAXBUTTON
        return HTCLIENT
    return HTCAPTION


def _max_button_at(window, button, user, msg, *, screen_position):
    point = _message_point(msg.lParam)
    if screen_position and not user.ScreenToClient(msg.hWnd, ctypes.byref(point)):
        return False
    return button.rect().contains(button.mapFrom(window, _logical_point(window, point)))


def _set_max_button_state(button, hovered, pressed):
    if button.property("captionHovered") == hovered and button.property("captionPressed") == pressed:
        return
    button.setProperty("captionHovered", hovered)
    button.setProperty("captionPressed", pressed)
    button.style().unpolish(button)
    button.style().polish(button)
    button.update()


def _max_button_message(window, user, msg):
    # Windows shows Snap Layouts over HTMAXBUTTON. The custom widget still
    # needs hover, press, cancel and click because those events are non-client.
    button = window.findChild(QAbstractButton, "captionMaximize")
    if button is None:
        return False, 0
    captured = bool(window.property("captionMaxCapture"))
    if msg.message == WM_NCMOUSEMOVE:
        hovered = msg.wParam == HTMAXBUTTON
        if hovered and not button.property("captionHovered"):
            track = TrackMouseEvent(ctypes.sizeof(TrackMouseEvent), TME_LEAVE | TME_NONCLIENT, msg.hWnd, 0)
            user.TrackMouseEvent(ctypes.byref(track))
        _set_max_button_state(button, hovered, captured and hovered)
    elif msg.message in (WM_NCLBUTTONDOWN, WM_NCLBUTTONDBLCLK) and msg.wParam == HTMAXBUTTON and button.isEnabled():
        window.setProperty("captionMaxCapture", True)
        user.SetCapture(msg.hWnd)
        _set_max_button_state(button, True, True)
        return True, 0
    elif captured and msg.message in (WM_LBUTTONUP, WM_NCLBUTTONUP):
        hovered = _max_button_at(window, button, user, msg, screen_position=msg.message == WM_NCLBUTTONUP)
        window.setProperty("captionMaxCapture", False)
        if user.GetCapture() == msg.hWnd:
            user.ReleaseCapture()
        _set_max_button_state(button, hovered, False)
        if hovered and button.isEnabled():
            QTimer.singleShot(0, button, button.click)
        return True, 0
    elif msg.message == WM_MOUSEMOVE:
        hovered = captured and _max_button_at(window, button, user, msg, screen_position=False)
        _set_max_button_state(button, hovered, hovered)
    elif msg.message in (WM_CANCELMODE, WM_CAPTURECHANGED):
        window.setProperty("captionMaxCapture", False)
        _set_max_button_state(button, False, False)
    elif msg.message == WM_NCMOUSELEAVE:
        _set_max_button_state(button, False, False)
    return False, 0


def handle_window_message(window: QMainWindow, event_type, message) -> tuple[bool, int]:
    """Provide the native behavior of the client-drawn title bar."""
    if event_type != b"windows_generic_MSG" or not window.property("extendedTitleBar"):
        return False, 0

    msg = wintypes.MSG.from_address(int(message))
    hwnd = msg.hWnd
    _, user = _native_libraries()
    if msg.message == WM_NCCALCSIZE and msg.wParam and msg.lParam:
        return True, 0
    if msg.message == WM_GETMINMAXINFO and msg.lParam:
        return _set_window_bounds(window, user, msg), 0
    if msg.message == WM_NCHITTEST:
        return True, _hit_test(window, user, msg)
    if msg.message == WM_NCRBUTTONUP and msg.wParam == HTCAPTION:
        point = _message_point(msg.lParam)
        QTimer.singleShot(0, window, lambda: _show_system_menu(user, hwnd, point))
        return True, 0
    if (msg.message == WM_SYSCHAR and msg.wParam == VK_SPACE) or (
        msg.message == WM_SYSCOMMAND and msg.wParam & 0xFFF0 == SC_KEYMENU and msg.lParam == VK_SPACE
    ):
        point = wintypes.POINT(0, round(caption_height(window) * window.devicePixelRatioF()))
        if user.ClientToScreen(hwnd, ctypes.byref(point)):
            QTimer.singleShot(0, window, lambda: _show_system_menu(user, hwnd, point))
        return True, 0
    if msg.message in (
        WM_NCMOUSEMOVE, WM_NCLBUTTONDOWN, WM_NCLBUTTONDBLCLK, WM_NCLBUTTONUP,
        WM_NCMOUSELEAVE, WM_MOUSEMOVE, WM_LBUTTONUP, WM_CAPTURECHANGED, WM_CANCELMODE,
    ):
        return _max_button_message(window, user, msg)
    return False, 0
