#!/usr/bin/env python3
"""
Interactive HR comparison plotter — per-device filter control + file picker.

Each device slot has:
  - A [Browse] button to load any CSV file
  - Independent toggles for Raw + 6 filters (SMA, WMA, EMA, Median, Kalman, Butterworth)

Shared parameter sliders control filter settings across all devices.

Usage:  python3 plot_hr_comparison.py
        python3 plot_hr_comparison.py file1.csv file2.csv file3.csv
"""

import sys
import numpy as np
import pandas as pd
import matplotlib
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.widgets import CheckButtons, Slider, Button
from scipy.signal import butter, filtfilt
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
MAX_SLOTS = 5
SLOT_COLORS = ["#FF2D55", "#00B4D8", "#2DC653", "#FF9500", "#AF52DE"]

# ── Filter defaults (shared, controlled by sliders) ─────────────────
DEFAULTS = {
    "SMA":         {"N": 9},
    "WMA":         {"N": 9},
    "EMA":         {"alpha": 0.20},
    "Median":      {"N": 9},
    "Kalman":      {"Q": 0.1, "R": 5.0},
    "Butterworth": {"order": 2, "cutoff": 0.05},
    "DistGate":    {"max_dist": 50},
}

# ── Filter implementations ───────────────────────────────────────────

def apply_sma(y, N=9):
    kernel = np.ones(N) / N
    return np.convolve(y, kernel, mode="same")

def apply_wma(y, N=9):
    w = np.arange(1, N + 1, dtype=float)
    w /= w.sum()
    return np.convolve(y, w, mode="same")

def apply_ema(y, alpha=0.2):
    out = np.empty_like(y, dtype=float)
    out[0] = y[0]
    for i in range(1, len(y)):
        out[i] = alpha * y[i] + (1.0 - alpha) * out[i - 1]
    return out

def apply_median(y, N=9):
    half = N // 2
    out = np.empty_like(y, dtype=float)
    padded = np.pad(y, half, mode="edge")
    for i in range(len(y)):
        out[i] = np.median(padded[i : i + N])
    return out

def apply_kalman(y, Q=0.1, R=5.0):
    out = np.empty_like(y, dtype=float)
    x_est = float(y[0])
    P = 1.0
    for i in range(len(y)):
        P_pred = P + Q
        K = P_pred / (P_pred + R)
        x_est = x_est + K * (y[i] - x_est)
        P = (1.0 - K) * P_pred
        out[i] = x_est
    return out

def apply_butterworth(y, order=2, cutoff=0.05):
    if len(y) < 15:
        return y.copy()
    cutoff = min(max(cutoff, 0.005), 0.45)
    b, a = butter(order, cutoff)
    return filtfilt(b, a, y)

def apply_distgate(y, distance, max_dist=50):
    """Replace HR where distance > threshold with last known good value."""
    if distance is None or len(distance) == 0:
        return y.copy()
    out = np.empty_like(y, dtype=float)
    last_good = y[0]
    for i in range(len(y)):
        if 0 < distance[i] <= max_dist:
            last_good = y[i]
            out[i] = y[i]
        else:
            out[i] = last_good
    return out

FILTER_NAMES = ["SMA", "WMA", "EMA", "Median", "Kalman", "Butterworth", "DistGate"]
FILTERS = {
    "SMA": apply_sma, "WMA": apply_wma, "EMA": apply_ema,
    "Median": apply_median, "Kalman": apply_kalman, "Butterworth": apply_butterworth,
}
TRACE_NAMES = ["Raw"] + FILTER_NAMES

TRACE_STYLES = {
    "Raw":         {"ls": "-",                "lw": 1.0, "alpha": 0.45},
    "SMA":         {"ls": "--",               "lw": 1.8, "alpha": 0.90},
    "WMA":         {"ls": ":",                "lw": 2.0, "alpha": 0.90},
    "EMA":         {"ls": "-.",               "lw": 2.0, "alpha": 0.90},
    "Median":      {"ls": (0, (5, 3, 1, 3)),  "lw": 1.8, "alpha": 0.90},
    "Kalman":      {"ls": (0, (1, 1)),         "lw": 2.0, "alpha": 0.90},
    "Butterworth": {"ls": (0, (8, 2)),         "lw": 2.0, "alpha": 0.90},
    "DistGate":    {"ls": (0, (3, 1, 1, 1, 1, 1)), "lw": 2.2, "alpha": 0.95},
}

# ── Smart CSV loader ─────────────────────────────────────────────────

TIMESTAMP_FMTS = [
    "%Y-%m-%d %H:%M:%S",
    "%d/%m/%Y %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y/%m/%d %H:%M:%S",
    "%m/%d/%Y %H:%M:%S",
    None,                       # pandas auto-detect (last resort)
]

TIMESTAMP_COLS = ["Timestamp", "timestamp", "Time", "time", "datetime", "date"]
HR_COLS = ["Heart_Rate", "heart_rate", "Heart Rate", "HeartRate", "heartrate", "HR", "hr", "bpm", "BPM"]
DIST_COLS = ["Distance", "distance", "Dist", "dist", "Range", "range", "distance_cm", "Distance_cm"]


def load_csv_auto(path):
    """Load a CSV with auto-detection of separator, timestamp col, HR col, and date format."""
    path = Path(path)

    # Try tab then comma separator
    df = None
    for sep in ["\t", ",", ";"]:
        try:
            candidate = pd.read_csv(path, sep=sep)
            if len(candidate.columns) >= 2:
                df = candidate
                break
        except Exception:
            continue
    if df is None:
        raise ValueError(f"Could not parse {path}")

    df = df.dropna(how="all").copy()

    # Find timestamp column
    ts_col = None
    for c in TIMESTAMP_COLS:
        if c in df.columns:
            ts_col = c
            break
    if ts_col is None:
        # Fallback: first column
        ts_col = df.columns[0]

    # Find HR column
    hr_col = None
    for c in HR_COLS:
        if c in df.columns:
            hr_col = c
            break
    if hr_col is None:
        # Fallback: first numeric column that isn't the timestamp
        for c in df.columns:
            if c != ts_col and pd.api.types.is_numeric_dtype(df[c]):
                hr_col = c
                break
    if hr_col is None:
        raise ValueError(f"No heart rate column found in {path}")

    # Parse timestamps — try each format
    parsed = False
    for fmt in TIMESTAMP_FMTS:
        try:
            df["_ts"] = pd.to_datetime(df[ts_col], format=fmt)
            parsed = True
            break
        except (ValueError, TypeError):
            continue
    if not parsed:
        raise ValueError(f"Could not parse timestamps in column '{ts_col}' of {path}")

    # Find distance column (optional)
    dist_col = None
    for c in DIST_COLS:
        if c in df.columns:
            dist_col = c
            break

    cols = {
        "Timestamp": df["_ts"],
        "Heart_Rate": pd.to_numeric(df[hr_col], errors="coerce"),
    }
    if dist_col is not None:
        cols["Distance"] = pd.to_numeric(df[dist_col], errors="coerce")

    result = pd.DataFrame(cols).dropna(subset=["Timestamp", "Heart_Rate"])

    result = result.sort_values("Timestamp").reset_index(drop=True)
    result = result[result["Heart_Rate"] > 0].reset_index(drop=True)

    if len(result) == 0:
        raise ValueError(f"No valid data rows in {path}")

    return result


def open_file_dialog(initial_dir=None):
    """Open a native file picker and return the selected path (or None)."""
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    path = filedialog.askopenfilename(
        parent=root,
        title="Select HR data file",
        initialdir=str(initial_dir or DATA_DIR),
        filetypes=[
            ("CSV files", "*.csv"),
            ("TSV files", "*.tsv"),
            ("Text files", "*.txt"),
            ("All files", "*.*"),
        ],
    )
    root.destroy()
    return path if path else None


# ── Default files ────────────────────────────────────────────────────

DEFAULT_FILES = [
    DATA_DIR / "apple.csv",
    DATA_DIR / "Seed_with_distance - Sheet1.csv",
    DATA_DIR / "custom.csv",
]


def main():
    # ── Determine initial files from CLI args or defaults ────────
    cli_files = [Path(p) for p in sys.argv[1:] if Path(p).is_file()]
    init_files = cli_files if cli_files else DEFAULT_FILES
    num_slots = max(len(init_files), 3)
    num_slots = min(num_slots, MAX_SLOTS)

    # ── State containers ─────────────────────────────────────────
    slot_data = [None] * num_slots
    slot_name = ["(empty)"] * num_slots
    slot_state = [{t: (t == "Raw") for t in TRACE_NAMES} for _ in range(num_slots)]
    slot_lines = [None] * num_slots
    slot_offset = [0.0] * num_slots    # per-device Y offset (bpm)

    # Load initial files
    for i, fpath in enumerate(init_files[:num_slots]):
        try:
            slot_data[i] = load_csv_auto(fpath)
            slot_name[i] = fpath.stem
        except Exception as e:
            print(f"Warning: could not load {fpath}: {e}")

    # ── Figure layout ────────────────────────────────────────────
    fig = plt.figure(figsize=(19, 10))
    fig.canvas.manager.set_window_title("HR Filter Comparison — HRBR V1.0")
    fig.patch.set_facecolor("#f5f5f5")

    ax = fig.add_axes([0.05, 0.08, 0.52, 0.86])
    ax.set_xlabel("Time", fontsize=10)
    ax.set_ylabel("Heart Rate (bpm)", fontsize=10)
    ax.set_title("Heart Rate — Per-Device Filter Comparison",
                 fontsize=13, fontweight="bold")
    ax.grid(True, alpha=0.25)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    ax.xaxis.set_major_locator(mdates.AutoDateLocator())

    # ── Create line objects for each slot ─────────────────────────
    def create_lines_for_slot(idx):
        color = SLOT_COLORS[idx % len(SLOT_COLORS)]
        slot_lines[idx] = {}
        df = slot_data[idx]
        if df is None:
            init_x, init_y = [], []
        else:
            init_x = mdates.date2num(df["Timestamp"])
            init_y = df["Heart_Rate"].values.astype(float)
        for tname in TRACE_NAMES:
            style = TRACE_STYLES[tname]
            (ln,) = ax.plot(
                init_x, init_y,
                color=color, ls=style["ls"], lw=style["lw"],
                alpha=style["alpha"], visible=False,
                label=f"{slot_name[idx]} ({tname})",
            )
            slot_lines[idx][tname] = ln

    for i in range(num_slots):
        create_lines_for_slot(i)

    # ── Recompute + redraw ───────────────────────────────────────
    def recompute_and_draw():
        for i in range(num_slots):
            df = slot_data[i]
            offset = slot_offset[i]
            for tname in TRACE_NAMES:
                ln = slot_lines[i][tname]
                if df is None or not slot_state[i][tname]:
                    ln.set_xdata([])
                    ln.set_ydata([])
                    ln.set_visible(False)
                    continue
                y = df["Heart_Rate"].values.astype(float)
                ts = mdates.date2num(df["Timestamp"])
                ln.set_xdata(ts)
                if tname == "Raw":
                    ln.set_ydata(y + offset)
                elif tname == "DistGate":
                    if "Distance" in df.columns:
                        dist_arr = df["Distance"].values.astype(float)
                        ln.set_ydata(apply_distgate(y, dist_arr, **DEFAULTS["DistGate"]) + offset)
                    else:
                        ln.set_xdata([])
                        ln.set_ydata([])
                        ln.set_visible(False)
                        continue
                else:
                    ln.set_ydata(FILTERS[tname](y, **DEFAULTS[tname]) + offset)
                lbl = f"{slot_name[i]} ({tname})"
                if offset != 0:
                    lbl += f" [{offset:+.0f}]"
                ln.set_label(lbl)
                ln.set_visible(True)

        # Compute axis limits from visible data only
        vis_xmin, vis_xmax = float("inf"), float("-inf")
        vis_ymin, vis_ymax = float("inf"), float("-inf")
        has_visible = False
        for i in range(num_slots):
            if slot_data[i] is None:
                continue
            for tname in TRACE_NAMES:
                ln = slot_lines[i][tname]
                if not ln.get_visible():
                    continue
                xd = ln.get_xdata()
                yd = ln.get_ydata()
                if len(xd) == 0:
                    continue
                has_visible = True
                vis_xmin = min(vis_xmin, np.min(xd))
                vis_xmax = max(vis_xmax, np.max(xd))
                vis_ymin = min(vis_ymin, np.min(yd))
                vis_ymax = max(vis_ymax, np.max(yd))
        if has_visible:
            xpad = (vis_xmax - vis_xmin) * 0.02 or 0.001
            ypad = (vis_ymax - vis_ymin) * 0.05 or 1.0
            ax.set_xlim(vis_xmin - xpad, vis_xmax + xpad)
            ax.set_ylim(vis_ymin - ypad, vis_ymax + ypad)

        # Legend — only visible
        handles = [slot_lines[i][t]
                   for i in range(num_slots) for t in TRACE_NAMES
                   if slot_lines[i][t].get_visible()]
        if handles:
            ax.legend(handles, [h.get_label() for h in handles],
                      loc="upper left", fontsize=7, ncol=2,
                      framealpha=0.85, handlelength=2.5)
        elif ax.get_legend():
            ax.get_legend().remove()

        fig.canvas.draw_idle()

    # ── Layout constants for right panels ─────────────────────────
    # Each slot: [Browse] row  →  checkboxes  →  offset slider
    #   Browse button:   h = 0.025
    #   Checkboxes:      h = adaptive
    #   Offset slider:   h = 0.02
    #   Gap between slots: 0.015
    browse_h = 0.025
    offset_h = 0.02
    slot_gap = 0.015
    panel_x = 0.59
    panel_w = 0.17
    total_avail = 0.92  # y: 0.04 to 0.96
    chk_h = (total_avail - num_slots * (browse_h + offset_h + slot_gap)) / num_slots

    chk_widgets = [None] * num_slots
    btn_widgets = [None] * num_slots
    offset_sliders = [None] * num_slots
    panel_axes = [None] * num_slots

    def rebuild_slot_panel(idx):
        color = SLOT_COLORS[idx % len(SLOT_COLORS)]
        slot_total = browse_h + chk_h + offset_h + slot_gap
        y_cursor = 0.96 - idx * slot_total

        # ── Browse button (top of slot) ──────────────────────────
        btn_y = y_cursor - browse_h
        if btn_widgets[idx] is None:
            btn_ax = fig.add_axes([panel_x, btn_y, 0.055, browse_h])
            btn_widgets[idx] = Button(btn_ax, "Browse", color="#e0e0e0",
                                      hovercolor="#c0c0c0")
            btn_widgets[idx].label.set_fontsize(7)

        # Device name label (to the right of Browse button)
        display = slot_name[idx]
        if len(display) > 16:
            display = display[:13] + "..."
        # Use a text object at fixed position instead of axes title
        label_x = panel_x + 0.06
        label_y = btn_y + browse_h * 0.5
        # Remove old label if exists
        tag = f"_devlabel_{idx}"
        for txt in fig.texts[:]:
            if getattr(txt, "_tag", None) == tag:
                txt.remove()
        t = fig.text(label_x, label_y, display, fontsize=9, fontweight="bold",
                     color=color, va="center")
        t._tag = tag

        def make_browse_cb(slot_idx):
            def on_browse(event):
                path = open_file_dialog()
                if path is None:
                    return
                try:
                    slot_data[slot_idx] = load_csv_auto(path)
                    slot_name[slot_idx] = Path(path).stem
                    c = SLOT_COLORS[slot_idx % len(SLOT_COLORS)]
                    for tname in TRACE_NAMES:
                        slot_lines[slot_idx][tname].set_color(c)
                    # Update label
                    display = slot_name[slot_idx]
                    if len(display) > 16:
                        display = display[:13] + "..."
                    tag = f"_devlabel_{slot_idx}"
                    for txt in fig.texts[:]:
                        if getattr(txt, "_tag", None) == tag:
                            txt.set_text(display)
                    recompute_and_draw()
                except Exception as e:
                    print(f"Error loading {path}: {e}")
            return on_browse
        btn_widgets[idx].on_clicked(make_browse_cb(idx))

        # ── Checkboxes (middle of slot) ──────────────────────────
        chk_y = btn_y - chk_h
        if panel_axes[idx] is not None:
            panel_axes[idx].clear()
        else:
            panel_axes[idx] = fig.add_axes([panel_x, chk_y, panel_w, chk_h])

        ax_chk = panel_axes[idx]
        initial = [slot_state[idx][t] for t in TRACE_NAMES]
        chk = CheckButtons(ax_chk, TRACE_NAMES, initial)
        for lbl in chk.labels:
            lbl.set_fontsize(7)

        def make_chk_cb(slot_idx):
            def on_toggle(label):
                slot_state[slot_idx][label] = not slot_state[slot_idx][label]
                recompute_and_draw()
            return on_toggle
        chk.on_clicked(make_chk_cb(idx))
        chk_widgets[idx] = chk

        # ── Offset slider (bottom of slot) ───────────────────────
        off_y = chk_y - offset_h - 0.005
        if offset_sliders[idx] is None:
            sa = fig.add_axes([panel_x + 0.04, off_y, panel_w - 0.04, offset_h])
            sl = Slider(sa, "Offset", -30, 30, valinit=0, valstep=1,
                        color=color)
            sl.label.set_fontsize(6.5)
            sl.valtext.set_fontsize(6.5)
            offset_sliders[idx] = sl

        def make_offset_cb(slot_idx):
            def on_offset(val):
                slot_offset[slot_idx] = float(val)
                recompute_and_draw()
            return on_offset
        offset_sliders[idx].on_changed(make_offset_cb(idx))

    for i in range(num_slots):
        rebuild_slot_panel(i)

    # ── Parameter sliders (far right) ────────────────────────────
    slider_x = 0.80
    slider_w = 0.18
    sliders = {}
    slider_defs = [
        ("SMA/WMA/Med N", "N",        3,     31,   9,    1),
        ("EMA \u03b1",    "alpha",    0.01,  0.99, 0.20, None),
        ("Kalman Q",      "Q",        0.001, 5.0,  0.1,  None),
        ("Kalman R",      "R",        0.1,   50.0, 5.0,  None),
        ("Butter cutoff", "cutoff",   0.005, 0.40, 0.05, None),
        ("Dist max (cm)", "max_dist", 10,    200,  50,   1),
    ]

    fig.text(slider_x + slider_w / 2, 0.97, "Filter Parameters",
             ha="center", fontsize=9, fontweight="bold")

    for i, (title, key, vmin, vmax, vinit, vstep) in enumerate(slider_defs):
        y_pos = 0.90 - i * 0.065
        sa = fig.add_axes([slider_x + 0.04, y_pos, slider_w - 0.04, 0.022])
        kw = dict(valinit=vinit)
        if vstep:
            kw["valstep"] = vstep
        sl = Slider(sa, title, vmin, vmax, **kw)
        sl.label.set_fontsize(6.5)
        sl.valtext.set_fontsize(6.5)
        sliders[key] = sl

    def on_slider_change(_):
        n = int(sliders["N"].val)
        DEFAULTS["SMA"]["N"] = n
        DEFAULTS["WMA"]["N"] = n
        DEFAULTS["Median"]["N"] = n if n % 2 == 1 else n + 1
        DEFAULTS["EMA"]["alpha"] = sliders["alpha"].val
        DEFAULTS["Kalman"]["Q"] = sliders["Q"].val
        DEFAULTS["Kalman"]["R"] = sliders["R"].val
        DEFAULTS["Butterworth"]["cutoff"] = sliders["cutoff"].val
        DEFAULTS["DistGate"]["max_dist"] = sliders["max_dist"].val
        recompute_and_draw()

    for sl in sliders.values():
        sl.on_changed(on_slider_change)

    # ── Line-style legend (bottom-right) ─────────────────────────
    legend_y = 0.90 - len(slider_defs) * 0.065 - 0.04
    style_ax = fig.add_axes([slider_x, 0.04, slider_w, legend_y - 0.04])
    style_ax.set_title("Line Styles", fontsize=8, fontweight="bold", pad=4)
    style_ax.set_xlim(0, 1)
    style_ax.set_ylim(0, 1)
    style_ax.axis("off")
    n_traces = len(TRACE_NAMES)
    legend_spacing = min(0.125, 0.88 / max(n_traces, 1))
    for i, tname in enumerate(TRACE_NAMES):
        y = 0.88 - i * legend_spacing
        style = TRACE_STYLES[tname]
        style_ax.plot([0.05, 0.30], [y, y], ls=style["ls"], lw=style["lw"],
                      color="#333", alpha=style["alpha"])
        style_ax.text(0.35, y, tname, fontsize=7.5, va="center")

    # ── Go ────────────────────────────────────────────────────────
    recompute_and_draw()
    plt.show()


if __name__ == "__main__":
    main()
