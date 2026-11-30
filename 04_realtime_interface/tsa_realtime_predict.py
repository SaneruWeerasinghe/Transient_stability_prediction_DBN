#!/usr/bin/env python3
"""
Real-time Transient Stability Assessment (TSA) with the trained DBN model.

    PSS/E .out file  ->  27 cluster features at one cycle  ->  preprocessing
                     ->  DBN (stacked RBM layers + softmax)  ->  STABLE / UNSTABLE

* Feature extraction is copied verbatim from cluster_features_for_singleoutput.py
  (same 10 generator-angle channels, same formulas, same "closest sample" logic).
* Preprocessing and DBN forward pass reproduce the Colab notebook exactly:
      signed_log  ->  MinMaxScaler(clip=True)  ->  sigmoid layers  ->  softmax
* The model can be loaded from
      (a) dbn_tsa_params.npz    - plain arrays, needs only numpy  (recommended)
      (b) dbn_tsa_bundle.pkl    - the notebook bundle, needs scikit-learn + cloudpickle
  In both cases inference itself is pure numpy; no notebook classes are needed.

Command line:
    python tsa_realtime_predict.py --out case.out --fault-duration 0.25
    python tsa_realtime_predict.py --out case.out --fault-duration 0.25 --truth --verbose

From your own code (model is loaded once, then reused for every case):
    from tsa_realtime_predict import TSAModel, predict_out_file
    model = TSAModel("dbn_tsa_params.npz")
    r = predict_out_file(model, r"D:\\cases\\new1.out", fault_duration=0.25)
    print(r["label_name"], r["p_stable"])
"""

import os
import sys
import csv
import math
import time as _time
import argparse

import numpy as np

# =========================================================
# EDIT THESE (or override from the command line)
# =========================================================

OUTFILE          = r"D:\Aca sem 7\Data analytics in power systems\ieee39 bus\Test cases\Out_LineFaultTrip_16-17_0p4s_108pct.out"
FAULT_DURATION   = 0.1      # seconds
FAULT_APPLY_TIME = 1.0       # seconds
CYCLE            = 21        # the model was trained on 33-cycle features -> change accordingly
MODEL_PATH       = r"C:\Users\Saneru\Downloads\dbn_results\dbn_tsa_params.npz"      # or r"dbn_tsa_bundle.pkl"

# PSS/E 36.6 (Python 3.14) locations - same as the feature-extraction script
PSSPY_PATH  = r"C:\Program Files\PTI\PSSE36\36.6\PSSPY314"
PSSBIN_PATH = r"C:\Program Files\PTI\PSSE36\36.6\PSSBIN"

# =========================================================
# FIXED SETTINGS (identical to the feature-extraction script)
# =========================================================

ANGLE_CHANNELS = list(range(1, 11))
ANGLE_LIMIT    = 360.0
FREQUENCY      = 50.0
TRAINED_CYCLE  = 21

feature_names = [
    "F1_Mean", "F2_Dispersion", "F3_Upper_Envelope", "F4_Lower_Envelope",
    "F5_Mid_Range", "F6_Upper_Minus_Mean", "F7_Lower_Minus_Mean",
    "F8_Envelope_Height", "F9_Mean_Minus_MidRange",
    "F10_Gradient_Mean", "F11_Gradient_Dispersion", "F12_Gradient_Upper",
    "F13_Gradient_Lower", "F14_Gradient_MidRange", "F15_Gradient_Envelope_Height",
    "F16_Trajectory_Curvature", "F17_Curvature_Mean", "F18_Curvature_Dispersion",
    "F19_Curvature_Upper", "F20_Curvature_Lower", "F21_Curvature_MidRange",
    "F22_Acceleration_Mean", "F23_Acceleration_Dispersion",
    "F24_Acceleration_Upper", "F25_Acceleration_Lower",
    "F26_Acceleration_MidRange", "F27_Acceleration_Envelope_Height",
]


# =========================================================
# 1) 27 FEATURES AT ONE SAMPLE  (verbatim from the feature script)
# =========================================================

def calculate_27_features(chandata, time, index):

    angles = [chandata[ch][index] for ch in ANGLE_CHANNELS]

    F1 = sum(angles) / len(angles)
    F2 = sum(abs(x - F1) for x in angles) / len(angles)
    F3 = max(angles)
    F4 = min(angles)
    F5 = (F3 + F4) / 2.0
    F6 = F3 - F1
    F7 = F4 - F1
    F8 = F3 - F4
    F9 = F1 - F5

    def cluster(idx):
        v = [chandata[ch][idx] for ch in ANGLE_CHANNELS]
        m = sum(v) / len(v)
        d = sum(abs(x - m) for x in v) / len(v)
        u = max(v); lo = min(v)
        return (m, d, u, lo, (u + lo) / 2.0, u - lo)

    if index == 0:
        pi, ni = index, index + 1
    elif index == len(time) - 1:
        pi, ni = index - 1, index
    else:
        pi, ni = index - 1, index + 1

    mp, dp, up, lp, midp, hp = cluster(pi)
    mn, dn, un, ln, midn, hn = cluster(index)
    mx, dx, ux, lx, midx, hx = cluster(ni)

    if index == 0:
        h = time[ni] - time[index]
    elif index == len(time) - 1:
        h = time[index] - time[pi]
    else:
        h = (time[ni] - time[pi]) / 2.0
    if h == 0:
        h = 1.0

    F10 = (mx - mp) / (2 * h)
    F11 = (dx - dp) / (2 * h)
    F12 = (ux - up) / (2 * h)
    F13 = (lx - lp) / (2 * h)
    F14 = (midx - midp) / (2 * h)
    F15 = (hx - hp) / (2 * h)

    if index == 0 or index == len(time) - 1:
        F16 = F17 = F18 = F19 = F20 = F21 = 0.0
    else:
        s = 0.0
        for ch in ANGLE_CHANNELS:
            s += (chandata[ch][pi] - 2 * chandata[ch][index] + chandata[ch][ni]) ** 2
        F16 = math.sqrt(s) / (h ** 2)
        F17 = abs(mp - 2 * mn + mx) / (h ** 2)
        F18 = abs(dp - 2 * dn + dx) / (h ** 2)
        F19 = abs(up - 2 * un + ux) / (h ** 2)
        F20 = abs(lp - 2 * ln + lx) / (h ** 2)
        F21 = abs(midp - 2 * midn + midx) / (h ** 2)

    if index == 0 or index == len(time) - 1:
        F22 = F23 = F24 = F25 = F26 = F27 = 0.0
    else:
        dtp = time[index] - time[pi]
        dtn = time[ni] - time[index]
        F22 = ((mx - mn) / dtn - (mn - mp) / dtp) / h
        F23 = ((dx - dn) / dtn - (dn - dp) / dtp) / h
        F24 = ((ux - un) / dtn - (un - up) / dtp) / h
        F25 = ((lx - ln) / dtn - (ln - lp) / dtp) / h
        F26 = ((midx - midn) / dtn - (midn - midp) / dtp) / h
        F27 = ((hx - hn) / dtn - (hn - hp) / dtp) / h

    return [F1, F2, F3, F4, F5, F6, F7, F8, F9,
            F10, F11, F12, F13, F14, F15,
            F16, F17, F18, F19, F20, F21,
            F22, F23, F24, F25, F26, F27]


def closest_index(time, target):
    best = 0
    best_d = abs(time[0] - target)
    for i in range(1, len(time)):
        d = abs(time[i] - target)
        if d < best_d:
            best, best_d = i, d
    return best


# =========================================================
# 2) PSS/E .out reader
# =========================================================

def _import_dyntools():
    try:
        import dyntools
        return dyntools
    except ImportError:
        pass
    if os.path.isdir(PSSPY_PATH):
        sys.path.insert(0, PSSPY_PATH)
    if os.path.isdir(PSSBIN_PATH):
        os.environ["PATH"] = PSSBIN_PATH + os.pathsep + os.environ.get("PATH", "")
    try:
        import dyntools
        return dyntools
    except ImportError as e:
        raise ImportError(
            "Cannot import PSS/E 'dyntools'. Check PSSPY_PATH / PSSBIN_PATH at the "
            "top of this file and use the Python version that matches your PSS/E."
        ) from e


def read_out_file(outfile):
    """Return (time, chandata) from a PSS/E .out file."""
    if not os.path.exists(outfile):
        raise FileNotFoundError("OUT file not found:\n" + outfile)
    dyntools = _import_dyntools()
    chnf = dyntools.CHNF(outfile,outvrsn=0)
    _short_title, _chanid, chandata = chnf.get_data()
    del chnf
    t = chandata["time"]
    if len(t) == 0:
        raise RuntimeError("No time-channel data in " + outfile)
    return t, chandata


# =========================================================
# 3) Trained model: preprocessing + DBN forward pass (numpy only)
# =========================================================

def signed_log(x):
    x = np.asarray(x, dtype=float)
    return np.sign(x) * np.log1p(np.abs(x))


def _sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


def _softmax(z):
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


class TSAModel:
    """Loads the trained parameters once; predict_proba/predict are then cheap."""

    def __init__(self, path):
        if not os.path.exists(path):
            raise FileNotFoundError("Model file not found: " + path)
        ext = os.path.splitext(path)[1].lower()
        if ext == ".npz":
            self._load_npz(path)
        elif ext in (".pkl", ".pickle"):
            self._load_bundle(path)
        else:
            raise ValueError("Model file must be .npz or .pkl, got: " + path)
        self.path = path
        if self.features is not None and list(self.features) != feature_names:
            raise ValueError(
                "Feature names/order stored in the model differ from this script's "
                "feature_names - the model would receive scrambled inputs.")

    # ---- loaders -------------------------------------------------------
    def _load_npz(self, path):
        d = np.load(path, allow_pickle=False)
        self.use_signed_log = bool(d["signed_log"])
        self.scale = d["scaler_scale"].astype(float)
        self.min = d["scaler_min"].astype(float)
        self.fr = tuple(float(v) for v in d["feature_range"])
        n = int(d["n_layers"])
        self.Ws = [d[f"W{i}"].astype(float) for i in range(n)]
        self.bs = [d[f"b{i}"].astype(float) for i in range(n)]
        self.classes = d["classes"]
        self.features = [str(s) for s in d["features"]] if "features" in d.files else None

    def _load_bundle(self, path):
        import pickle
        try:
            import cloudpickle  # noqa: F401  (needed to rebuild the notebook classes)
            import sklearn      # noqa: F401
        except ImportError as e:
            raise ImportError(
                "Loading the .pkl bundle needs scikit-learn and cloudpickle "
                "(use the same versions as in requirements_used.txt). "
                "Alternatively export dbn_tsa_params.npz and load that instead.") from e
        with open(path, "rb") as f:
            bundle = pickle.load(f)
        pipe = bundle["model"]
        steps = pipe.named_steps
        if "scale" not in steps or "dbn" not in steps:
            raise ValueError("Unexpected pipeline layout; steps = " + str(list(steps)))
        if type(steps["scale"]).__name__ != "MinMaxScaler":
            raise ValueError("Only MinMaxScaler preprocessing is supported here.")
        sc, dbn = steps["scale"], steps["dbn"]
        self.use_signed_log = "slog" in steps
        self.scale, self.min = np.asarray(sc.scale_, float), np.asarray(sc.min_, float)
        self.fr = tuple(sc.feature_range)
        self.Ws = [np.asarray(w, float) for w in dbn.Ws_]
        self.bs = [np.asarray(b, float) for b in dbn.bs_]
        self.classes = np.asarray(dbn.classes_)
        self.features = list(bundle.get("features", feature_names))

    # ---- inference -----------------------------------------------------
    def preprocess(self, X):
        X = np.asarray(X, dtype=float)
        if X.ndim == 1:
            X = X[None, :]
        if X.shape[1] != len(self.scale):
            raise ValueError(f"Expected {len(self.scale)} features, got {X.shape[1]}")
        if self.use_signed_log:
            X = signed_log(X)
        X = X * self.scale + self.min                 # MinMaxScaler.transform
        return np.clip(X, self.fr[0], self.fr[1])     # clip=True

    def predict_proba(self, X):
        a = self.preprocess(X)
        for W, b in zip(self.Ws[:-1], self.bs[:-1]):
            a = _sigmoid(a @ W + b)
        return _softmax(a @ self.Ws[-1] + self.bs[-1])   # columns follow self.classes

    def predict(self, X):
        return self.classes[self.predict_proba(X).argmax(1)]


# =========================================================
# 4) End-to-end: .out file -> prediction
# =========================================================

def predict_out_file(model, outfile, fault_duration, fault_apply_time=FAULT_APPLY_TIME,
                     cycle=CYCLE, freq=FREQUENCY, compute_truth=False, verbose=False):
    """Read one .out file, build the 27 features, and classify. Returns a dict."""
    t0 = _time.perf_counter()
    time, chandata = read_out_file(outfile)
    t_read = _time.perf_counter() - t0

    fault_clear_time = fault_apply_time + fault_duration
    target_time = fault_clear_time + cycle / freq
    if target_time < time[0] or target_time > time[-1]:
        raise ValueError(
            f"Target time {target_time:.4f}s is outside simulation window "
            f"[{time[0]:.4f}, {time[-1]:.4f}] - pick a smaller cycle or longer simulation")

    idx = closest_index(time, target_time)
    actual_time = time[idx]
    warnings = []
    if idx == len(time) - 1 or idx == 0:
        warnings.append("Target sample is at the edge of the record; curvature and "
                        "acceleration features are forced to 0 (as in training script).")
    if cycle != TRAINED_CYCLE:
        warnings.append(f"Model was trained on cycle {TRAINED_CYCLE} features, "
                        f"but cycle {cycle} was requested.")

    t1 = _time.perf_counter()
    feats = calculate_27_features(chandata, time, idx)
    t_feat = _time.perf_counter() - t1

    t2 = _time.perf_counter()
    proba = model.predict_proba(np.array(feats))[0]
    t_inf = _time.perf_counter() - t2

    cls = list(model.classes)
    label = int(model.classes[int(proba.argmax())])
    p_stable = float(proba[cls.index(1)])
    p_unstable = float(proba[cls.index(0)])

    result = {
        "out_file": os.path.basename(outfile),
        "fault_duration": fault_duration,
        "fault_clear_time": fault_clear_time,
        "target_time": target_time,
        "actual_time": actual_time,
        "cycle": cycle,
        "label": label,
        "label_name": "STABLE" if label == 1 else "UNSTABLE",
        "p_stable": p_stable,
        "p_unstable": p_unstable,
        "features": dict(zip(feature_names, feats)),
        "time_read_s": t_read, "time_features_s": t_feat, "time_inference_s": t_inf,
        "warnings": warnings,
    }

    if compute_truth:   # only meaningful if the .out covers the whole simulation
        A = np.array([chandata[ch] for ch in ANGLE_CHANNELS], dtype=float)
        spread = float((A.max(axis=0) - A.min(axis=0)).max())
        result["max_spread_deg"] = spread
        result["true_label"] = 0 if spread > ANGLE_LIMIT else 1

    if verbose:
        for name, val in zip(feature_names, feats):
            print(f"    {name:<35s} = {val:.6e}")
    return result


# =========================================================
# 5) Command line
# =========================================================

def main():
    ap = argparse.ArgumentParser(description="DBN transient stability prediction from a PSS/E .out file")
    ap.add_argument("--out", default=OUTFILE, help="PSS/E .out file")
    ap.add_argument("--model", default=MODEL_PATH, help="dbn_tsa_params.npz or dbn_tsa_bundle.pkl")
    ap.add_argument("--fault-duration", type=float, default=FAULT_DURATION)
    ap.add_argument("--fault-apply-time", type=float, default=FAULT_APPLY_TIME)
    ap.add_argument("--cycle", type=int, default=CYCLE)
    ap.add_argument("--freq", type=float, default=FREQUENCY)
    ap.add_argument("--truth", action="store_true",
                    help="also compute the true label from the full .out (for validation)")
    ap.add_argument("--verbose", action="store_true", help="print the 27 feature values")
    ap.add_argument("--csv", default=None, help="append the result as one row to this CSV")
    a = ap.parse_args()

    model = TSAModel(a.model)
    r = predict_out_file(model, a.out, a.fault_duration, a.fault_apply_time, a.cycle,
                         a.freq, compute_truth=a.truth, verbose=a.verbose)

    print("\n========================================")
    print("Transient stability prediction (DBN)")
    print("========================================")
    print("OUT file         :", a.out)
    print("Model            :", a.model)
    print("Fault duration   : %.4f s   (cleared at %.4f s)" % (r["fault_duration"], r["fault_clear_time"]))
    print("Cycle / target t : %d  /  %.4f s   (sample used: %.4f s)" % (r["cycle"], r["target_time"], r["actual_time"]))
    for w in r["warnings"]:
        print("WARNING          :", w)
    print("----------------------------------------")
    print("PREDICTION       : %s  (label = %d)" % (r["label_name"], r["label"]))
    print("P(stable)        : %.4f" % r["p_stable"])
    print("P(unstable)      : %.4f" % r["p_unstable"])
    if "true_label" in r:
        ok = "MATCH" if r["true_label"] == r["label"] else "MISMATCH"
        print("True label       : %d  (max angle spread %.2f deg)  -> %s"
              % (r["true_label"], r["max_spread_deg"], ok))
    print("Timing           : read %.3f s | features %.4f s | inference %.5f s"
          % (r["time_read_s"], r["time_features_s"], r["time_inference_s"]))
    print("========================================")

    if a.csv:
        new = not os.path.exists(a.csv)
        with open(a.csv, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["OUT_File", "Fault_Duration", "Fault_Clear_Time", "Target_Time",
                            "Cycle", "Prediction", "P_stable", "P_unstable"] + feature_names)
            w.writerow([r["out_file"], r["fault_duration"], round(r["fault_clear_time"], 6),
                        round(r["target_time"], 6), r["cycle"], r["label"],
                        round(r["p_stable"], 6), round(r["p_unstable"], 6)]
                       + [round(v, 6) for v in r["features"].values()])
        print("Result appended to:", a.csv)


if __name__ == "__main__":
    main()
