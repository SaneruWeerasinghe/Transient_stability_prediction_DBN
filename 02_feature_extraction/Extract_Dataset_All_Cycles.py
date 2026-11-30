# =============================================================================
#  Extract_Dataset_All_Cycles.py
#
#  Reads the .out files made by Dataset_Creation_Paper.py (each file only once)
#  and writes, for every cycle count after fault clearing in CYCLES:
#
#    datasets/cluster_features/cluster_features_<c>cycles.csv  -> 27 cluster features + Label
#    datasets/rotor_angles/rotor_angles_<c>cycles.csv          -> 10 rotor angles + stability
#
#  (two separate folders, so the accuracy-vs-cycles notebook never mixes the two types)
#
#  Same column layout as your earlier files, so the existing notebooks
#  (27-feature DBN, rotor-angle DBN, accuracy-vs-cycles) read them unchanged.
#
#  Also writes datasets/qc_report.csv: one row per simulation with quality checks.
#
#  Run it like cluster_features_excel_timing.py (Python with PSS(R)E's dyntools).
# =============================================================================

import os
import csv
import math
import time
import bisect

import psse3606  # noqa: F401  (puts PSS(R)E on the Python path)
import psspy     # noqa: F401
import dyntools


# =============================================================================
# USER SETTINGS
# =============================================================================

WORK_FOLDER = r"D:\Aca sem 7\Data analytics in power systems\ieee39 bus\paper_dataset"

OUT_FOLDER = os.path.join(WORK_FOLDER, "out_files")
SIM_TABLE = os.path.join(WORK_FOLDER, "simulation_metadata.csv")
DATASET_FOLDER = os.path.join(WORK_FOLDER, "datasets")
CLUSTER_FOLDER = os.path.join(DATASET_FOLDER, "cluster_features")
ANGLE_FOLDER = os.path.join(DATASET_FOLDER, "rotor_angles")

FREQ = 50.0                          # Hz (same as in Dataset_Creation_Paper.py)
CYCLES = list(range(1, 82, 2))       # 1, 3, 5, ..., 81 -> 41 datasets

ANGLE_CHANNELS = list(range(1, 11))  # channels 1-10 = the 10 rotor angles
ANGLE_LIMIT = 360.0                  # unstable if the angle separation ever exceeds this
DRIFT_LIMIT = 1.0                    # deg - largest allowed angle change BEFORE the fault


# =============================================================================
# FEATURE NAMES
# =============================================================================

feature_names = [
    "F1_Mean", "F2_Dispersion", "F3_Upper_Envelope", "F4_Lower_Envelope",
    "F5_Mid_Range", "F6_Upper_Minus_Mean", "F7_Lower_Minus_Mean",
    "F8_Envelope_Height", "F9_Mean_Minus_MidRange",
    "F10_Gradient_Mean", "F11_Gradient_Dispersion", "F12_Gradient_Upper",
    "F13_Gradient_Lower", "F14_Gradient_MidRange", "F15_Gradient_Envelope_Height",
    "F16_Trajectory_Curvature", "F17_Curvature_Mean", "F18_Curvature_Dispersion",
    "F19_Curvature_Upper", "F20_Curvature_Lower", "F21_Curvature_MidRange",
    "F22_Acceleration_Mean", "F23_Acceleration_Dispersion", "F24_Acceleration_Upper",
    "F25_Acceleration_Lower", "F26_Acceleration_MidRange", "F27_Acceleration_Envelope_Height",
]


# =============================================================================
# CALCULATE 27 TRAJECTORY-CLUSTER FEATURES
# (copied unchanged from cluster_features_excel_timing.py)
# =============================================================================

def calculate_27_features(chandata, time, index):

    # -----------------------------------------------------
    # Angles at target sample
    # -----------------------------------------------------
    angles = [
        chandata[ch][index]
        for ch in ANGLE_CHANNELS
    ]

    # -----------------------------------------------------
    # F1-F9 at target sample
    # -----------------------------------------------------
    F1 = sum(angles) / len(angles)
    F2 = sum(abs(x - F1) for x in angles) / len(angles)
    F3 = max(angles)
    F4 = min(angles)
    F5 = (F3 + F4) / 2.0
    F6 = F3 - F1
    F7 = F4 - F1
    F8 = F3 - F4
    F9 = F1 - F5

    # -----------------------------------------------------
    # Cluster quantities at any sample
    # -----------------------------------------------------
    def cluster_values(idx):
        values = [
            chandata[ch][idx]
            for ch in ANGLE_CHANNELS
        ]

        mean = sum(values) / len(values)
        dispersion = (
            sum(abs(x - mean) for x in values)
            / len(values)
        )
        upper = max(values)
        lower = min(values)
        mid = (upper + lower) / 2.0
        height = upper - lower

        return (
            mean,
            dispersion,
            upper,
            lower,
            mid,
            height
        )

    # -----------------------------------------------------
    # Previous and next samples
    # -----------------------------------------------------
    if index == 0:
        prev_index = index
        next_index = index + 1
    elif index == len(time) - 1:
        prev_index = index - 1
        next_index = index
    else:
        prev_index = index - 1
        next_index = index + 1

    (
        mean_prev,
        dispersion_prev,
        upper_prev,
        lower_prev,
        mid_prev,
        height_prev
    ) = cluster_values(prev_index)

    (
        mean_now,
        dispersion_now,
        upper_now,
        lower_now,
        mid_now,
        height_now
    ) = cluster_values(index)

    (
        mean_next,
        dispersion_next,
        upper_next,
        lower_next,
        mid_next,
        height_next
    ) = cluster_values(next_index)

    # -----------------------------------------------------
    # Time step
    # -----------------------------------------------------
    if index == 0:
        h = time[next_index] - time[index]
    elif index == len(time) - 1:
        h = time[index] - time[prev_index]
    else:
        h = (time[next_index] - time[prev_index]) / 2.0

    if h == 0:
        h = 1.0

    # -----------------------------------------------------
    # F10-F15: gradients
    # -----------------------------------------------------
    F10 = (mean_next - mean_prev) / (2.0 * h)
    F11 = (dispersion_next - dispersion_prev) / (2.0 * h)
    F12 = (upper_next - upper_prev) / (2.0 * h)
    F13 = (lower_next - lower_prev) / (2.0 * h)
    F14 = (mid_next - mid_prev) / (2.0 * h)
    F15 = (height_next - height_prev) / (2.0 * h)

    # -----------------------------------------------------
    # F16-F21: curvature
    # -----------------------------------------------------
    if index == 0 or index == len(time) - 1:
        F16 = F17 = F18 = F19 = F20 = F21 = 0.0
    else:
        sum_squared_difference = 0.0

        for ch in ANGLE_CHANNELS:
            x_prev = chandata[ch][prev_index]
            x_now = chandata[ch][index]
            x_next = chandata[ch][next_index]

            second_difference = (
                x_prev - 2.0 * x_now + x_next
            )

            sum_squared_difference += second_difference ** 2

        F16 = math.sqrt(sum_squared_difference) / (h ** 2)

        F17 = abs(
            mean_prev - 2.0 * mean_now + mean_next
        ) / (h ** 2)

        F18 = abs(
            dispersion_prev
            - 2.0 * dispersion_now
            + dispersion_next
        ) / (h ** 2)

        F19 = abs(
            upper_prev - 2.0 * upper_now + upper_next
        ) / (h ** 2)

        F20 = abs(
            lower_prev - 2.0 * lower_now + lower_next
        ) / (h ** 2)

        F21 = abs(
            mid_prev - 2.0 * mid_now + mid_next
        ) / (h ** 2)

    # -----------------------------------------------------
    # F22-F27: acceleration
    # -----------------------------------------------------
    if index == 0 or index == len(time) - 1:
        F22 = F23 = F24 = F25 = F26 = F27 = 0.0
    else:
        dt_previous = time[index] - time[prev_index]
        dt_next = time[next_index] - time[index]

        gradient_mean_prev = (
            mean_now - mean_prev
        ) / dt_previous
        gradient_mean_next = (
            mean_next - mean_now
        ) / dt_next

        gradient_disp_prev = (
            dispersion_now - dispersion_prev
        ) / dt_previous
        gradient_disp_next = (
            dispersion_next - dispersion_now
        ) / dt_next

        gradient_upper_prev = (
            upper_now - upper_prev
        ) / dt_previous
        gradient_upper_next = (
            upper_next - upper_now
        ) / dt_next

        gradient_lower_prev = (
            lower_now - lower_prev
        ) / dt_previous
        gradient_lower_next = (
            lower_next - lower_now
        ) / dt_next

        gradient_mid_prev = (
            mid_now - mid_prev
        ) / dt_previous
        gradient_mid_next = (
            mid_next - mid_now
        ) / dt_next

        gradient_height_prev = (
            height_now - height_prev
        ) / dt_previous
        gradient_height_next = (
            height_next - height_now
        ) / dt_next

        F22 = (
            gradient_mean_next - gradient_mean_prev
        ) / h

        F23 = (
            gradient_disp_next - gradient_disp_prev
        ) / h

        F24 = (
            gradient_upper_next - gradient_upper_prev
        ) / h

        F25 = (
            gradient_lower_next - gradient_lower_prev
        ) / h

        F26 = (
            gradient_mid_next - gradient_mid_prev
        ) / h

        F27 = (
            gradient_height_next - gradient_height_prev
        ) / h

    return [
        F1, F2, F3, F4, F5, F6, F7, F8, F9,
        F10, F11, F12, F13, F14, F15,
        F16, F17, F18, F19, F20, F21,
        F22, F23, F24, F25, F26, F27
    ]


# =============================================================================
# HELPERS
# =============================================================================

def remove_repeated_times(time_values, chandata):
    """PSS(R)E writes two samples at the same time at a disturbance (before/after).
    Keep the LAST sample of each repeated time, so time is strictly increasing and
    no finite difference divides by zero."""
    keep = []
    for i in range(len(time_values)):
        if i + 1 < len(time_values) and time_values[i + 1] <= time_values[i]:
            continue
        keep.append(i)
    t_clean = [time_values[i] for i in keep]
    data_clean = {ch: [chandata[ch][i] for i in keep] for ch in ANGLE_CHANNELS}
    return t_clean, data_clean


def nearest_index(time_values, target):
    k = bisect.bisect_left(time_values, target)
    if k <= 0:
        return 0
    if k >= len(time_values):
        return len(time_values) - 1
    return k if abs(time_values[k] - target) < abs(time_values[k - 1] - target) else k - 1


def latest_ok_rows(path):
    rows = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if r["Status"] == "ok":
                rows[int(r["OUT_Number"])] = r      # a later re-run replaces an earlier row
    return [rows[k] for k in sorted(rows)]


# =============================================================================
# MAIN
# =============================================================================

os.makedirs(CLUSTER_FOLDER, exist_ok=True)
os.makedirs(ANGLE_FOLDER, exist_ok=True)
sims = latest_ok_rows(SIM_TABLE)
print("Simulations listed as ok in the metadata:", len(sims))

cluster_header = ["OUT_Number", "Fault_Duration", "Fault_Clear_Time", "Target_Time"] + feature_names + ["Label"]
angle_header = ["out file", "Fault duration"] + ["gen%d" % (j + 1) for j in range(len(ANGLE_CHANNELS))] + ["stability"]
qc_header = ["OUT_File", "OUT_Number", "OP_ID", "Load_Level", "Dispatch", "From_Bus", "To_Bus",
             "Clear_Cycles", "Label", "Max_Spread_deg", "Prefault_Drift_deg", "Last_Time",
             "Time_Step", "Ended_Early", "Cycles_Written", "Status"]

files, writers = [], {}
for c in CYCLES:
    fc = open(os.path.join(CLUSTER_FOLDER, "cluster_features_%dcycles.csv" % c), "w", newline="")
    fa = open(os.path.join(ANGLE_FOLDER, "rotor_angles_%dcycles.csv" % c), "w", newline="")
    files += [fc, fa]
    writers[c] = (csv.writer(fc), csv.writer(fa))
    writers[c][0].writerow(cluster_header)
    writers[c][1].writerow(angle_header)
fq = open(os.path.join(DATASET_FOLDER, "qc_report.csv"), "w", newline="")
files.append(fq)
qc_writer = csv.DictWriter(fq, fieldnames=qc_header)
qc_writer.writeheader()

counts = {"stable": 0, "unstable": 0, "missing": 0, "failed": 0, "drift": 0, "ended_early": 0}
t_start = time.time()
shown_channels = False

try:
    for n, sim in enumerate(sims, start=1):
        out_name = sim["OUT_File"]
        out_path = os.path.join(OUT_FOLDER, out_name)
        qc = {k: sim.get(k) for k in ["OUT_File", "OUT_Number", "OP_ID", "Load_Level", "Dispatch",
                                      "From_Bus", "To_Bus", "Clear_Cycles"]}
        if not os.path.exists(out_path):
            counts["missing"] += 1
            qc["Status"] = "out file missing"
            qc_writer.writerow(qc)
            continue
        try:
            chnf = dyntools.CHNF(out_path)
            short_title, chanid, chandata = chnf.get_data()

            if not shown_channels:
                print("Channels used as rotor angles (check that these are the 10 ANGL channels):")
                for ch in ANGLE_CHANNELS:
                    print("   channel %2d -> gen%d : %s" % (ch, ch, chanid.get(ch, "?")))
                shown_channels = True

            fault_time = float(sim["Fault_Time"])
            clear_time = float(sim["Clear_Time"])
            end_time = float(sim["End_Time"])
            fault_duration = float(sim["Fault_Duration"])

            t, ang = remove_repeated_times(chandata["time"], chandata)
            if len(t) < 3:
                raise RuntimeError("too few samples")

            # ---- label: largest angle separation over the WHOLE simulation
            max_spread = 0.0
            for i in range(len(t)):
                values = [ang[ch][i] for ch in ANGLE_CHANNELS]
                max_spread = max(max_spread, max(values) - min(values))
            label = 0 if max_spread > ANGLE_LIMIT else 1

            # ---- quality checks
            pre = [i for i in range(len(t)) if t[i] < fault_time - 1e-9]
            drift = 0.0
            if pre:
                for ch in ANGLE_CHANNELS:
                    first = ang[ch][pre[0]]
                    drift = max(drift, max(abs(ang[ch][i] - first) for i in pre))
            ended_early = t[-1] < end_time - 0.05
            qc.update({"Label": label, "Max_Spread_deg": round(max_spread, 2),
                       "Prefault_Drift_deg": round(drift, 4), "Last_Time": round(t[-1], 4),
                       "Time_Step": round(t[1] - t[0], 6), "Ended_Early": int(ended_early)})
            # angles must be flat before the fault, otherwise the initialisation was wrong
            if drift > DRIFT_LIMIT:
                counts["drift"] += 1
                qc["Status"] = "excluded: angles moved %.2f deg before the fault" % drift
                qc_writer.writerow(qc)
                continue
            # a run that stopped early is only trustworthy if it was already unstable
            if ended_early and label == 1:
                raise RuntimeError("simulation ended at %.3f s before showing instability" % t[-1])

            # ---- features and angles at every requested cycle
            written = 0
            for c in CYCLES:
                target = clear_time + c / FREQ
                if target > t[-1]:
                    continue
                k = nearest_index(t, target)
                features = calculate_27_features(ang, t, k)
                writers[c][0].writerow(
                    [int(sim["OUT_Number"]), round(fault_duration, 6), round(clear_time, 6), round(target, 6)]
                    + [round(v, 6) for v in features] + [label])
                writers[c][1].writerow(
                    [out_name, round(fault_duration, 6)]
                    + [round(ang[ch][k], 6) for ch in ANGLE_CHANNELS] + [label])
                written += 1

            counts["stable" if label == 1 else "unstable"] += 1
            counts["ended_early"] += int(ended_early)
            qc.update({"Cycles_Written": written, "Status": "ok"})
        except Exception as e:
            counts["failed"] += 1
            qc["Status"] = "error: %s" % e

        qc_writer.writerow(qc)
        if n % 100 == 0 or n == len(sims):
            print("%d / %d files processed (%.1f min)" % (n, len(sims), (time.time() - t_start) / 60))
finally:
    for f in files:
        f.close()

print("\n" + "=" * 60)
print("Stable cases        :", counts["stable"])
print("Unstable cases      :", counts["unstable"])
print("OUT files missing   :", counts["missing"])
print("Files with errors   :", counts["failed"])
print("Excluded, angles moved before the fault (> %.1f deg): %d  - see qc_report.csv"
      % (DRIFT_LIMIT, counts["drift"]))
print("Runs that ended early (unstable, kept):", counts["ended_early"])
print("Cluster-feature datasets:", CLUSTER_FOLDER, "(%d files)" % len(CYCLES))
print("Rotor-angle datasets    :", ANGLE_FOLDER, "(%d files)" % len(CYCLES))
print("Quality report          :", os.path.join(DATASET_FOLDER, "qc_report.csv"))
print("=" * 60)
