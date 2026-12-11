"""Face Matching Tool - basic desktop app.

Select Face 1 -> Select Face 2 -> Compare -> Match / No Match.

Run from the repository root:
    python desktop/app_basic.py
"""

import os
import sys
from concurrent.futures import ThreadPoolExecutor
from tkinter import filedialog

import customtkinter as ctk
from PIL import Image, ImageOps

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import FaceError, FaceMatcher  # noqa: E402

ACCENT = "#0165B4"
ACCENT_HOVER = "#014F8C"
ACCENT_TINT = "#E6F0F8"
BACKGROUND = "#FFFFFF"
PANEL = "#F5F7FA"
BORDER = "#D9DEE5"
TEXT = "#1A1F26"
MUTED = "#5B6573"
MATCH_COLOR = "#1E8E3E"
NO_MATCH_COLOR = "#C62828"
ERROR_COLOR = "#B26A00"
MONO_FONT = "Menlo" if sys.platform == "darwin" else "Consolas"
PREVIEW_SIZE = (260, 260)
FILE_TYPES = [("Images", "*.jpg *.jpeg *.png *.bmp *.webp"), ("All files", "*.*")]


def open_image(path):
    """Open an image as upright RGB; raises on unreadable or non-image files."""
    with Image.open(path) as img:
        return ImageOps.exif_transpose(img).convert("RGB")


class FacePanel(ctk.CTkFrame):
    def __init__(self, master, title, on_select):
        super().__init__(master, corner_radius=12, fg_color=PANEL, border_width=1, border_color=BORDER)
        self.title = title
        self.image = None  # what gets compared: a file path (or an ndarray in subclasses)
        self.full = None  # the same picture as an upright PIL image
        ctk.CTkLabel(self, text=title, text_color=TEXT, font=ctk.CTkFont(size=14, weight="bold")).pack(pady=(10, 6))
        self.preview = ctk.CTkLabel(
            self, text="No image selected", text_color=MUTED,
            width=PREVIEW_SIZE[0], height=PREVIEW_SIZE[1],
            fg_color=ACCENT_TINT, corner_radius=8,
        )
        self.preview.pack(padx=16)
        self.name = ctk.CTkLabel(self, text="", text_color=MUTED, font=ctk.CTkFont(size=11))
        self.name.pack(pady=(6, 0))
        self.button = ctk.CTkButton(
            self, text=f"Select {title}", command=on_select,
            fg_color=ACCENT, hover_color=ACCENT_HOVER,
        )
        self.button.pack(pady=(4, 12))

    def show(self, image, full, name):
        self.image, self.full = image, full
        self.set_preview(full)
        self.name.configure(text=name)

    def set_preview(self, img):
        img = img.copy()
        img.thumbnail(PREVIEW_SIZE)
        self.preview.configure(image=ctk.CTkImage(img, size=img.size), text="")


class App(ctk.CTk):
    Panel = FacePanel

    def __init__(self):
        super().__init__()
        self.title("Face Matching Tool")
        self.configure(fg_color=BACKGROUND)
        self.minsize(656, 620)  # natural size at 100% scaling; customtkinter scales it for HiDPI
        self.matcher = None
        self.pool = ThreadPoolExecutor(max_workers=1)  # serializes model loading and comparisons

        ctk.CTkLabel(self, text="Face Matching", text_color=TEXT, font=ctk.CTkFont(size=22, weight="bold")).pack(pady=(14, 0))
        ctk.CTkLabel(self, text="Select two face images and compare them.", text_color=MUTED).pack()

        self.row = ctk.CTkFrame(self, fg_color="transparent")
        self.row.pack(padx=20, pady=10)
        self.panels = [
            self.Panel(self.row, "Face 1", lambda: self.select(0)),
            self.Panel(self.row, "Face 2", lambda: self.select(1)),
        ]
        for i, panel in enumerate(self.panels):
            panel.grid(row=0, column=i, padx=8, sticky="n")
        self.build_result(self)

        self.busy = False
        self.progress = ""  # written by the worker thread, shown by the Tk thread
        self.run(self.get_matcher, lambda _: None, self.model_failed)

    def build_result(self, parent):
        self.compare_btn = ctk.CTkButton(
            parent, text="Compare", command=self.compare, state="disabled",
            width=220, height=40, font=ctk.CTkFont(size=15, weight="bold"),
            fg_color=ACCENT, hover_color=ACCENT_HOVER,
        )
        self.compare_btn.pack()

        self.result = ctk.CTkLabel(parent, text="", font=ctk.CTkFont(size=30, weight="bold"))
        self.result.pack(pady=(8, 0))
        self.detail = ctk.CTkLabel(parent, text="", text_color=MUTED, wraplength=640, font=ctk.CTkFont(size=13))
        self.detail.pack()
        self.status = ctk.CTkLabel(parent, text="", text_color=MUTED, font=ctk.CTkFont(size=12))
        self.status.pack(pady=(0, 8))

    # ---- background work -------------------------------------------------

    def run(self, job, on_done, on_error):
        """Run job in the worker thread and deliver its outcome on the Tk thread."""
        future = self.pool.submit(job)

        def poll():
            self.set_status(self.progress)
            if not future.done():
                self.after(50, poll)
            elif future.exception() is not None:
                on_error(future.exception())
            else:
                on_done(future.result())

        poll()

    def get_matcher(self):
        """Worker thread: download models if needed and load them once."""
        if self.matcher is None:
            self.progress = "Loading face models..."
            try:
                self.matcher = FaceMatcher(progress_cb=self.on_progress)
            finally:
                self.progress = ""
        return self.matcher

    def on_progress(self, fraction):
        # Called from the worker thread with a 0..1 download fraction.
        self.progress = f"Downloading face models... {fraction:.0%}"

    def set_status(self, text):
        self.status.configure(text=text)

    def model_failed(self, exc):
        self.show_error(f"Could not load the face models: {message_of(exc)}")

    # ---- UI actions ------------------------------------------------------

    def select(self, i):
        panel = self.panels[i]
        path = filedialog.askopenfilename(title=f"Select {panel.title}", filetypes=FILE_TYPES)
        if not path:
            return
        try:
            img = open_image(path)
        except Exception:
            self.show_error(f"{panel.title}: the selected file is not a valid image.")
            return
        panel.show(path, img, os.path.basename(path))
        self.clear_result()
        self.update_compare_state()

    def update_compare_state(self):
        # Selection is locked while comparing so the result always belongs to the shown pair.
        for p in self.panels:
            p.button.configure(state="disabled" if self.busy else "normal")
        ready = all(p.image is not None for p in self.panels) and not self.busy
        self.compare_btn.configure(state="normal" if ready else "disabled")

    def compare(self):
        images = [p.image for p in self.panels]
        self.busy = True
        self.update_compare_state()
        self.clear_result()
        self.result.configure(text="Comparing...", text_color=MUTED)
        self.run(lambda: self.get_matcher().compare(*images), self.show_result, self.compare_failed)

    def show_result(self, r):
        self.busy = False
        self.update_compare_state()
        if r["match"]:
            self.result.configure(text="Match", text_color=MATCH_COLOR)
        else:
            self.result.configure(text="No Match", text_color=NO_MATCH_COLOR)
        self.detail.configure(text=f"Similarity {r['similarity']:.1%}", font=ctk.CTkFont(family=MONO_FONT, size=13))

    def compare_failed(self, exc):
        self.busy = False
        self.update_compare_state()
        if not isinstance(exc, FaceError):
            self.show_error(f"Comparison failed: {message_of(exc)}")
            return
        if exc.code == "model_missing":
            self.show_error(message_of(exc))
            return
        text = {
            "invalid_image": "the image could not be read.",
            "no_face": "no face was detected. Use a clearer, front-facing photo.",
        }.get(exc.code, message_of(exc))
        self.show_error(f"Face {exc.index}: {text}" if exc.index else text)

    def show_error(self, text):
        self.result.configure(text="Error", text_color=ERROR_COLOR)
        self.detail.configure(text=text, font=ctk.CTkFont(size=13))

    def clear_result(self):
        self.result.configure(text="")
        self.detail.configure(text="")


def message_of(exc):
    return getattr(exc, "message", None) or str(exc) or type(exc).__name__


def main(app_class=App):
    ctk.set_appearance_mode("light")
    app_class().mainloop()
    # Skip joining the worker thread, which may still be downloading models after the window closes.
    os._exit(0)


if __name__ == "__main__":
    main()
