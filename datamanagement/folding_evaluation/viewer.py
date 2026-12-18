#!/usr/bin/env python3
"""Browse the folding-evaluation figures and combine selected ones into one image.

Usage (from anywhere):
    python3 datamanagement/folding_evaluation/viewer.py [figure folder]

The default folder is figures/ next to this script.
See README.md in this folder.
"""

import sys
import threading
import traceback
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from PIL import Image, ImageDraw, ImageFont, ImageTk

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
DEFAULT_DIR = HERE / "figures"
IMAGE_EXTS = {".png", ".jpg", ".jpeg"}
WIDE_ASPECT = 2.2  # images wider than this (width / height) can span a full row
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


# ----------------------------------------------------------------------------
# Combining
# ----------------------------------------------------------------------------
def load_font(size):
    try:
        from matplotlib import font_manager
        path = font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans", weight="bold"))
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default(size=size)


def combine_images(paths, columns=2, letters=True, title="", wide_full_row=True, gap=40, margin=60):
    """Arrange images row by row in a grid and return one RGB image.

    Every image is scaled to the same cell width (the median width of the
    normal images), so figures saved at the same size line up. With
    wide_full_row, very wide images get a row of their own.
    """
    images = [Image.open(p).convert("RGB") for p in paths]
    if not images:
        raise ValueError("No images selected.")
    columns = max(1, int(columns))

    def is_wide(im):
        return wide_full_row and im.width / im.height > WIDE_ASPECT

    normal = sorted(im.width for im in images if not is_wide(im)) or sorted(im.width for im in images)
    cell_w = normal[len(normal) // 2]

    rows, cur = [], []
    for im in images:
        if is_wide(im) and columns > 1:
            if cur:
                rows.append(cur)
                cur = []
            rows.append([(im, columns)])
        else:
            cur.append((im, 1))
            if len(cur) == columns:
                rows.append(cur)
                cur = []
    if cur:
        rows.append(cur)

    letter_font = load_font(max(18, int(cell_w * 0.04)))
    title_font = load_font(max(22, int(cell_w * 0.05)))
    label_h = int(letter_font.size * 1.5) if letters else 0
    title_h = int(title_font.size * 2.2) if title else 0

    scaled = []
    for row in rows:
        items = []
        for im, span in row:
            w = span * cell_w + (span - 1) * gap
            h = max(1, round(im.height * w / im.width))
            items.append((im.resize((w, h), Image.LANCZOS), span))
        scaled.append(items)

    total_w = 2 * margin + columns * cell_w + (columns - 1) * gap
    row_heights = [max(im.height for im, _ in items) + label_h for items in scaled]
    total_h = 2 * margin + title_h + sum(row_heights) + gap * (len(rows) - 1)

    canvas = Image.new("RGB", (total_w, total_h), "white")
    draw = ImageDraw.Draw(canvas)
    if title:
        draw.text((margin, margin), title, fill="#191919", font=title_font)

    y = margin + title_h
    n = 0
    for items, rh in zip(scaled, row_heights):
        x = margin
        for im, span in items:
            if letters:
                draw.text((x, y), LETTERS[n % len(LETTERS)], fill="#191919", font=letter_font)
            canvas.paste(im, (x, y + label_h))
            x += span * cell_w + span * gap
            n += 1
        y += rh + gap
    return canvas


# ----------------------------------------------------------------------------
# GUI
# ----------------------------------------------------------------------------
class Viewer(tk.Tk):
    def __init__(self, folder):
        super().__init__()
        self.title("Folding evaluation figures")
        self.geometry("1500x900")
        self.minsize(1000, 600)

        self.folder = Path(folder)
        self.files = []           # images in the folder
        self.combine = []         # paths chosen for combining, in order
        self.preview_src = None   # PIL image currently shown
        self.preview_tk = None
        self.combined = None      # last combined PIL image

        self._build()
        self.load_folder(self.folder)

    # --- layout -------------------------------------------------------------
    def _build(self):
        top = ttk.Frame(self, padding=(8, 6))
        top.pack(fill="x")
        ttk.Button(top, text="Open folder…", command=self.choose_folder).pack(side="left")
        ttk.Button(top, text="Reload", command=lambda: self.load_folder(self.folder)).pack(side="left", padx=4)
        ttk.Button(top, text="Run analysis on CSV…", command=self.run_analysis).pack(side="left", padx=(12, 4))
        self.folder_var = tk.StringVar()
        ttk.Label(top, textvariable=self.folder_var, foreground="#666").pack(side="left", padx=12)
        self.status = tk.StringVar(value="")
        ttk.Label(top, textvariable=self.status, foreground="#257de0").pack(side="right")

        panes = ttk.PanedWindow(self, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        # Left: available figures
        left = ttk.Frame(panes, padding=4)
        ttk.Label(left, text="Figures (double-click to add)", font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        self.file_list = tk.Listbox(left, exportselection=False, activestyle="none", width=32)
        self.file_list.pack(fill="both", expand=True, pady=4)
        self.file_list.bind("<<ListboxSelect>>", lambda e: self.show_selected(self.file_list, self.files))
        self.file_list.bind("<Double-Button-1>", lambda e: self.add_selected())
        row = ttk.Frame(left)
        row.pack(fill="x")
        ttk.Button(row, text="Add →", command=self.add_selected).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Add all", command=self.add_all).pack(side="left", expand=True, fill="x", padx=(4, 0))
        panes.add(left, weight=1)

        # Centre: preview
        centre = ttk.Frame(panes, padding=4)
        self.preview_label = tk.StringVar(value="Preview")
        ttk.Label(centre, textvariable=self.preview_label, font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        self.canvas = tk.Canvas(centre, background="#f4f4f4", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, pady=4)
        self.canvas.bind("<Configure>", lambda e: self.redraw_preview())
        panes.add(centre, weight=4)

        # Right: combine list and options
        right = ttk.Frame(panes, padding=4)
        ttk.Label(right, text="Combine (in this order)", font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        self.combine_list = tk.Listbox(right, exportselection=False, activestyle="none", width=32)
        self.combine_list.pack(fill="both", expand=True, pady=4)
        self.combine_list.bind("<<ListboxSelect>>", lambda e: self.show_selected(self.combine_list, self.combine))
        self.combine_list.bind("<Delete>", lambda e: self.remove_selected())
        row = ttk.Frame(right)
        row.pack(fill="x")
        for text, cmd in [("↑", lambda: self.move(-1)), ("↓", lambda: self.move(1)),
                          ("Remove", self.remove_selected), ("Clear", self.clear)]:
            ttk.Button(row, text=text, command=cmd, width=7 if len(text) > 1 else 3).pack(side="left", padx=1)

        opts = ttk.LabelFrame(right, text="Layout", padding=6)
        opts.pack(fill="x", pady=8)
        ttk.Label(opts, text="Columns").grid(row=0, column=0, sticky="w")
        self.columns = tk.IntVar(value=2)
        ttk.Spinbox(opts, from_=1, to=6, textvariable=self.columns, width=5).grid(row=0, column=1, sticky="w")
        ttk.Label(opts, text="Title").grid(row=1, column=0, sticky="w", pady=4)
        self.title_var = tk.StringVar()
        ttk.Entry(opts, textvariable=self.title_var, width=26).grid(row=1, column=1, sticky="we", pady=4)
        self.letters = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts, text="Panel letters (A, B, …)", variable=self.letters,
                        command=self.refresh_combine).grid(row=2, column=0, columnspan=2,
                                                                                         sticky="w")
        self.wide = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts, text="Wide figures get a full row", variable=self.wide).grid(row=3, column=0, columnspan=2,
                                                                                          sticky="w")
        opts.columnconfigure(1, weight=1)

        ttk.Button(right, text="Preview combined", command=self.preview_combined).pack(fill="x")
        ttk.Button(right, text="Save combined…", command=self.save_combined).pack(fill="x", pady=4)
        panes.add(right, weight=1)

    # --- folder / files -----------------------------------------------------
    def choose_folder(self):
        d = filedialog.askdirectory(initialdir=self.folder if self.folder.exists() else REPO_ROOT)
        if d:
            self.load_folder(Path(d))

    def load_folder(self, folder):
        self.folder = Path(folder)
        self.folder_var.set(str(self.folder))
        self.files = sorted(p for p in self.folder.glob("*") if p.suffix.lower() in IMAGE_EXTS) \
            if self.folder.is_dir() else []
        self.file_list.delete(0, "end")
        for p in self.files:
            self.file_list.insert("end", p.name)
        # Keep combine entries that still exist.
        self.combine = [p for p in self.combine if p.exists()]
        self.refresh_combine()
        self.status.set(f"{len(self.files)} images" if self.files else "No images in this folder")
        if self.files:
            self.file_list.selection_set(0)
            self.show_selected(self.file_list, self.files)
        else:
            self.set_preview(None, "Preview")

    # --- preview ------------------------------------------------------------
    def show_selected(self, listbox, paths):
        sel = listbox.curselection()
        if not sel:
            return
        path = paths[sel[0]]
        try:
            img = Image.open(path)
            img.load()
        except Exception as e:
            messagebox.showerror("Could not open image", f"{path}\n\n{e}")
            return
        self.set_preview(img, f"{path.name}  ({img.width}×{img.height} px)")

    def set_preview(self, img, label):
        self.preview_src = img
        self.preview_label.set(label)
        self.redraw_preview()

    def redraw_preview(self):
        self.canvas.delete("all")
        if self.preview_src is None:
            return
        cw, ch = max(1, self.canvas.winfo_width() - 16), max(1, self.canvas.winfo_height() - 16)
        img = self.preview_src.copy()
        img.thumbnail((cw, ch), Image.LANCZOS)
        self.preview_tk = ImageTk.PhotoImage(img)
        self.canvas.create_image(self.canvas.winfo_width() // 2, self.canvas.winfo_height() // 2,
                                 image=self.preview_tk, anchor="center")

    # --- combine list -------------------------------------------------------
    def refresh_combine(self, select=None):
        self.combine_list.delete(0, "end")
        for i, p in enumerate(self.combine):
            prefix = f"{LETTERS[i % 26]}  " if self.letters.get() else ""
            self.combine_list.insert("end", prefix + p.name)
        if select is not None and 0 <= select < len(self.combine):
            self.combine_list.selection_set(select)
            self.combine_list.see(select)

    def add_selected(self):
        for i in self.file_list.curselection():
            self.combine.append(self.files[i])
        self.refresh_combine(select=len(self.combine) - 1)

    def add_all(self):
        self.combine.extend(p for p in self.files if p.stem != "00_overview")
        self.refresh_combine()

    def remove_selected(self):
        sel = self.combine_list.curselection()
        if sel:
            del self.combine[sel[0]]
            self.refresh_combine(select=min(sel[0], len(self.combine) - 1))

    def clear(self):
        self.combine = []
        self.refresh_combine()

    def move(self, step):
        sel = self.combine_list.curselection()
        if not sel:
            return
        i, j = sel[0], sel[0] + step
        if 0 <= j < len(self.combine):
            self.combine[i], self.combine[j] = self.combine[j], self.combine[i]
            self.refresh_combine(select=j)

    def build_combined(self):
        if not self.combine:
            messagebox.showinfo("Nothing to combine", "Add figures to the list on the right first.")
            return None
        try:
            return combine_images(self.combine, self.columns.get(), self.letters.get(),
                                  self.title_var.get().strip(), self.wide.get())
        except Exception as e:
            messagebox.showerror("Could not combine", str(e))
            return None

    def preview_combined(self):
        self.combined = self.build_combined()
        if self.combined is not None:
            self.set_preview(self.combined, f"Combined: {len(self.combine)} figures "
                                            f"({self.combined.width}×{self.combined.height} px)")

    def save_combined(self):
        img = self.build_combined()
        if img is None:
            return
        path = filedialog.asksaveasfilename(
            initialdir=self.folder, initialfile="combined.png", defaultextension=".png",
            filetypes=[("PNG", "*.png"), ("PDF", "*.pdf"), ("JPEG", "*.jpg")])
        if not path:
            return
        path = Path(path)
        try:
            if path.suffix.lower() == ".pdf":
                img.save(path, "PDF", resolution=200)
            elif path.suffix.lower() in (".jpg", ".jpeg"):
                img.save(path, quality=95)
            else:
                img.save(path)
        except Exception as e:
            messagebox.showerror("Could not save", str(e))
            return
        self.status.set(f"Saved {path.name}")
        if path.parent.resolve() == self.folder.resolve():
            self.load_folder(self.folder)

    # --- analysis -----------------------------------------------------------
    def run_analysis(self):
        csv_path = filedialog.askopenfilename(title="Results CSV", initialdir=HERE,
                                              filetypes=[("CSV", "*.csv"), ("All files", "*")])
        if not csv_path:
            return
        out_dir = self.folder
        self.status.set("Running analysis…")
        self.config(cursor="watch")

        def work():
            try:
                sys.path.insert(0, str(HERE))
                import analyze
                _, paths = analyze.run(csv_path, out_dir, echo=False)
                self.after(0, lambda: self.analysis_done(f"Analysis done: {len(paths)} files written"))
            except Exception as e:
                tb = traceback.format_exc()
                print(tb, file=sys.stderr)
                self.after(0, lambda: self.analysis_done(None, f"{e}"))

        threading.Thread(target=work, daemon=True).start()

    def analysis_done(self, message, error=None):
        self.config(cursor="")
        if error:
            self.status.set("Analysis failed")
            messagebox.showerror("Analysis failed", error)
            return
        self.status.set(message)
        self.load_folder(self.folder)


def main():
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DIR
    Viewer(folder).mainloop()


if __name__ == "__main__":
    main()
