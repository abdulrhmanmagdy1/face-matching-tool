"""Face Matching Tool - pro desktop app.

Adds to the basic app: a confidence band, the full similarity metrics,
detection overlays, and per-image quality warnings.

Run from the repository root:
    python desktop/app_pro.py
"""

import os
from datetime import datetime
from tkinter import filedialog

import customtkinter as ctk
import cv2
from PIL import Image, ImageDraw

from app_basic import (
    ACCENT, ACCENT_TINT, BORDER, CARD_WIDTH, MATCH_COLOR, MUTED, NO_MATCH_COLOR, PREVIEW_SIZE, TEXT,
    App, FacePanel, main, make_button, message_of,
)
from core import build_report, confidence_band

SMALL_MATCH_COLOR = "#1A7F37"  # darker green: AA contrast for small text
INCONCLUSIVE_COLOR = "#B26A00"
BANDS = {
    "high": ("High confidence", SMALL_MATCH_COLOR),
    "inconclusive": ("! Inconclusive — manual review recommended", INCONCLUSIVE_COLOR),
    "low": ("Low similarity", NO_MATCH_COLOR),
}


def draw_face(img, face):
    """Return a preview-sized copy of img with the face box and 5 landmarks drawn on it."""
    preview = img.copy()
    preview.thumbnail(PREVIEW_SIZE)
    k = preview.width / img.width
    draw = ImageDraw.Draw(preview)
    draw.rectangle([v * k for v in face["bbox"]], outline=ACCENT, width=2)
    for x, y in face["landmarks"]:
        draw.ellipse([x * k - 3, y * k - 3, x * k + 3, y * k + 3], fill="white", outline=ACCENT)
    return preview


def set_secondary(btn, enabled):
    """Text-style secondary action, so Compare stays the one primary button."""
    btn.configure(
        state="normal" if enabled else "disabled", fg_color=ACCENT_TINT if enabled else "transparent",
        hover_color=BORDER, text_color=ACCENT,
    )


def dashed_frame(size, dash=8, inset=10):
    """Transparent image with a dashed border, used as the empty-state drop area."""
    img = Image.new("RGBA", size)
    draw = ImageDraw.Draw(img)
    w, h = size[0] - inset, size[1] - inset
    for x in range(inset, w, dash * 2):
        draw.line([(x, inset), (min(x + dash, w), inset)], fill=BORDER, width=2)
        draw.line([(x, h), (min(x + dash, w), h)], fill=BORDER, width=2)
    for y in range(inset, h, dash * 2):
        draw.line([(inset, y), (inset, min(y + dash, h))], fill=BORDER, width=2)
        draw.line([(w, y), (w, min(y + dash, h))], fill=BORDER, width=2)
    return img


class ProPanel(FacePanel):
    def __init__(self, master, title, index, on_select, on_camera):
        super().__init__(master, title, index, on_select)
        self.camera_btn = make_button(self, "Use camera", on_camera, height=24)
        self.camera_btn.pack(after=self.button, pady=(4, 0))
        self.placeholder = ctk.CTkImage(dashed_frame(PREVIEW_SIZE), size=PREVIEW_SIZE)
        self.preview.configure(cursor="hand2", compound="center")
        self.preview.bind("<Button-1>", lambda _: on_select())
        self.reset()

    def reset(self):
        self.image = self.full = None
        self.name_text = ""
        self.clear_error()
        self.preview.configure(image=self.placeholder, text="Click to select an image")

    def set_preview(self, img):
        super().set_preview(img)
        self.preview.configure(text="")


class ProApp(App):
    def make_panel(self, i):
        return ProPanel(self.row, f"Face {i}", i, lambda: self.select(i - 1), lambda: self.use_camera(i - 1))

    def build_card(self):
        super().build_card()
        wrap = CARD_WIDTH - 32
        self.band = ctk.CTkLabel(self.card, text="", font=ctk.CTkFont(size=13, weight="bold"), wraplength=wrap, height=20)
        self.band.pack(after=self.verdict)
        self.tech.configure(justify="center", height=32)
        self.warnings = ctk.CTkLabel(
            self.card, text="", text_color=MUTED, font=ctk.CTkFont(size=12), wraplength=wrap, justify="left",
        )
        self.warnings.pack(after=self.tech, padx=16, pady=(6, 0))
        self.actions = ctk.CTkFrame(self.card, fg_color="transparent")
        self.actions.pack(side="bottom", pady=(0, 14))
        self.export_btn = make_button(self.actions, "Export PDF report", self.export_report, width=CARD_WIDTH - 40)
        self.export_btn.pack(pady=(0, 8))
        self.new_btn = make_button(self.actions, "New comparison", self.new_comparison, width=CARD_WIDTH - 40)
        self.new_btn.pack()
        self.last = None  # (result, image1, image2) of the result on screen

    def show_result(self, r):
        super().show_result(r)
        self.last = (r, *(p.image for p in self.panels))
        self.update_compare_state()
        if r["match"]:
            self.verdict.configure(text="✓ MATCH", text_color=MATCH_COLOR)
        else:
            self.verdict.configure(text="✕ NO MATCH", text_color=NO_MATCH_COLOR)
        label, color = BANDS[confidence_band(r["similarity"])]
        self.band.configure(text=label, text_color=color)
        self.tech.configure(
            text=f"cosine {1 - r['distance']:.3f} · distance {r['distance']:.3f}\nthreshold {r['threshold']:.2f}"
        )
        for panel, face in zip(self.panels, r["faces"]):
            img = draw_face(panel.full, face)
            panel.preview.configure(image=ctk.CTkImage(img, size=img.size))
        lines = [f"Face {i}: {w}" for i, q in enumerate(r["quality"], start=1) for w in q["warnings"]]
        self.warnings.configure(
            text="\n".join(lines) or "No image quality issues found.", text_color=TEXT if lines else MUTED,
        )
        self.detail.configure(text="")  # the basic app's single note is superseded by the full list

    def clear_result(self):
        super().clear_result()
        self.last = None
        self.detail.configure(text_color=MUTED)
        for label in (self.band, self.warnings):
            label.configure(text="")
        for panel in self.panels:
            if panel.full is not None:
                panel.set_preview(panel.full)  # drop the overlay of the previous result

    def update_compare_state(self):
        super().update_compare_state()
        for p in self.panels:
            set_secondary(p.camera_btn, not self.busy)
        set_secondary(self.new_btn, not self.busy and any(p.image is not None for p in self.panels))
        set_secondary(self.export_btn, not self.busy and self.last is not None)

    def export_report(self):
        if self.last is None or self.busy:
            return
        out = filedialog.asksaveasfilename(
            title="Export PDF report", defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
            initialfile=f"face-comparison-{datetime.now():%Y%m%d-%H%M%S}.pdf",
        )
        if not out:
            return
        # Runs on the UI thread: a one-page report takes well under a second.
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            build_report(*self.last, out)
            self.detail.configure(text=f"Report saved: {os.path.basename(out)}", text_color=MUTED)
        except Exception as exc:
            self.detail.configure(text=f"Could not save the report: {message_of(exc)}", text_color=NO_MATCH_COLOR)
        finally:
            self.configure(cursor="")

    def use_camera(self, i):
        if self.busy:
            return
        from camera import take_snapshot  # imported on demand: the camera is optional
        panel = self.panels[i]
        frame = take_snapshot(self, f"{panel.title}: camera")
        if frame is None:
            return
        full = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        panel.show(frame, full, f"Camera snapshot {datetime.now():%H:%M:%S}")
        self.clear_result()
        self.update_compare_state()

    def new_comparison(self):
        if self.busy:
            return
        for panel in self.panels:
            panel.reset()
        self.clear_result()
        self.update_compare_state()


if __name__ == "__main__":
    main(ProApp)
