"""
TSA DBN Interface - IEEE 39-bus transient stability prediction

    choose a case  ->  PSS(R)E simulation  ->  model inputs
                   ->  trained DBN  ->  STABLE / UNSTABLE (+ check against the simulation)

Two DBN models can be switched in the "DBN model" card:
    * 27 trajectory-cluster features at 21 cycles after fault clearing
    * raw rotor angles of the generators at 33 cycles after fault clearing

Run it from VS Code or a terminal (not inside PSS(R)E):

    python TSA_DBN_Interface.py

Keep Simulate_and_Predict_IEEE39.py in the SAME folder: it does the simulation and
the prediction; this file only provides the window. No extra packages are needed.
"""

import os
import io
import sys
import json
import time
import contextlib

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import matplotlib
try:
    matplotlib.use("TkAgg")
except Exception:
    pass
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk

SETTINGS_FILE = os.path.join(HERE, "tsa_interface_settings.json")

# ---------------------------------------------------------------- colours (light theme)
BG = "#f4f6fb"          # window background
CARD = "#ffffff"        # cards
BORDER = "#e2e8f0"
TEXT = "#0f172a"
MUTED = "#64748b"
ACCENT = "#2563eb"
ACCENT_DARK = "#1d4ed8"
ACCENT_SOFT = "#dbeafe"
GREEN = "#16a34a"
GREEN_SOFT = "#dcfce7"
RED = "#dc2626"
RED_SOFT = "#fee2e2"
AMBER = "#d97706"
NEUTRAL = "#e2e8f0"
HEADER = "#0f172a"
SECTION_BG = "#e0ecff"      # highlighted strip behind the 1 · 2 · 3 section titles
SECTION_BORDER = "#bfd4fb"
FONT = "Segoe UI"
MONO = "Consolas"

DUR_MIN, DUR_MAX = 0.01, 1.0            # any fault duration in this range (s)
END_MIN, END_MAX = 2.0, 30.0            # simulation time range (s)

EVENT_SHORT = ["Bus fault", "Bus fault + bus trip", "Line fault", "Line fault + line trip",
               "Generator trip", "Load disconnection"]

# The two DBN models: key -> (name in the selector, short name for the history table)
MODEL_CHOICES = {"cluster": ("27 trajectory-cluster features", "27 features"),
                 "angles": ("Raw rotor angles (10 generators)", "Rotor angles")}


# =====================================================================================
# Small building blocks
# =====================================================================================

def setup_styles(root):
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except Exception:
        pass
    st.configure(".", font=(FONT, 10), background=CARD, foreground=TEXT)
    for w in ("TCombobox", "TSpinbox", "TEntry"):
        st.configure(w, fieldbackground="white", background="white", foreground=TEXT,
                     bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER,
                     arrowcolor=ACCENT, padding=5, relief="flat")
        st.map(w, bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)],
               fieldbackground=[("readonly", "white"), ("disabled", "#f1f5f9")],
               foreground=[("disabled", "#94a3b8")], arrowcolor=[("disabled", "#cbd5e1")])
    st.configure("Accent.TButton", background=ACCENT, foreground="white", font=(FONT, 11, "bold"),
                 padding=(10, 11), borderwidth=0, focuscolor=ACCENT, lightcolor=ACCENT, darkcolor=ACCENT)
    st.map("Accent.TButton", background=[("disabled", "#93c5fd"), ("pressed", ACCENT_DARK),
                                         ("active", ACCENT_DARK)],
           foreground=[("disabled", "white")])
    st.configure("Ghost.TButton", background="white", foreground=TEXT, bordercolor=BORDER,
                 lightcolor="white", darkcolor="white", padding=(8, 7), focuscolor="white")
    st.map("Ghost.TButton", background=[("active", "#f1f5f9")])
    st.configure("Chip.TButton", background="#f1f5f9", foreground=TEXT, padding=(4, 2),
                 font=(FONT, 9), borderwidth=0, focuscolor="#f1f5f9", lightcolor="#f1f5f9",
                 darkcolor="#f1f5f9")
    st.map("Chip.TButton", background=[("disabled", "#f8fafc"), ("active", ACCENT_SOFT)],
           foreground=[("disabled", "#cbd5e1"), ("active", ACCENT_DARK)])
    st.configure("Horizontal.TScale", background=ACCENT, troughcolor=BORDER, bordercolor=CARD,
                 lightcolor=ACCENT, darkcolor=ACCENT)
    st.configure("Treeview", background="white", fieldbackground="white", foreground=TEXT,
                 rowheight=26, borderwidth=0, font=(FONT, 9))
    st.configure("Treeview.Heading", background="#f8fafc", foreground=MUTED, font=(FONT, 9, "bold"),
                 relief="flat", bordercolor=BORDER, lightcolor="#f8fafc", darkcolor="#f8fafc")
    st.map("Treeview", background=[("selected", ACCENT_SOFT)], foreground=[("selected", TEXT)])
    st.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 0, 0, 0))
    st.configure("TNotebook.Tab", background=BG, foreground=MUTED, padding=(16, 7), borderwidth=0,
                 font=(FONT, 10), lightcolor=BG, bordercolor=BG)
    st.map("TNotebook.Tab", background=[("selected", CARD)], foreground=[("selected", ACCENT)],
           lightcolor=[("selected", CARD)])
    st.configure("Vertical.TScrollbar", background=BORDER, troughcolor=BG, bordercolor=BG,
                 arrowcolor=MUTED, lightcolor=BORDER, darkcolor=BORDER)
    root.option_add("*TCombobox*Listbox.font", (FONT, 10))
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", "white")


def make_card(parent, title=None, pad=14, section=False):
    """White card with a thin border; returns (outer, body).
    section=True gives the title a highlighted strip (used for 1 · 2 · 3 input steps)."""
    outer = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER,
                     highlightcolor=BORDER)
    if title and section:
        strip = tk.Frame(outer, bg=SECTION_BG, highlightthickness=1,
                         highlightbackground=SECTION_BORDER, highlightcolor=SECTION_BORDER)
        strip.pack(fill="x")
        tk.Frame(strip, bg=ACCENT, width=5).pack(side="left", fill="y")       # accent bar on the left
        num, _, name = title.partition("·")
        if name:
            tk.Label(strip, text=num.strip(), bg=ACCENT, fg="white", font=(FONT, 9, "bold"),
                     width=2).pack(side="left", padx=(10, 8), pady=7)          # number badge
            tk.Label(strip, text=name.strip().upper(), bg=SECTION_BG, fg=ACCENT_DARK,
                     font=(FONT, 10, "bold")).pack(side="left", pady=7)
        else:
            tk.Label(strip, text=title.upper(), bg=SECTION_BG, fg=ACCENT_DARK,
                     font=(FONT, 10, "bold")).pack(side="left", padx=10, pady=7)
        body = tk.Frame(outer, bg=CARD)
        body.pack(fill="both", expand=True, padx=pad, pady=(10, pad))
        return outer, body
    if title:
        tk.Label(outer, text=title.upper(), bg=CARD, fg=MUTED, font=(FONT, 9, "bold")).pack(
            anchor="w", padx=pad, pady=(pad - 2, 6))
    body = tk.Frame(outer, bg=CARD)
    body.pack(fill="both", expand=True, padx=pad, pady=(0 if title else pad, pad))
    return outer, body


class ScrollFrame(tk.Frame):
    """Vertically scrolling container (keeps the side panel usable on small screens)."""

    def __init__(self, parent, width):
        super().__init__(parent, bg=BG)
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, width=width)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=BG)
        self.inner.bind("<Configure>",
                        lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.vsb.pack(side="right", fill="y")
        self.inner.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.inner.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))

    def _wheel(self, event):
        self.canvas.yview_scroll(int(-event.delta / 120), "units")


class NumberInput:
    """Number box (type any value) + slider + quick-pick buttons, all kept in sync."""

    def __init__(self, parent, var, lo, hi, step, py_fmt, tk_fmt, unit, chips):
        self.var, self.lo, self.hi, self.step, self.py_fmt = var, lo, hi, step, py_fmt
        self._busy = False

        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x")
        opts = dict(textvariable=var, from_=lo, to=hi, increment=step, width=9, font=(FONT, 12))
        if tk_fmt:
            opts["format"] = tk_fmt
        self.spin = ttk.Spinbox(row, **opts)
        self.spin.pack(side="left")
        tk.Label(row, text=unit, bg=CARD, fg=MUTED, font=(FONT, 11)).pack(side="left", padx=(8, 0))
        tk.Label(row, text="{0} - {1}".format(py_fmt % lo, py_fmt % hi) + " " + unit, bg=CARD, fg=MUTED,
                 font=(FONT, 9)).pack(side="right")

        self.scale = ttk.Scale(parent, from_=lo, to=hi, orient="horizontal", command=self._from_scale)
        self.scale.pack(fill="x", pady=(10, 6))

        chip_row = tk.Frame(parent, bg=CARD)
        chip_row.pack(fill="x")
        self.chips = []
        per_row = 6
        for i, c in enumerate(chips):
            b = ttk.Button(chip_row, text=c, style="Chip.TButton", width=5,
                           command=lambda c=c: self.var.set(c))
            b.grid(row=i // per_row, column=i % per_row, padx=(0, 4), pady=2, sticky="w")
            self.chips.append(b)

        var.trace_add("write", lambda *a: self._from_text())
        self._from_text()

    def _from_scale(self, value):
        if self._busy:
            return
        v = round(round(float(value) / self.step) * self.step, 6)
        self._busy = True
        self.var.set(self.py_fmt % v)
        self._busy = False

    def _from_text(self):
        if self._busy:
            return
        try:
            v = float(self.var.get())
        except ValueError:
            return
        if self.lo <= v <= self.hi:
            self._busy = True
            self.scale.set(v)
            self._busy = False

    def set_enabled(self, enabled):
        flag = ["!disabled"] if enabled else ["disabled"]
        self.spin.state(flag)
        self.scale.state(flag)
        for b in self.chips:
            b.state(flag)


# =====================================================================================
# The application window
# =====================================================================================

class TSAInterface:

    def __init__(self, root, engine):
        self.root = root
        self.eng = engine
        self.models = {}                # model key -> (path, loaded model)
        self.records = {}
        self.run_count = 0

        try:
            self.sf = max(1.0, root.winfo_fpixels("1i") / 96.0)     # screen scale factor
        except Exception:
            self.sf = 1.0
        root.title("Transient Stability Assessment - IEEE 39-bus - DBN")
        root.configure(bg=BG)
        try:
            root.state("zoomed")                    # maximised on Windows
        except Exception:
            root.geometry("1450x900")
        root.minsize(1100, 700)

        setup_styles(root)
        self._build_variables()
        self._build_layout()
        self._load_settings()
        self.on_model_change()
        self.on_event_change()
        self.on_load_change()
        self.on_duration_change()
        root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ------------------------------------------------------------------ variables
    def _build_variables(self):
        e = self.eng
        self.v_load = tk.StringVar(value="100")
        self.v_event = tk.StringVar(value=e.FAULT_TYPES[0])
        self.v_target = tk.StringVar(value="16")
        self.v_duration = tk.StringVar(value="0.10")
        self.v_end = tk.StringVar(value="10")
        self.v_raw = tk.StringVar(value=e.RAW_FILE)
        self.v_dyr = tk.StringVar(value=e.DYR_FILE)
        self.v_model = tk.StringVar(value=e.MODEL_PATH)
        self.v_model_angles = tk.StringVar(value=e.ANGLE_MODEL_PATH)
        self.v_model_kind = tk.StringVar(value=MODEL_CHOICES["cluster"][0])
        self.v_outdir = tk.StringVar(value=e.OUTPUT_FOLDER)
        self.v_status = tk.StringVar(value="Ready - choose a case and press Run.")

    # ------------------------------------------------------------------ layout
    def _build_layout(self):
        e = self.eng
        root = self.root

        # ---------------- header
        header = tk.Frame(root, bg=HEADER)
        header.pack(side="top", fill="x")
        tk.Label(header, text="Transient Stability Assessment", font=(FONT, 16, "bold"),
                 fg="white", bg=HEADER).pack(side="left", padx=(20, 10), pady=12)
        tk.Label(header, text="IEEE 39-bus  ·  PSS®E simulation  ·  Deep Belief Network",
                 font=(FONT, 10), fg="#94a3b8", bg=HEADER).pack(side="left", pady=12)
        self.lbl_model = tk.Label(header, text="  model not loaded  ", font=(FONT, 9, "bold"),
                                  fg="#cbd5e1", bg="#1e293b", padx=8, pady=3)
        self.lbl_model.pack(side="right", padx=20)

        # ---------------- status bar
        status = tk.Frame(root, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        status.pack(side="bottom", fill="x")
        tk.Label(status, textvariable=self.v_status, anchor="w", bg=CARD, fg=MUTED,
                 font=(FONT, 9), padx=14, pady=4).pack(fill="x")

        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True, padx=14, pady=14)

        # ---------------- left: inputs (scrollable) + Run button pinned underneath (always visible)
        left_col = tk.Frame(body, bg=BG)
        left_col.pack(side="left", fill="y")

        run_bar = tk.Frame(left_col, bg=BG)
        run_bar.pack(side="bottom", fill="x")                  # packed first, so it is never pushed off
        tk.Frame(run_bar, bg=BORDER, height=1).pack(fill="x", pady=(0, 8))
        self.btn_run = ttk.Button(run_bar, text="▶   Run simulation & predict", style="Accent.TButton",
                                  command=self.on_run)
        self.btn_run.pack(fill="x")

        side = ScrollFrame(left_col, width=int(370 * self.sf))
        side.pack(side="top", fill="both", expand=True, pady=(0, 8))
        left = side.inner

        c, b = make_card(left, "DBN model")
        c.pack(fill="x", pady=(0, 10), padx=(0, 6))
        self.cb_model = ttk.Combobox(b, textvariable=self.v_model_kind, state="readonly",
                                     values=[v[0] for v in MODEL_CHOICES.values()], font=(FONT, 10))
        self.cb_model.pack(fill="x")
        self.cb_model.bind("<<ComboboxSelected>>", lambda ev: self.on_model_change())
        self.lbl_model_note = tk.Label(b, text="", bg=CARD, fg=MUTED, font=(FONT, 9),
                                       wraplength=int(320 * self.sf), justify="left")
        self.lbl_model_note.pack(anchor="w", pady=(6, 0))

        c, b = make_card(left, "1 · Operating point", section=True)
        c.pack(fill="x", pady=(0, 10), padx=(0, 6))
        tk.Label(b, text="Load level", bg=CARD, fg=TEXT, font=(FONT, 10, "bold")).pack(anchor="w")
        self.in_load = NumberInput(b, self.v_load, e.LOAD_MIN, e.LOAD_MAX, 0.5, "%g", "", "%",
                                   [str(p) for p in e.percentages])
        tk.Label(b, text="Quick picks = load levels used in training", bg=CARD, fg=MUTED,
                 font=(FONT, 8)).pack(anchor="w", pady=(4, 0))
        self.lbl_load_note = tk.Label(b, text="", bg=CARD, fg=AMBER, font=(FONT, 9),
                                      wraplength=int(320 * self.sf), justify="left")
        self.lbl_load_note.pack(anchor="w")
        self.v_load.trace_add("write", lambda *a: self.on_load_change())

        c, b = make_card(left, "2 · Disturbance", section=True)
        c.pack(fill="x", pady=(0, 10), padx=(0, 6))
        grid = tk.Frame(b, bg=CARD)
        grid.pack(fill="x")
        tk.Label(grid, text="Event", bg=CARD, font=(FONT, 10, "bold")).grid(row=0, column=0, sticky="w")
        self.cb_event = ttk.Combobox(grid, textvariable=self.v_event, state="readonly", width=28,
                                     values=list(e.FAULT_TYPES), font=(FONT, 10))
        self.cb_event.grid(row=1, column=0, columnspan=2, sticky="we", pady=(2, 8))
        self.cb_event.bind("<<ComboboxSelected>>", lambda ev: self.on_event_change())
        self.lbl_target = tk.Label(grid, text="Bus", bg=CARD, font=(FONT, 10, "bold"))
        self.lbl_target.grid(row=2, column=0, sticky="w")
        self.cb_target = ttk.Combobox(grid, textvariable=self.v_target, state="readonly", width=12,
                                      font=(FONT, 10))
        self.cb_target.grid(row=3, column=0, sticky="w", pady=(2, 10))
        grid.columnconfigure(0, weight=1)

        tk.Label(b, text="Fault duration", bg=CARD, font=(FONT, 10, "bold")).pack(anchor="w")
        self.in_dur = NumberInput(b, self.v_duration, DUR_MIN, DUR_MAX, 0.01, "%.2f", "%.2f", "s",
                                  ["0.1", "0.2", "0.3", "0.5"])
        tk.Label(b, text="Quick picks = fault durations used in training", bg=CARD, fg=MUTED,
                 font=(FONT, 8)).pack(anchor="w", pady=(4, 0))
        self.lbl_dur_note = tk.Label(b, text="", bg=CARD, fg=AMBER, font=(FONT, 9),
                                     wraplength=int(320 * self.sf), justify="left")
        self.lbl_dur_note.pack(anchor="w")
        self.v_duration.trace_add("write", lambda *a: self.on_duration_change())

        c, b = make_card(left, "3 · Simulation", section=True)
        c.pack(fill="x", pady=(0, 10), padx=(0, 6))
        row = tk.Frame(b, bg=CARD)
        row.pack(fill="x")
        tk.Label(row, text="Simulation time", bg=CARD, font=(FONT, 10, "bold")).pack(side="left")
        tk.Label(row, text="s", bg=CARD, fg=MUTED).pack(side="right", padx=(6, 0))
        ttk.Spinbox(row, textvariable=self.v_end, from_=END_MIN, to=END_MAX, increment=1, width=6,
                    font=(FONT, 11)).pack(side="right")
        self.lbl_sim_note = tk.Label(b, text="", bg=CARD, fg=MUTED, font=(FONT, 9), justify="left")
        self.lbl_sim_note.pack(anchor="w", pady=(6, 0))      # text set in on_model_change()

        ttk.Button(left, text="Open output folder", style="Ghost.TButton",
                   command=self.open_output_folder).pack(fill="x", padx=(0, 6), pady=(2, 0))

        c, b = make_card(left, "Files")
        c.pack(fill="x", pady=(12, 4), padx=(0, 6))
        self._file_row(b, 0, "RAW case", self.v_raw, [("RAW files", "*.raw"), ("All files", "*.*")])
        self._file_row(b, 1, "DYR data", self.v_dyr, [("DYR files", "*.dyr"), ("All files", "*.*")])
        self._file_row(b, 2, "DBN 27 feat.", self.v_model, [("Model", "*.npz *.pkl"), ("All files", "*.*")])
        self._file_row(b, 3, "DBN angles", self.v_model_angles,
                       [("Model", "*.npz *.pkl"), ("All files", "*.*")])
        self._file_row(b, 4, "Output", self.v_outdir, None)
        b.columnconfigure(1, weight=1)

        # ---------------- right side
        right = tk.Frame(body, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=(8, 0))

        cards = tk.Frame(right, bg=BG)
        cards.pack(fill="x")
        cards.columnconfigure(0, weight=4, uniform="c")
        cards.columnconfigure(1, weight=5, uniform="c")
        cards.columnconfigure(2, weight=4, uniform="c")

        # prediction card (colour changes with the result)
        self.card_pred = tk.Frame(cards, bg=NEUTRAL, padx=18, pady=14)
        self.card_pred.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.lbl_pred_title = tk.Label(self.card_pred, text="DBN PREDICTION", font=(FONT, 9, "bold"),
                                       fg=MUTED, bg=NEUTRAL)
        self.lbl_pred_title.pack(anchor="w")
        self.lbl_pred = tk.Label(self.card_pred, text="—", font=(FONT, 30, "bold"), fg=TEXT, bg=NEUTRAL)
        self.lbl_pred.pack(anchor="w", pady=(2, 2))
        self.lbl_prob = tk.Label(self.card_pred, text="Run a case to see the prediction",
                                 font=(FONT, 10), fg=MUTED, bg=NEUTRAL)
        self.lbl_prob.pack(anchor="w")
        self.bar = tk.Canvas(self.card_pred, height=8, bg=NEUTRAL, highlightthickness=0)
        self.bar.pack(fill="x", pady=(10, 0))

        # simulated outcome card
        c, b = make_card(cards, "Simulated outcome  (whole run, 360° rule)")
        c.grid(row=0, column=1, sticky="nsew", padx=8)
        self.lbl_true = tk.Label(b, text="—", font=(FONT, 22, "bold"), fg=TEXT, bg=CARD)
        self.lbl_true.pack(anchor="w")
        self.lbl_spread = tk.Label(b, text="", font=(FONT, 10), fg=MUTED, bg=CARD)
        self.lbl_spread.pack(anchor="w")
        self.lbl_check = tk.Label(b, text="", font=(FONT, 10, "bold"), bg=CARD, padx=8, pady=2)
        self.lbl_check.pack(anchor="w", pady=(6, 4))
        self.lbl_warning = tk.Label(b, text="", font=(FONT, 9), fg=MUTED, bg=CARD, justify="left",
                                    wraplength=int(380 * self.sf))
        self.lbl_warning.pack(anchor="w")

        # timing card
        c, b = make_card(cards, "Timing")
        c.grid(row=0, column=2, sticky="nsew", padx=(8, 0))
        self.time_labels = {}
        rows = [("sim", "PSS®E simulation"), ("read", "Read .out file"), ("feat", "27 features"),
                ("pred", "DBN prediction"), ("total", "Processing + prediction")]
        for i, (key, text) in enumerate(rows):
            bold = key == "total"
            if bold:
                tk.Frame(b, bg=BORDER, height=1).grid(row=2 * i, column=0, columnspan=2, sticky="we", pady=4)
            name_lbl = tk.Label(b, text=text, bg=CARD, fg=TEXT if bold else MUTED,
                                font=(FONT, 10, "bold" if bold else "normal"))
            name_lbl.grid(row=2 * i + 1, column=0, sticky="w")
            if key == "feat":
                self.lbl_feat_row = name_lbl        # "27 features" / "Rotor angles"
            lbl = tk.Label(b, text="—", bg=CARD, fg=TEXT, font=(MONO, 10, "bold" if bold else "normal"))
            lbl.grid(row=2 * i + 1, column=1, sticky="e")
            self.time_labels[key] = lbl
        b.columnconfigure(1, weight=1)

        # plot card
        c, b = make_card(right, "Rotor angles", pad=10)
        c.pack(fill="both", expand=True, pady=10)
        self.fig = Figure(figsize=(9, 4.2), dpi=int(96 * self.sf), facecolor=CARD)
        self.canvas = FigureCanvasTkAgg(self.fig, master=b)
        try:
            toolbar = NavigationToolbar2Tk(self.canvas, b, pack_toolbar=False)
        except TypeError:
            toolbar = NavigationToolbar2Tk(self.canvas, b)
        try:
            toolbar.configure(background=CARD)
            for w in toolbar.winfo_children():
                try:
                    w.configure(background=CARD)
                except Exception:
                    pass
        except Exception:
            pass
        toolbar.update()
        toolbar.pack(side="bottom", fill="x")
        self.canvas.get_tk_widget().pack(side="top", fill="both", expand=True)
        self._empty_plot()

        # history + messages
        nb = ttk.Notebook(right, height=int(165 * self.sf))
        nb.pack(fill="x")
        f_hist = tk.Frame(nb, bg=CARD)
        f_msg = tk.Frame(nb, bg=CARD)
        nb.add(f_hist, text="History")
        nb.add(f_msg, text="Messages")

        cols = ("n", "case", "load", "event", "loc", "dur", "model", "pred", "pst", "true", "ok")
        heads = ("#", "OUT file", "Load %", "Event", "Location", "Duration (s)", "Model",
                 "Prediction", "P(stable)", "Simulated", "Result")
        widths = (40, 300, 65, 170, 75, 90, 95, 95, 80, 95, 85)
        self.tree = ttk.Treeview(f_hist, columns=cols, show="headings", height=5)
        for col, head, w in zip(cols, heads, widths):
            self.tree.heading(col, text=head)
            self.tree.column(col, width=int(w * self.sf), anchor="w" if col in ("case", "event") else "center")
        sb = ttk.Scrollbar(f_hist, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.tag_configure("correct", foreground=GREEN)
        self.tree.tag_configure("wrong", foreground=RED, background=RED_SOFT)
        self.tree.bind("<<TreeviewSelect>>", self.on_history_select)

        self.txt = tk.Text(f_msg, height=7, wrap="word", font=(MONO, 9), bg=CARD, fg=TEXT,
                           relief="flat", padx=8, pady=6)
        sb2 = ttk.Scrollbar(f_msg, orient="vertical", command=self.txt.yview)
        self.txt.configure(yscrollcommand=sb2.set)
        self.txt.pack(side="left", fill="both", expand=True)
        sb2.pack(side="right", fill="y")

    def _file_row(self, parent, row, label, var, filetypes):
        tk.Label(parent, text=label, bg=CARD, fg=MUTED, font=(FONT, 9)).grid(row=row, column=0, sticky="w")
        ttk.Entry(parent, textvariable=var, width=22, font=(FONT, 9)).grid(
            row=row, column=1, sticky="we", padx=6, pady=2)

        def browse():
            if filetypes is None:
                path = filedialog.askdirectory(title=label, initialdir=var.get() or HERE)
            else:
                path = filedialog.askopenfilename(title=label, filetypes=filetypes,
                                                  initialdir=os.path.dirname(var.get()) or HERE)
            if path:
                var.set(os.path.normpath(path))

        ttk.Button(parent, text="…", width=3, style="Chip.TButton", command=browse).grid(row=row, column=2)

    # ------------------------------------------------------------------ input handling
    def model_key(self):
        for key, (name, _) in MODEL_CHOICES.items():
            if name == self.v_model_kind.get():
                return key
        return "cluster"

    def model_cycle(self):
        return self.eng.MODEL_CYCLES[self.model_key()]

    def model_path_var(self):
        return self.v_model_angles if self.model_key() == "angles" else self.v_model

    def on_model_change(self):
        e = self.eng
        key = self.model_key()
        cyc = self.model_cycle()
        if key == "angles":
            note = ("Input: rotor angles of the 10 generators (Gen 31 is the reference, so 9 are "
                    "used), taken {0} cycles ({1:.2f} s) after the fault is cleared.")
        else:
            note = ("Input: 27 trajectory-cluster features of the rotor angles, taken {0} cycles "
                    "({1:.2f} s) after the fault is cleared.")
        self.lbl_model_note.configure(text=note.format(cyc, cyc / e.FREQUENCY))
        self.lbl_sim_note.configure(text="Use 10 s to match the window of the training labels.\n"
                                         "Prediction is made {0} cycles ({1:.2f} s) after the fault "
                                         "is cleared.".format(cyc, cyc / e.FREQUENCY))
        self.lbl_feat_row.configure(text=MODEL_CHOICES[key][1])
        loaded = self.models.get(key)
        if loaded and loaded[0] == self.model_path_var().get() and loaded[1] is not None:
            self.lbl_model.configure(text="  ●  model loaded: {0}  ".format(os.path.basename(loaded[0])),
                                     fg="#bbf7d0", bg="#14532d")
        else:
            self.lbl_model.configure(text="  model not loaded  ", fg="#cbd5e1", bg="#1e293b")

    def event_index(self):
        return list(self.eng.FAULT_TYPES).index(self.v_event.get())

    def on_event_change(self):
        e = self.eng
        k = self.event_index()
        if k in (0, 1):
            label, values = "Bus", [str(b) for b in e.fault_buses]
        elif k in (2, 3):
            label, values = "Line (from - to)", ["{0}-{1}".format(a, b) for a, b in e.lines]
        elif k == 4:
            label, values = "Generator bus", [str(g) for g in e.gen_no]
        else:
            label, values = "Load bus", [str(b) for b in e.loadBuses]
        self.lbl_target.configure(text=label)
        self.cb_target.configure(values=values)
        if self.v_target.get() not in values:
            self.v_target.set(values[0])
        self.in_dur.set_enabled(k <= 3)
        self.on_duration_change()

    def on_load_change(self):
        e = self.eng
        try:
            p = float(self.v_load.get())
        except ValueError:
            self.lbl_load_note.configure(text="Enter a number.", fg=RED)
            return
        if not e.LOAD_MIN <= p <= e.LOAD_MAX:
            self.lbl_load_note.configure(text="Must be between {0} and {1} %.".format(
                e.fmt_pct(e.LOAD_MIN), e.fmt_pct(e.LOAD_MAX)), fg=RED)
        elif p < min(e.percentages) or p > max(e.percentages):
            self.lbl_load_note.configure(text="Outside the training range ({0}-{1} %): the prediction is "
                                              "an extrapolation.".format(min(e.percentages),
                                                                         max(e.percentages)), fg=AMBER)
        else:
            self.lbl_load_note.configure(text="")

    def on_duration_change(self):
        if self.event_index() > 3:
            self.lbl_dur_note.configure(text="Not used for generator trips and load disconnections.",
                                        fg=MUTED)
            return
        try:
            d = float(self.v_duration.get())
        except ValueError:
            self.lbl_dur_note.configure(text="Enter a number.", fg=RED)
            return
        trained = self.eng.fault_durations
        if not DUR_MIN <= d <= DUR_MAX:
            self.lbl_dur_note.configure(text="Must be between {0} and {1} s.".format(DUR_MIN, DUR_MAX), fg=RED)
        elif d < min(trained) or d > max(trained):
            self.lbl_dur_note.configure(text="Outside the training durations ({0}-{1} s): the prediction is "
                                             "an extrapolation.".format(min(trained), max(trained)), fg=AMBER)
        else:
            self.lbl_dur_note.configure(text="")

    def read_inputs(self):
        """Check the inputs; returns (percentage, fault_idx, target, duration, end_time)."""
        e = self.eng
        try:
            percentage = float(self.v_load.get())
        except ValueError:
            raise ValueError("Load level must be a number.")
        if not e.LOAD_MIN <= percentage <= e.LOAD_MAX:
            raise ValueError("Load level must be between {0} and {1} %.".format(
                e.fmt_pct(e.LOAD_MIN), e.fmt_pct(e.LOAD_MAX)))
        k = self.event_index()
        t = self.v_target.get().strip()
        if k in (2, 3):
            a, b = t.split("-")
            target = (int(a), int(b))
        else:
            target = int(t)
        duration = None
        if k <= 3:
            try:
                duration = round(float(self.v_duration.get()), 4)
            except ValueError:
                raise ValueError("Fault duration must be a number (seconds).")
            if not DUR_MIN <= duration <= DUR_MAX:
                raise ValueError("Fault duration must be between {0} and {1} s.".format(DUR_MIN, DUR_MAX))
        try:
            end_time = float(self.v_end.get())
        except ValueError:
            raise ValueError("Simulation time must be a number (seconds).")
        clear = e.FAULT_TIME + (duration or 0.0)
        cyc = self.model_cycle()
        needed = clear + cyc / e.FREQUENCY
        if end_time <= needed:
            raise ValueError("Simulation time must be longer than {0:.2f} s (fault cleared at {1:.2f} s "
                             "+ {2} cycles).".format(needed, clear, cyc))
        return percentage, k, target, duration, end_time

    def apply_files(self):
        e = self.eng
        for name, var in (("RAW case", self.v_raw), ("DYR data", self.v_dyr)):
            if not os.path.isfile(var.get()):
                raise ValueError("{0} not found:\n{1}".format(name, var.get()))
        e.RAW_FILE = self.v_raw.get()
        e.DYR_FILE = self.v_dyr.get()
        e.OUTPUT_FOLDER = self.v_outdir.get()
        os.makedirs(e.OUTPUT_FOLDER, exist_ok=True)

    def ensure_model(self):
        key = self.model_key()
        path = self.model_path_var().get()
        cached = self.models.get(key)
        if cached and cached[0] == path and cached[1] is not None:
            return cached[1]
        self.eng.MODEL_PATH = path
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            model = self.eng.load_model()
        if model is not None and model.kind != key:      # file of the other model type chosen
            print("The file chosen for '{0}' contains the '{1}' model - check 'Files'.".format(
                MODEL_CHOICES[key][0], MODEL_CHOICES[model.kind][0]), file=buf)
            model = None
        self.log(buf.getvalue())
        self.models[key] = (path, model)
        if model is None:
            self.lbl_model.configure(text="  model not loaded  ", fg="#fecaca", bg="#450a0a")
            messagebox.showwarning("Model", "The DBN model could not be loaded, so only the simulation "
                                            "will run.\n\nCheck the DBN model file under 'Files'.\n\n"
                                   + buf.getvalue().strip())
        else:
            self.lbl_model.configure(text="  ●  model loaded: {0}  ".format(os.path.basename(path)),
                                     fg="#bbf7d0", bg="#14532d")
        return model

    # ------------------------------------------------------------------ run
    def on_run(self):
        e = self.eng
        try:
            percentage, k, target, duration, end_time = self.read_inputs()
            self.apply_files()
        except ValueError as err:
            messagebox.showerror("Check the inputs", str(err))
            return

        model = self.ensure_model()
        out_file = e.build_file_name(k, target, duration, percentage)

        self.btn_run.configure(state="disabled", text="Simulating…")
        self.root.configure(cursor="watch")
        self.set_status("Running PSS®E simulation: {0} …".format(os.path.basename(out_file)))
        self.root.update()

        buf = io.StringIO()
        result = None
        try:
            with contextlib.redirect_stdout(buf):
                ready = e.prepare_case(percentage)
                if ready is None:
                    raise RuntimeError("PSS®E could not open the case - see Messages "
                                       "(licence or RAW file problem).")
                if not ready:
                    raise RuntimeError("The power flow did not converge at {0} % load.".format(
                        e.fmt_pct(percentage)))
                t0 = time.perf_counter()
                e.run_simulation(k, target, duration, end_time, out_file)
                sim_s = time.perf_counter() - t0
                pred = None
                if model is not None:
                    pred = e.predict_case(model, out_file, duration if duration is not None else 0.0)
                    if e.LOG_CSV:
                        e.log_prediction(out_file, percentage, k, target, duration, pred, sim_s)
            result = {"out_file": out_file, "percentage": percentage, "event": k, "target": target,
                      "duration": duration, "end_time": end_time, "sim_s": sim_s, "pred": pred,
                      "model_key": self.model_key()}
        except Exception as err:
            self.log(buf.getvalue())
            self.set_status("Stopped: {0}".format(err))
            messagebox.showerror("Simulation stopped", str(err))
        finally:
            self.btn_run.configure(state="normal", text="▶   Run simulation & predict")
            self.root.configure(cursor="")

        if result is None:
            return
        self.log(buf.getvalue())
        self.show_result(result)
        self.add_history(result)
        self.set_status("Done: {0}   ·   simulation {1:.2f} s".format(os.path.basename(out_file),
                                                                      result["sim_s"]))

    # ------------------------------------------------------------------ showing results
    def show_result(self, r):
        p = r["pred"]
        if p is None:
            self._set_pred_card("NO MODEL", NEUTRAL, TEXT, "Prediction switched off", None)
        else:
            colour = GREEN if p["label"] == 1 else RED
            self._set_pred_card(p["label_name"], colour, "white",
                                "P(stable) = {0:.3f}      P(unstable) = {1:.3f}".format(
                                    p["p_stable"], p["p_unstable"]), p["p_stable"])

        truth = self.true_outcome(r, p)
        if truth is not None:
            true_label, spread, t360 = truth
            self.lbl_true.configure(text="STABLE" if true_label == 1 else "UNSTABLE",
                                    fg=GREEN if true_label == 1 else RED)
            self.lbl_spread.configure(text="Largest angle separation = {0:,.1f}°".format(spread))

        if p is not None:
            ok = p["true_label"] == p["label"]
            self.lbl_check.configure(text="✓  Correct prediction" if ok else "✗  Wrong prediction",
                                     fg=GREEN if ok else RED, bg=GREEN_SOFT if ok else RED_SOFT)
            msg = "Prediction made at t = {0:.3f} s ({1} cycles after clearing).".format(
                p["actual_time"], p["cycle"])
            if p["time_360"] is not None:
                lead = p["time_360"] - p["actual_time"]
                if lead > 0:
                    msg += "\nLoss of synchronism (360°) at t = {0:.3f} s  →  warning {1:.3f} s in " \
                           "advance.".format(p["time_360"], lead)
                else:
                    msg += "\nGenerators had already passed 360° at t = {0:.3f} s, before the " \
                           "prediction instant (no advance warning).".format(p["time_360"])
            self.lbl_warning.configure(text=msg)
            times = {"sim": r["sim_s"], "read": p["t_read"], "feat": p["t_feat"], "pred": p["t_inf"],
                     "total": p["t_read"] + p["t_feat"] + p["t_inf"]}
        else:
            self.lbl_check.configure(text="", bg=CARD)
            self.lbl_warning.configure(text="")
            times = {"sim": r["sim_s"]}
        mkey = r.get("model_key", "cluster")
        self.lbl_pred_title.configure(text="DBN PREDICTION  ·  " + MODEL_CHOICES[mkey][1].upper())
        self.lbl_feat_row.configure(text=MODEL_CHOICES[mkey][1])
        for key, lbl in self.time_labels.items():
            v = times.get(key)
            lbl.configure(text="—" if v is None else
                          ("{0:.3f} s".format(v) if v >= 0.01 else "{0:.3f} ms".format(v * 1000)))
        self.draw_plot(r)

    def _set_pred_card(self, text, bg, fg, prob_text, p_stable):
        self.card_pred.configure(bg=bg)
        for w in (self.lbl_pred_title, self.lbl_pred, self.lbl_prob):
            w.configure(bg=bg, fg=fg)
        self.lbl_pred.configure(text=text)
        self.lbl_prob.configure(text=prob_text)
        self.bar.configure(bg=bg)
        self.bar.delete("all")
        if p_stable is not None:                      # bar: green part = P(stable), red part = P(unstable)
            try:
                self.bar.update_idletasks()
                w = max(int(self.bar.winfo_width()), 200)
            except Exception:
                w = 300
            split = int(w * p_stable)
            self.bar.create_rectangle(0, 0, split, 8, fill="#bbf7d0", outline="")
            self.bar.create_rectangle(split, 0, w, 8, fill="#fecaca", outline="")

    def read_channels(self, out_file):
        import dyntools
        try:
            chnf = dyntools.CHNF(out_file, outvrsn=0)
        except TypeError:
            chnf = dyntools.CHNF(out_file)
        _, chanid, chandata = chnf.get_data()
        chans = self.eng.unique_channels(chanid, "ANGL") or list(range(1, 11))
        return chanid, chandata, chans

    def true_outcome(self, r, p):
        if p is not None:
            return p["true_label"], p["max_spread"], p["time_360"]
        try:
            _, chandata, chans = self.read_channels(r["out_file"])
            t = chandata["time"]
            spread = max(max(chandata[c][i] for c in chans) - min(chandata[c][i] for c in chans)
                         for i in range(len(t)))
            return (0 if spread > self.eng.ANGLE_LIMIT else 1), spread, None
        except Exception as err:
            self.log("Could not read {0}: {1}\n".format(r["out_file"], err))
            return None

    def _style_axes(self, ax):
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color("#cbd5e1")
        ax.tick_params(colors=MUTED, labelsize=9)
        ax.grid(color="#e2e8f0", lw=0.8)
        ax.set_axisbelow(True)

    def _empty_plot(self):
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        ax.axis("off")
        ax.text(0.5, 0.5, "Run a simulation to see the rotor angles here",
                ha="center", va="center", color="#94a3b8", fontsize=12, transform=ax.transAxes)
        self.canvas.draw()

    def draw_plot(self, r):
        try:
            chanid, chandata, chans = self.read_channels(r["out_file"])
        except Exception as err:
            self.log("Could not plot {0}: {1}\n".format(r["out_file"], err))
            return
        e = self.eng
        t = chandata["time"]
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        self._style_axes(ax)
        for ch in chans:
            name = " ".join(str(chanid.get(ch, ch)).split("[")[0].split()).replace("ANGL", "Gen")
            ax.plot(t, chandata[ch], lw=1.4, label=name)
        ax.axvline(e.FAULT_TIME, color=RED, ls="--", lw=1, label="event")
        if r["duration"] is not None:
            ax.axvline(e.FAULT_TIME + r["duration"], color=GREEN, ls="--", lw=1, label="fault cleared")
        if r["pred"] is not None:
            ax.axvline(r["pred"]["actual_time"], color=ACCENT, ls=":", lw=1.6, label="prediction made")
        spread = max(max(chandata[c][i] for c in chans) - min(chandata[c][i] for c in chans)
                     for i in range(len(t)))
        verdict = "UNSTABLE" if spread > e.ANGLE_LIMIT else "STABLE"
        ax.set_title(os.path.basename(r["out_file"]), loc="left", fontsize=11, color=TEXT, fontweight="bold")
        ax.set_title("Largest separation {0:,.1f}°  ·  {1}".format(spread, verdict), loc="right",
                     fontsize=10, color=RED if verdict == "UNSTABLE" else GREEN)
        ax.set_xlabel("Time (s)", color=MUTED, fontsize=10)
        ax.set_ylabel("Rotor angle (°, relative to Gen 31)", color=MUTED, fontsize=10)
        leg = ax.legend(fontsize=8.5, loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0.0,
                        frameon=False)
        for txt in leg.get_texts():
            txt.set_color(TEXT)
        self.fig.subplots_adjust(left=0.07, right=0.83, top=0.90, bottom=0.12)
        self.canvas.draw()

    def add_history(self, r):
        self.run_count += 1
        p = r["pred"]
        e = self.eng
        loc = "{0}-{1}".format(*r["target"]) if isinstance(r["target"], tuple) else str(r["target"])
        dur = "—" if r["duration"] is None else "{0:g}".format(r["duration"])
        mname = MODEL_CHOICES[r.get("model_key", "cluster")][1]
        if p is not None:
            ok = p["true_label"] == p["label"]
            values = (self.run_count, os.path.basename(r["out_file"]), e.fmt_pct(r["percentage"]),
                      EVENT_SHORT[r["event"]], loc, dur, mname, p["label_name"],
                      "{0:.3f}".format(p["p_stable"]),
                      "STABLE" if p["true_label"] == 1 else "UNSTABLE", "✓ Correct" if ok else "✗ Wrong")
            tags = ("correct" if ok else "wrong",)
        else:
            values = (self.run_count, os.path.basename(r["out_file"]), e.fmt_pct(r["percentage"]),
                      EVENT_SHORT[r["event"]], loc, dur, mname, "—", "—", "—", "—")
            tags = ()
        item = self.tree.insert("", 0, values=values, tags=tags)
        self.records[item] = r

    def on_history_select(self, event=None):
        sel = self.tree.selection()
        if sel and sel[0] in self.records:
            self.show_result(self.records[sel[0]])

    # ------------------------------------------------------------------ helpers
    def log(self, text):
        if not text:
            return
        self.txt.insert("end", text if text.endswith("\n") else text + "\n")
        self.txt.see("end")

    def set_status(self, text):
        self.v_status.set(text)

    def open_output_folder(self):
        folder = self.v_outdir.get()
        os.makedirs(folder, exist_ok=True)
        try:
            os.startfile(folder)                # Windows
        except AttributeError:
            messagebox.showinfo("Output folder", folder)

    def _load_settings(self):
        try:
            with open(SETTINGS_FILE) as f:
                s = json.load(f)
        except Exception:
            return
        for key, var in (("raw", self.v_raw), ("dyr", self.v_dyr), ("model", self.v_model),
                         ("model_angles", self.v_model_angles),
                         ("outdir", self.v_outdir), ("end", self.v_end)):
            if s.get(key):
                var.set(s[key])
        if s.get("model_kind") in MODEL_CHOICES:
            self.v_model_kind.set(MODEL_CHOICES[s["model_kind"]][0])

    def on_close(self):
        try:
            with open(SETTINGS_FILE, "w") as f:
                json.dump({"raw": self.v_raw.get(), "dyr": self.v_dyr.get(), "model": self.v_model.get(),
                           "model_angles": self.v_model_angles.get(), "model_kind": self.model_key(),
                           "outdir": self.v_outdir.get(), "end": self.v_end.get()}, f, indent=2)
        except Exception:
            pass
        self.root.destroy()


def main():
    try:                                        # sharp (not blurry) text on Windows high-DPI screens
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    try:
        import Simulate_and_Predict_IEEE39 as engine     # starts PSS(R)E
    except Exception as err:
        root.withdraw()
        messagebox.showerror("Cannot start", "Could not load Simulate_and_Predict_IEEE39.py "
                                             "(keep it in the same folder as this file):\n\n{0}".format(err))
        root.destroy()
        return
    TSAInterface(root, engine)
    root.mainloop()


if __name__ == "__main__":
    main()