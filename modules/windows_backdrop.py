"""Windows 11 material and extended client title bar for the Qt main window."""

import ctypes
import sys
from ctypes import wintypes
from functools import lru_cache
from math import ceil

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMainWindow


DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMSBT_MAINWINDOW = 2

WM_NCCALCSIZE = 0x0083
WM_NCHITTEST = 0x0084
WM_NCMOUSELEAVE = 0x02A2

HTCAPTION = 2
HTTOP = 12
HTTOPLEFT = 13
HTTOPRIGHT = 14

SM_CYCAPTION = 4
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


@lru_cache(maxsize=1)
def _native_libraries():
    if sys.platform != "win32" or sys.getwindowsversion().build < 22000:
        return None
    try:
        dwm = ctypes.WinDLL("dwmapi")
        user = ctypes.WinDLL("user32")
        for library, name, args, result in (
            (dwm, "DwmSetWindowAttribute", (wintypes.HWND, wintypes.DWORD, wintypes.LPCVOID, wintypes.DWORD), wintypes.LONG),
            (dwm, "DwmExtendFrameIntoClientArea", (wintypes.HWND, ctypes.POINTER(Margins)), wintypes.LONG),
            (dwm, "DwmDefWindowProc", (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                      ctypes.POINTER(ctypes.c_ssize_t)), wintypes.BOOL),
            (user, "GetDpiForWindow", (wintypes.HWND,), wintypes.UINT),
            (user, "GetSystemMetricsForDpi", (ctypes.c_int, wintypes.UINT), ctypes.c_int),
            (user, "IsZoomed", (wintypes.HWND,), wintypes.BOOL),
            (user, "GetWindowRect", (wintypes.HWND, ctypes.POINTER(wintypes.RECT)), wintypes.BOOL),
            (user, "ScreenToClient", (wintypes.HWND, ctypes.POINTER(wintypes.POINT)), wintypes.BOOL),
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


def _caption_height(user, dpi):
    return max(dpi * 36 // 96, user.GetSystemMetricsForDpi(SM_CYCAPTION, dpi) + _frame_borders(user, dpi)[1])


def caption_height(window: QMainWindow) -> int:
    """Return the extended caption's height in Qt logical pixels."""
    if not window.property("extendedTitleBar"):
        return 0
    _, user = _native_libraries()
    dpi = user.GetDpiForWindow(int(window.winId())) or 96
    return ceil(_caption_height(user, dpi) / window.devicePixelRatioF())


def install_window_chrome(window: QMainWindow, dark: bool) -> bool:
    """Extend the client area before showing the window. Keep a standard frame if unavailable."""
    libraries = _native_libraries()
    if not libraries or QApplication.platformName() != "windows" or window.windowHandle() is not None:
        return False

    dwm, user = libraries
    # The native frame stays enabled. The Qt raster buffer needs alpha to let
    # DWM show its material through the spaces around the opaque cards.
    window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    window.setProperty("extendedTitleBar", True)
    hwnd = int(window.winId())
    recalculate = SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
    if (
        dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(Margins(-1, -1, -1, -1))) != 0
        or not user.SetWindowPos(hwnd, None, 0, 0, 0, 0, recalculate)
    ):
        window.setProperty("extendedTitleBar", False)
        dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(Margins()))
        user.SetWindowPos(hwnd, None, 0, 0, 0, 0, recalculate)
        return False
    apply_mica(window, dark)
    return True


def apply_mica(window: QMainWindow, dark: bool) -> bool:
    """Refresh the system caption theme and opt into Windows' Mica base material."""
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


def handle_window_message(window: QMainWindow, event_type, message) -> tuple[bool, int]:
    """Extend the client rect and let DWM own caption controls and Snap Layouts."""
    if event_type != b"windows_generic_MSG" or not window.property("extendedTitleBar"):
        return False, 0

    msg = wintypes.MSG.from_address(int(message))
    hwnd = msg.hWnd
    dwm, user = _native_libraries()
    if msg.message == WM_NCCALCSIZE and msg.wParam and msg.lParam:
        client = wintypes.RECT.from_address(msg.lParam)
        border_x, border_y = _frame_borders(user, user.GetDpiForWindow(hwnd) or 96)
        client.left += border_x
        client.right -= border_x
        client.bottom -= border_y
        if user.IsZoomed(hwnd):
            client.top += border_y
        return True, 0

    if msg.message not in (WM_NCHITTEST, WM_NCMOUSELEAVE):
        return False, 0

    result = ctypes.c_ssize_t()
    if dwm.DwmDefWindowProc(hwnd, msg.message, msg.wParam, msg.lParam, ctypes.byref(result)):
        return True, result.value
    if msg.message == WM_NCMOUSELEAVE:
        return False, 0

    point = wintypes.POINT(
        ctypes.c_short(msg.lParam & 0xFFFF).value,
        ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value,
    )
    dpi = user.GetDpiForWindow(hwnd) or 96
    if not user.IsZoomed(hwnd):
        frame = wintypes.RECT()
        border_x, border_y = _frame_borders(user, dpi)
        if user.GetWindowRect(hwnd, ctypes.byref(frame)) and frame.top <= point.y < frame.top + border_y:
            if point.x < frame.left + border_x:
                return True, HTTOPLEFT
            if point.x >= frame.right - border_x:
                return True, HTTOPRIGHT
            return True, HTTOP

    if user.ScreenToClient(hwnd, ctypes.byref(point)):
        if 0 <= point.x < round(window.width() * window.devicePixelRatioF()) and 0 <= point.y < _caption_height(user, dpi):
            return True, HTCAPTION
    return False, 0
