import sys
import os
import csv
import math
import time as timer

import psse3606
import psspy
import dyntools
import openpyxl


# =========================================================
# USER SETTINGS
# =========================================================

# Folder containing the OUT files and the Excel file.
output_folder = (
    r"D:\Aca sem 7\Data analytics in power systems"
    r"\ieee39 bus\data created"
)

# Excel file containing:
# Column A -> outFile
# Column B -> fault_duration
# Example: Out12.out | 0.1
fault_duration_file = os.path.join(
    output_folder,
    "fault durations.xlsx"
)

# CSV output file
csv_file = os.path.join(
    output_folder,
    "cluster_features_33cycles.csv"
)

# 10 generator rotor-angle channels
ANGLE_CHANNELS = list(range(1, 11))

# Stability limit: maximum rotor-angle separation in degrees
ANGLE_LIMIT = 360.0

# System frequency
FREQUENCY = 60.0

# Number of cycles after fault clearing
TARGET_CYCLES = 33

# 33 cycles at 60 Hz = 0.55 s
TARGET_TIME_AFTER_CLEARANCE = TARGET_CYCLES / FREQUENCY

# Fault is applied at 1.0 s for every case
FAULT_APPLY_TIME = 1.0

# OUT file range
start_out = 1
end_out = 5863

# Counters
stable_count = 0
unstable_count = 0
skipped_count = 0

# Timing storage
feature_times = []


# =========================================================
# FEATURE NAMES
# =========================================================

feature_names = [
    "F1_Mean",
    "F2_Dispersion",
    "F3_Upper_Envelope",
    "F4_Lower_Envelope",
    "F5_Mid_Range",
    "F6_Upper_Minus_Mean",
    "F7_Lower_Minus_Mean",
    "F8_Envelope_Height",
    "F9_Mean_Minus_MidRange",
    "F10_Gradient_Mean",
    "F11_Gradient_Dispersion",
    "F12_Gradient_Upper",
    "F13_Gradient_Lower",
    "F14_Gradient_MidRange",
    "F15_Gradient_Envelope_Height",
    "F16_Trajectory_Curvature",
    "F17_Curvature_Mean",
    "F18_Curvature_Dispersion",
    "F19_Curvature_Upper",
    "F20_Curvature_Lower",
    "F21_Curvature_MidRange",
    "F22_Acceleration_Mean",
    "F23_Acceleration_Dispersion",
    "F24_Acceleration_Upper",
    "F25_Acceleration_Lower",
    "F26_Acceleration_MidRange",
    "F27_Acceleration_Envelope_Height"
]


# =========================================================
# READ FAULT DURATIONS FROM EXCEL
# =========================================================

def load_fault_durations(excel_file):
    """
    Read the Excel file containing OUT-file names and fault durations.

    Expected format:
        Column A: outFile
        Column B: fault_duration

    Example:
        Out1.out    0
        Out12.out   0.1
    """

    if not os.path.exists(excel_file):
        raise FileNotFoundError(
            "Fault duration Excel file not found:\n" + excel_file
        )

    workbook = openpyxl.load_workbook(
        excel_file,
        data_only=True
    )

    worksheet = workbook.active
    fault_duration_data = {}

    # Skip row 1 because it contains the headers.
    for row in worksheet.iter_rows(min_row=2, values_only=True):
        out_filename = row[0]
        fault_duration = row[1]

        if out_filename is None or fault_duration is None:
            continue

        out_filename = str(out_filename).strip()

        try:
            fault_duration = float(fault_duration)
        except (TypeError, ValueError):
            print(
                "Invalid fault duration for",
                out_filename,
                "- row skipped"
            )
            continue

        fault_duration_data[out_filename] = fault_duration

    workbook.close()

    return fault_duration_data


# =========================================================
# CALCULATE 27 TRAJECTORY-CLUSTER FEATURES
# =========================================================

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


# =========================================================
# MAIN PROGRAM
# =========================================================

print("\n========================================")
print("Loading fault-duration data")
print("========================================")

try:
    fault_duration_data = load_fault_durations(
        fault_duration_file
    )
except Exception as e:
    print("ERROR loading fault-duration Excel file:")
    print(e)
    sys.exit(1)

print(
    "Fault-duration records loaded:",
    len(fault_duration_data)
)

print(
    "33 cycles at 60 Hz =",
    TARGET_TIME_AFTER_CLEARANCE,
    "seconds"
)

print(
    "Fault application time =",
    FAULT_APPLY_TIME,
    "seconds"
)


# =========================================================
# CREATE CSV
# =========================================================

with open(
    csv_file,
    "w",
    newline=""
) as f:

    writer = csv.writer(f)

    # Label remains the final column.
    writer.writerow(
        [
            "OUT_Number",
            "Fault_Duration",
            "Fault_Clear_Time",
            "Target_Time"
        ]
        + feature_names
        + ["Label"]
    )

    # =====================================================
    # PROCESS EACH OUT FILE
    # =====================================================

    for out_number in range(
        start_out,
        end_out + 1
    ):

        out_filename = (
            "Out" + str(out_number) + ".out"
        )

        OUTFILE = os.path.join(
            output_folder,
            out_filename
        )

        print("\n========================================")
        print("Processing:", OUTFILE)

        # -------------------------------------------------
        # Check OUT file
        # -------------------------------------------------
        if not os.path.exists(OUTFILE):
            print("File not found - skipped")
            skipped_count += 1
            continue

        # -------------------------------------------------
        # Get this OUT file's fault duration from Excel
        # -------------------------------------------------
        if out_filename not in fault_duration_data:
            print(
                "Fault duration not found in Excel - skipped"
            )
            skipped_count += 1
            continue

        fault_duration = fault_duration_data[out_filename]

        # -------------------------------------------------
        # Calculate this OUT file's clearing time
        # -------------------------------------------------
        fault_clear_time = (
            FAULT_APPLY_TIME + fault_duration
        )

        # -------------------------------------------------
        # Calculate this OUT file's target time
        # 33 cycles after its own clearing time
        # -------------------------------------------------
        target_time = (
            fault_clear_time
            + TARGET_TIME_AFTER_CLEARANCE
        )

        print(
            "Fault duration =",
            fault_duration,
            "s"
        )

        print(
            "Fault clear time =",
            round(fault_clear_time, 6),
            "s"
        )

        print(
            "Target time =",
            round(target_time, 6),
            "s"
        )

        try:
            # =============================================
            # Read OUT file
            # =============================================
            chnf = dyntools.CHNF(OUTFILE)

            (
                short_title,
                chanid,
                chandata
            ) = chnf.get_data()

            time = chandata["time"]

            if len(time) == 0:
                print("No time data found - skipped")
                skipped_count += 1
                continue

            # =============================================
            # Make sure target time exists in simulation
            # =============================================
            if target_time < time[0]:
                print(
                    "Target time is before simulation start - skipped"
                )
                skipped_count += 1
                continue

            if target_time > time[-1]:
                print(
                    "Target time is after simulation end - skipped"
                )
                skipped_count += 1
                continue

            # =============================================
            # Find sample closest to target time
            # =============================================
            target_index = min(
                range(len(time)),
                key=lambda i: abs(time[i] - target_time)
            )

            actual_time = time[target_index]

            # =============================================
            # Maximum rotor-angle separation
            # Used only for the stability label.
            # =============================================
            max_angle_spread = 0.0

            for i in range(len(time)):
                angles = [
                    chandata[ch][i]
                    for ch in ANGLE_CHANNELS
                ]

                spread = max(angles) - min(angles)

                if spread > max_angle_spread:
                    max_angle_spread = spread

            # =============================================
            # Stability classification
            # 1 = Stable
            # 0 = Unstable
            # =============================================
            if max_angle_spread > ANGLE_LIMIT:
                label = 0
                unstable_count += 1
            else:
                label = 1
                stable_count += 1

            # =============================================
            # Calculate 27 features at 33 cycles after
            # this OUT file's own fault clearing time
            # =============================================
            feature_start_time = timer.perf_counter()

            features = calculate_27_features(
                chandata,
                time,
                target_index
            )

            feature_end_time = timer.perf_counter()

            feature_processing_time = (
                feature_end_time
                - feature_start_time
            )

            feature_times.append(
                feature_processing_time
            )

            print(
                "27 feature processing time =",
                feature_processing_time,
                "seconds"
            )

            # =============================================
            # Round only for CSV output
            # =============================================
            features_for_csv = [
                round(value, 6)
                for value in features
            ]

            # =============================================
            # Write CSV row
            # =============================================
            writer.writerow(
                [
                    out_number,
                    round(fault_duration, 6),
                    round(fault_clear_time, 6),
                    round(target_time, 6)
                ]
                + features_for_csv
                + [label]
            )

            # =============================================
            # Print results
            # =============================================
            print(
                "Actual sample time =",
                round(actual_time, 6),
                "s"
            )

            print(
                "Time difference from target =",
                round(
                    abs(actual_time - target_time),
                    9
                ),
                "s"
            )

            print(
                "Maximum angle spread =",
                round(max_angle_spread, 2),
                "degrees"
            )

            print("Label =", label)

            print("27 Cluster Features:")

            for name, value in zip(
                feature_names,
                features_for_csv
            ):
                print(
                    " ",
                    name,
                    "=",
                    value
                )

        except Exception as e:
            print(
                "ERROR processing "
                + out_filename
                + ":",
                e
            )
            skipped_count += 1


# =========================================================
# FINAL SUMMARY
# =========================================================

print("\n========================================")
print("Processing completed")
print("========================================")

print(
    "OUT files requested :",
    end_out - start_out + 1
)

print(
    "Stable files        :",
    stable_count
)

print(
    "Unstable files      :",
    unstable_count
)

print(
    "Skipped/failed files:",
    skipped_count
)

print(
    "33 cycles at 60 Hz  :",
    TARGET_TIME_AFTER_CLEARANCE,
    "seconds"
)

print(
    "Fault application time:",
    FAULT_APPLY_TIME,
    "seconds"
)

print(
    "CSV file             :",
    csv_file
)

# =========================================================
# AVERAGE 27-FEATURE PROCESSING TIME
# =========================================================

if feature_times:
    average_time = (
        sum(feature_times)
        / len(feature_times)
    )

    print(
        "\nAverage 27-feature processing time =",
        average_time,
        "s"
    )

    print(
        "Average 27-feature processing time =",
        average_time * 1000,
        "ms"
    )

    print(
        "Average 27-feature processing time =",
        average_time * 1e6,
        "microseconds"
    )

print("========================================")
