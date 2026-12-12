"""Webcam snapshot dialog for the pro app (optional: everything else works without a camera)."""

import sys

import cv2
import customtkinter as ctk
from PIL import Image

from app_basic import BACKGROUND, MUTED, make_button, set_enabled, set_secondary

VIEW_SIZE = (480, 360)


class CameraDialog(ctk.CTkToplevel):
    def __init__(self, master, title):
        super().__init__(master, fg_color=BACKGROUND)
        self.title(title)
        self.resizable(False, False)
        self.frame = None  # latest BGR frame
        self.result = None
        self.closed = False
        self.view = ctk.CTkLabel(self, text="Starting camera…", text_color=MUTED, width=VIEW_SIZE[0], height=VIEW_SIZE[1])
        self.view.pack(padx=16, pady=(16, 8))
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(pady=(0, 16))
        self.capture_btn = make_button(row, "Take photo", self.take)
        self.capture_btn.pack(side="left", padx=6)
        cancel = make_button(row, "Cancel", self.close)
        set_secondary(cancel, True)
        cancel.pack(side="left", padx=6)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Return>", lambda _: self.take())
        self.bind("<Escape>", lambda _: self.close())
        self.transient(master)
        self.after(50, self.open)  # let the window appear before the (slow) device open

    def open(self):
        if self.closed:  # dialog was closed before the device was opened
            return
        # DirectShow on Windows: the default MSMF backend can block the UI thread for seconds.
        self.cap = cv2.VideoCapture(0, cv2.CAP_DSHOW) if sys.platform == "win32" else cv2.VideoCapture(0)
        self.grab_set()  # modal even on failure, so a second camera dialog can't open
        if not self.cap.isOpened():
            set_enabled(self.capture_btn, False)
            if sys.platform == "darwin":  # first use: open fails while macOS is still asking for permission
                text = "Allow camera access when macOS asks,\nthen press Use camera again."
            else:
                text = "No camera available.\nCheck that one is connected and that\nthis app is allowed to use it."
            self.view.configure(text=text)
            return
        self.tick()

    def tick(self):
        if self.closed:
            return
        ok, frame = self.cap.read()
        if ok:
            self.frame = frame
            img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            img.thumbnail(VIEW_SIZE)
            self.view.configure(image=ctk.CTkImage(img, size=img.size), text="")
        self.after(30, self.tick)

    def take(self):
        if self.frame is not None:
            self.result = self.frame.copy()
            self.close()

    def close(self):
        self.closed = True
        if hasattr(self, "cap"):
            self.cap.release()
        self.destroy()


def take_snapshot(master, title):
    """Show a live camera view; return the captured BGR frame, or None if cancelled."""
    dialog = CameraDialog(master, title)
    master.wait_window(dialog)
    return dialog.result
