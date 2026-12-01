"""Connect Windows mouse side buttons to the app's page history."""

import sys
from collections import deque


def install_mouse_history(root, navigate):
    if sys.platform != "win32":
        return

    from ctypes import POINTER, WINFUNCTYPE, c_int, c_ssize_t, cast, windll, wintypes

    user32 = windll.user32
    hook_type = WINFUNCTYPE(c_ssize_t, c_int, wintypes.WPARAM, wintypes.LPARAM)
    install = user32.SetWindowsHookExW
    install.argtypes = (c_int, hook_type, wintypes.HINSTANCE, wintypes.DWORD)
    install.restype = wintypes.HANDLE
    unhook = user32.UnhookWindowsHookEx
    unhook.argtypes = (wintypes.HANDLE,)
    unhook.restype = wintypes.BOOL
    next_hook = user32.CallNextHookEx
    next_hook.argtypes = (wintypes.HANDLE, c_int, wintypes.WPARAM, wintypes.LPARAM)
    next_hook.restype = c_ssize_t
    ancestor = user32.GetAncestor
    ancestor.argtypes = (wintypes.HWND, wintypes.UINT)
    ancestor.restype = wintypes.HWND

    hook = None
    main_window = None
    pending = deque()
    poll = None
    directions = {1: -1, 2: 1}

    @hook_type
    def read_message(code, remove, message_pointer):
        if code >= 0 and remove == 1 and main_window:
            message = cast(message_pointer, POINTER(wintypes.MSG)).contents
            if message.message == 0x020C and ancestor(message.hWnd, 2) == main_window:
                direction = directions.get((message.wParam >> 16) & 0xFFFF)
                if direction:
                    message.message = 0
                    pending.append(direction)
        return next_hook(None, code, remove, message_pointer)

    def dispatch_pending():
        nonlocal poll
        while pending:
            direction = pending.popleft()
            if root.grab_current() is None:
                navigate(direction)
        poll = root.after(25, dispatch_pending)

    def connect(event):
        nonlocal hook, main_window, poll
        if event.widget is root and hook is None:
            main_window = ancestor(root.winfo_id(), 2)
            # WH_GETMESSAGE on this GUI thread only.
            hook = install(3, read_message, None, windll.kernel32.GetCurrentThreadId())
            if hook:
                poll = root.after(25, dispatch_pending)

    def disconnect(event):
        if event.widget is root and hook:
            unhook(hook)
            if poll is not None:
                root.after_cancel(poll)

    root.bind("<Map>", connect, add="+")
    root.bind("<Destroy>", disconnect, add="+")
