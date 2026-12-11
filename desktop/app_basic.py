"""Face Matching Tool - basic desktop app.

Select Face 1 -> Select Face 2 -> Compare -> Match / No Match.

Run from the repository root:
    python desktop/app_basic.py
"""

import os
import sys
import tkinter
from concurrent.futures import ThreadPoolExecutor
from tkinter import filedialog

import customtkinter as ctk
from PIL import Image, ImageOps

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import FaceError, FaceMatcher  # noqa: E402

APP_NAME = "Face Matching Tool"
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
MONO_FONT = "Menlo" if sys.platform == "darwin" else "Consolas"
SHORTCUT_MOD, SHORTCUT_LABEL = ("Command", "⌘") if sys.platform == "darwin" else ("Control", "Ctrl+")
PREVIEW_SIZE = (260, 260)
CARD_WIDTH = 280
FILE_TYPES = [("Images", "*.jpg *.jpeg *.png *.bmp *.webp"), ("All files", "*.*")]


def open_image(path):
    """Open an image as upright RGB; raises on unreadable or non-image files."""
    with Image.open(path) as img:
        return ImageOps.exif_transpose(img).convert("RGB")


def ellipsize(text, limit=30):
    """Shorten text in the middle so both the start and the extension stay visible."""
    if len(text) <= limit:
        return text
    head = (limit - 1) // 2
    return text[:head] + "…" + text[head + 1 - limit:]


def make_button(master, text, command, **kwargs):
    """Accent button that looks disabled when disabled and is reachable with Tab + Space."""
    btn = ctk.CTkButton(
        master, text=text, command=command, fg_color=ACCENT, hover_color=ACCENT_HOVER,
        text_color_disabled=MUTED, border_color=TEXT, border_width=0, **kwargs,
    )
    # customtkinter does not expose takefocus: make the outer frame the single Tab stop.
    tkinter.Frame.configure(btn, takefocus=1)
    for child in btn.winfo_children():
        child.configure(takefocus=0)

    def ring(_):
        btn.after_idle(lambda: btn.configure(border_width=2 if str(btn.focus_get()).startswith(str(btn)) else 0))

    for bind in (btn.bind, lambda *a: tkinter.Frame.bind(btn, *a)):  # inner widgets, then the outer frame
        bind("<FocusIn>", ring)
        bind("<FocusOut>", ring)
        bind("<space>", lambda _: btn.invoke())
    return btn


def set_enabled(btn, enabled):
    btn.configure(state="normal" if enabled else "disabled", fg_color=ACCENT if enabled else BORDER)
    tkinter.Frame.configure(btn, takefocus=int(enabled))  # disabled buttons are skipped by Tab


def set_secondary(btn, enabled):
    """Text-style secondary action, so Compare stays the one primary button."""
    btn.configure(
        state="normal" if enabled else "disabled", fg_color=ACCENT_TINT if enabled else "transparent",
        hover_color=BORDER, text_color=ACCENT,
    )
    tkinter.Frame.configure(btn, takefocus=int(enabled))


def caption(master, text="", font=None, **kwargs):
    return ctk.CTkLabel(master, text=text, text_color=MUTED, font=font or ctk.CTkFont(size=11), height=16, **kwargs)


class FacePanel(ctk.CTkFrame):
    def __init__(self, master, title, index, on_select):
        super().__init__(master, corner_radius=12, fg_color=PANEL, border_width=1, border_color=BORDER)
        self.title = title
        self.image = None  # what gets compared: a file path (or an ndarray in subclasses)
        self.full = None  # the same picture as an upright PIL image
        self.name_text = ""
        ctk.CTkLabel(self, text=title, text_color=TEXT, font=ctk.CTkFont(size=14, weight="bold")).pack(pady=(10, 6))
        # Fixed-size frame so large or wide images never resize the panel or the window.
        frame = ctk.CTkFrame(self, width=PREVIEW_SIZE[0], height=PREVIEW_SIZE[1], fg_color=ACCENT_TINT, corner_radius=8)
        frame.pack(padx=16)
        frame.pack_propagate(False)
        self.preview = ctk.CTkLabel(frame, text="No image selected", text_color=MUTED)
        self.preview.pack(expand=True, fill="both")
        self.name = caption(self)
        self.name.pack(pady=(6, 0))
        self.button = make_button(self, f"Select {title}", on_select)
        self.button.pack(pady=(4, 0))
        caption(self, f"{SHORTCUT_LABEL}{index}").pack(pady=(2, 10))

    def show(self, image, full, name):
        self.image, self.full = image, full
        self.label = name
        self.name_text = ellipsize(name)
        self.clear_error()
        self.set_preview(full)

    def set_preview(self, img):
        img = img.copy()
        img.thumbnail(PREVIEW_SIZE)
        self.preview.configure(image=ctk.CTkImage(img, size=img.size), text="")

    def set_error(self, text):
        self.configure(border_color=NO_MATCH_COLOR, border_width=2)
        self.name.configure(text=text, text_color=NO_MATCH_COLOR)

    def clear_error(self):
        self.configure(border_color=BORDER, border_width=1)
        self.name.configure(text=self.name_text, text_color=MUTED)


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        self.configure(fg_color=BACKGROUND)
        self.matcher = None
        self.loading = False
        self.busy = False
        self.progress = None  # download fraction, written by the worker thread
        self.pool = ThreadPoolExecutor(max_workers=1)  # serializes model loading and comparisons

        ctk.CTkLabel(self, text=APP_NAME, text_color=TEXT, font=ctk.CTkFont(size=22, weight="bold")).pack(pady=(14, 0))
        ctk.CTkLabel(self, text="Select a photo for each face, then press Compare.", text_color=MUTED).pack()

        self.row = ctk.CTkFrame(self, fg_color="transparent")
        self.row.pack(padx=20, pady=(10, 20))
        self.panels = [self.make_panel(i) for i in (1, 2)]
        for i, panel in enumerate(self.panels):
            panel.grid(row=0, column=i, padx=8, sticky="n")
        self.build_card()

        self.bind("<Return>", lambda _: self.compare())
        for i in (1, 2):
            self.bind(f"<{SHORTCUT_MOD}-Key-{i}>", lambda _, i=i: self.select(i - 1))

        self.update_idletasks()
        # tkinter's own minsize: winfo_req* is already in scaled pixels, customtkinter's would scale it twice.
        tkinter.Tk.minsize(self, self.winfo_reqwidth(), self.winfo_reqheight())
        self.load_models()

    def make_panel(self, i):
        return FacePanel(self.row, f"Face {i}", i, lambda: self.select(i - 1))

    def build_card(self):
        """Result card next to the faces; its size is fixed by the panels, so results never move the layout."""
        self.card = ctk.CTkFrame(self.row, corner_radius=12, fg_color=PANEL, border_width=1, border_color=BORDER)
        self.card.grid(row=0, column=2, padx=8, sticky="ns")
        ctk.CTkFrame(self.card, width=CARD_WIDTH, height=0, fg_color="transparent").pack()  # fixes the card width
        self.compare_btn = make_button(
            self.card, "Compare", self.compare, width=CARD_WIDTH - 40, height=40,
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        self.compare_btn.pack(pady=(16, 0))
        self.compare_hint = caption(self.card, "Enter")
        self.compare_hint.pack(pady=(2, 12))
        self.bar = ctk.CTkProgressBar(self.card, width=CARD_WIDTH - 40, progress_color=ACCENT, fg_color=BORDER)
        self.verdict = ctk.CTkLabel(self.card, text="", font=ctk.CTkFont(size=30, weight="bold"), wraplength=CARD_WIDTH - 24)
        self.verdict.pack()
        sim = ctk.CTkFrame(self.card, fg_color="transparent")
        sim.pack()
        self.sim_label = ctk.CTkLabel(sim, text="", text_color=MUTED, font=ctk.CTkFont(size=13), height=20)
        self.sim_label.pack(side="left")
        self.sim_value = ctk.CTkLabel(sim, text="", text_color=TEXT, font=ctk.CTkFont(family=MONO_FONT, size=13), height=20)
        self.sim_value.pack(side="left", padx=(6, 0))
        self.tech = caption(self.card, font=ctk.CTkFont(family=MONO_FONT, size=11), wraplength=CARD_WIDTH - 32)
        self.tech.pack()
        self.detail = ctk.CTkLabel(
            self.card, text="", text_color=MUTED, font=ctk.CTkFont(size=12),
            wraplength=CARD_WIDTH - 32, justify="left",
        )
        self.detail.pack(padx=16, pady=(4, 8))

    # ---- background work -------------------------------------------------

    def run(self, job, on_done, on_error):
        """Run job in the worker thread and deliver its outcome on the Tk thread."""
        future = self.pool.submit(job)

        def poll():
            if not future.done():
                self.show_progress()
                self.after(50, poll)
            elif future.exception() is not None:
                self.stop_bar()
                on_error(future.exception())
            else:
                self.stop_bar()
                on_done(future.result())

        poll()

    def get_matcher(self):
        """Worker thread: download models if needed and load them once."""
        if self.matcher is None:
            try:
                self.matcher = FaceMatcher(progress_cb=self.on_progress)
            finally:
                self.progress = None
        return self.matcher

    def on_progress(self, fraction):
        # Called from the worker thread with a 0..1 download fraction.
        self.progress = fraction

    def show_progress(self):
        if self.progress is not None and self.progress < 1:
            self.start_bar(self.progress)
            self.detail.configure(text=f"Downloading face models… {self.progress:.0%}")

    def start_bar(self, fraction=None):
        """Show the progress bar: determinate when a fraction is known, otherwise indeterminate."""
        self.bar.pack(after=self.compare_hint, pady=(0, 10))
        if fraction is None:
            self.bar.configure(mode="indeterminate")
            self.bar.start()
        else:
            self.bar.stop()
            self.bar.configure(mode="determinate")
            self.bar.set(fraction)

    def stop_bar(self):
        self.bar.stop()
        self.bar.pack_forget()

    def load_models(self):
        self.loading = True
        self.update_compare_state()
        self.start_bar()
        self.detail.configure(text="Loading face models…")
        self.run(self.get_matcher, self.models_ready, self.model_failed)

    def models_ready(self, _):
        self.loading = False
        self.detail.configure(text="")
        self.update_compare_state()

    def model_failed(self, exc):
        self.loading = False
        self.update_compare_state()
        self.show_failure(exc)

    # ---- UI actions ------------------------------------------------------

    def select(self, i):
        if self.busy:
            return
        panel = self.panels[i]
        path = filedialog.askopenfilename(title=f"Select {panel.title}", filetypes=FILE_TYPES)
        if not path:
            return
        kept = panel.image is not None
        try:
            img = open_image(path)
        except Image.DecompressionBombError:  # keep Pillow's safety limit, but say why
            error, short = "the image is too large to preview (over 178 MP)", "Image too large"
        except Exception:
            error, short = "the selected file is not a valid image", "Not a valid image"
        else:
            panel.show(path, img, os.path.basename(path))
            self.clear_result()
            self.update_compare_state()
            return
        # A result on screen still belongs to the kept images; any older message must not outlive this error.
        if not (kept and self.sim_value.cget("text")):
            self.show_error(f"{panel.title}: {error}.")
        panel.set_error(short + (" — previous image kept" if kept else ""))

    def update_compare_state(self):
        # Selection is locked while comparing so the result always belongs to the shown pair.
        for p in self.panels:
            set_enabled(p.button, not self.busy)
        ready = all(p.image is not None for p in self.panels) and not (self.busy or self.loading)
        set_enabled(self.compare_btn, ready)
        text = "Preparing face models…" if self.loading else "Comparing…" if self.busy else "Compare"
        self.compare_btn.configure(text=text)

    def compare(self):
        if self.compare_btn.cget("state") == "disabled":
            return
        images = [p.image for p in self.panels]
        self.busy = True
        self.clear_result()
        self.update_compare_state()
        self.start_bar()
        self.run(lambda: self.get_matcher().compare(*images), self.show_result, self.compare_failed)

    def show_result(self, r):
        self.busy = False
        self.update_compare_state()
        if r["match"]:
            self.verdict.configure(text="Match", text_color=MATCH_COLOR)
        else:
            self.verdict.configure(text="No Match", text_color=NO_MATCH_COLOR)
        self.sim_label.configure(text="Similarity")
        self.sim_value.configure(text=f"{r['similarity']:.1%}  (match ≥ {r['threshold']:.0%})")
        self.tech.configure(text=f"cosine {1 - r['distance']:.3f} · distance {r['distance']:.3f}")
        notes = [f"Note (Face {i}): {w}" for i, q in enumerate(r["quality"], start=1) for w in q["warnings"]]
        self.detail.configure(text=notes[0] if notes else "")  # first quality warning only, so the result is not misread

    def compare_failed(self, exc):
        self.busy = False
        self.update_compare_state()
        self.show_failure(exc)

    def show_failure(self, exc):
        if not isinstance(exc, FaceError):
            self.show_error(f"Something went wrong: {message_of(exc)}")
            return
        # Core messages already name the image; detail is optional technical text (e.g. the models folder).
        self.show_error(exc.message, exc.detail)
        if exc.index:
            self.panels[exc.index - 1].set_error("No face detected" if exc.code == "no_face" else "Image could not be used")

    def show_error(self, text, detail=None):
        # An error is not a verdict: neutral heading, explanation below.
        self.clear_result()
        self.verdict.configure(text="Can't compare", text_color=TEXT, font=ctk.CTkFont(size=20, weight="bold"))
        self.detail.configure(text=text)
        self.tech.configure(text=detail or "")

    def clear_result(self):
        self.verdict.configure(text="", font=ctk.CTkFont(size=30, weight="bold"))
        for label in (self.sim_label, self.sim_value, self.tech, self.detail):
            label.configure(text="")
        for p in self.panels:
            p.clear_error()


def message_of(exc):
    return getattr(exc, "message", None) or str(exc) or type(exc).__name__


def main(app_class=App):
    ctk.set_appearance_mode("light")
    app_class().mainloop()
    # Skip joining the worker thread, which may still be downloading models after the window closes.
    os._exit(0)


if __name__ == "__main__":
    main()
