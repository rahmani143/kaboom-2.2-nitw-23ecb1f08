"""Apply ContactSync colors to native Windows title bars."""

import sys
import tkinter as tk


ROOT_WINDOW = 2
CAPTION_COLOR = 35
CAPTION_TEXT_COLOR = 36


def install_titlebar_theme(root, background, foreground):
    if sys.platform != "win32":
        return

    from ctypes import byref, c_long, sizeof, windll, wintypes

    get_root_window = windll.user32.GetAncestor
    get_root_window.argtypes = (wintypes.HWND, wintypes.UINT)
    get_root_window.restype = wintypes.HWND
    set_attribute = windll.dwmapi.DwmSetWindowAttribute
    set_attribute.argtypes = (wintypes.HWND, wintypes.DWORD, wintypes.LPCVOID, wintypes.DWORD)
    set_attribute.restype = c_long

    def color_ref(value):
        red, green, blue = bytes.fromhex(value.lstrip("#"))
        return wintypes.DWORD(red | green << 8 | blue << 16)

    colors = ((CAPTION_COLOR, color_ref(background)), (CAPTION_TEXT_COLOR, color_ref(foreground)))

    def apply(window):
        if not window.winfo_exists() or window.overrideredirect():
            return
        # Tk returns the client handle. DWM styles the outer native window.
        hwnd = get_root_window(window.winfo_id(), ROOT_WINDOW)
        if hwnd:
            for attribute, color in colors:
                set_attribute(hwnd, attribute, byref(color), sizeof(color))

    def on_map(event):
        if isinstance(event.widget, (tk.Tk, tk.Toplevel)):
            root.after_idle(apply, event.widget)

    root.bind_all("<Map>", on_map, add="+")
