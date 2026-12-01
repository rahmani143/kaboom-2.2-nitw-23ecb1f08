"""Rounded surfaces for the ContactSync dashboard."""

import tkinter as tk
from tkinter import font


def _rectangle(canvas, width, height, radius, *, fill, outline, line_width=1):
    left, top = 1, 1
    right, bottom = width - 2, height - 2
    r = min(radius, (right - left) // 2, (bottom - top) // 2)
    if r < 1:
        return
    canvas.create_polygon(
        left+r, top, right-r, top, right, top, right, top+r,
        right, bottom-r, right, bottom, right-r, bottom, left+r, bottom,
        left, bottom, left, bottom-r, left, top+r, left, top,
        smooth=True, splinesteps=18, fill=fill, outline=outline, width=line_width,
    )


class RoundedCard(tk.Frame):
    def __init__(self, parent, *, fill, border):
        surrounding = parent.cget("background")
        super().__init__(parent, background=surrounding)
        self.surface = tk.Canvas(self, background=surrounding, highlightthickness=0, takefocus=False)
        self.surface.place(relwidth=1, relheight=1)
        self.content = tk.Frame(self, background=fill)
        self.content.pack(fill="both", expand=True, padx=15, pady=12)
        self.fill = fill
        self.border = border
        self.bind("<Configure>", self._draw)

    def set_border(self, color):
        self.border = color
        self._draw()

    def _draw(self, event=None):
        self.surface.delete("all")
        _rectangle(self.surface, self.winfo_width(), self.winfo_height(), 15, fill=self.fill, outline=self.border)


class RoundedButton(tk.Canvas):
    def __init__(self, parent, text, command, *, fill, color, hover, outline="", anchor="center", radius=9):
        self.face = font.Font(root=parent, family="Segoe UI", size=11)
        super().__init__(parent, background=parent.cget("background"), height=36,
                         width=self.face.measure(text) + 26, highlightthickness=0, cursor="hand2", takefocus=True)
        self.text, self.command = text, command
        self.fill, self.color, self.hover, self.outline = fill, color, hover, outline
        self.anchor = anchor
        self.radius = radius
        self.enabled = True
        self.badge = 0
        self.hovering = self.focused = False
        self.bind("<Configure>", self._draw)
        self.bind("<Enter>", lambda _: self._set_hover(True))
        self.bind("<Leave>", lambda _: self._set_hover(False))
        self.bind("<FocusIn>", lambda _: self._set_focus(True))
        self.bind("<FocusOut>", lambda _: self._set_focus(False))
        self.bind("<ButtonPress-1>", lambda _: self.focus_set())
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Return>", lambda _: self.invoke())
        self.bind("<space>", lambda _: self.invoke())

    def set_fill(self, fill):
        self.fill = fill
        self._draw()

    def set_text(self, text):
        self.text = text
        self.configure(width=self.face.measure(text) + 26)
        self._draw()

    def set_badge(self, count):
        self.badge = count
        self._draw()

    def set_enabled(self, enabled):
        self.enabled = enabled
        self.configure(takefocus=enabled, cursor="hand2" if enabled else "arrow")
        self._draw()

    def invoke(self):
        if self.enabled:
            self.command()
        return "break"

    def _release(self, event):
        if 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            return self.invoke()

    def _set_hover(self, value):
        self.hovering = value
        self._draw()

    def _set_focus(self, value):
        self.focused = value
        self._draw()

    def _draw(self, event=None):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        fill = self.hover if self.hovering and self.enabled else self.fill
        focus = self.focused and self.enabled
        _rectangle(self, width, height, self.radius, fill=fill,
                   outline="#83A6FC" if focus else self.outline, line_width=2 if focus else 1)
        self.create_text(13 if self.anchor == "w" else width // 2, height // 2,
                         text=self.text, fill=self.color if self.enabled else "#A3B1CD",
                         font=self.face, anchor=self.anchor)
        if self.badge > 0:
            label = str(self.badge) if self.badge < 100 else "99+"
            right = width - 9
            left = right - (29 if len(label) > 2 else 22)
            middle = height // 2
            if len(label) > 2:
                self.create_oval(left, middle - 11, left + 22, middle + 11, fill="#FFC24B", outline="")
                self.create_rectangle(left + 11, middle - 11, right - 11, middle + 11,
                                      fill="#FFC24B", outline="")
                self.create_oval(right - 22, middle - 11, right, middle + 11, fill="#FFC24B", outline="")
            else:
                self.create_oval(left, middle - 11, right, middle + 11, fill="#FFC24B", outline="")
            self.create_text((left + right) // 2, middle, text=label,
                             fill="#3C2800", font=("Segoe UI", 9, "bold"))
