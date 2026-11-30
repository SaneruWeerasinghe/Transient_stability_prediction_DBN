import sys
import psse3606
import psspy
import dyntools
import os
import csv
import math
import time as timer



# =========================================================
# Folder containing OUT files
# =========================================================

output_folder = (
    r"D:\Aca sem 7\Data analytics in power systems"
    r"\ieee39 bus\data created"
)


# =========================================================
# Channel definitions
# =========================================================

# 10 generator rotor-angle channels
ANGLE_CHANNELS = list(range(1, 11))


# =========================================================
# Stability limit
# =========================================================

ANGLE_LIMIT = 360.0


# =========================================================
# System frequency
# =========================================================

FREQUENCY = 60.0

# Number of cycles after fault clearing
TARGET_CYCLES = 33

# Time corresponding to 33 cycles
TARGET_TIME_AFTER_CLEARANCE = (
    TARGET_CYCLES / FREQUENCY
)

# 33 cycles at 60 Hz = 0.55 seconds


# =========================================================
# Fault clearing time
# =========================================================
#
# Example:
# Fault applied at 1.0 s
# Fault cleared at 1.17 s
#
# Therefore:
#
# Target time = 1.17 + 0.55
#             = 1.72 s
#
# CHANGE THIS if your fault clearing time is different.
# =========================================================

FAULT_CLEAR_TIME = 1.1

TARGET_TIME = (
    FAULT_CLEAR_TIME
    + TARGET_TIME_AFTER_CLEARANCE
)

feature_times = []

# =========================================================
# OUT file range
# =========================================================

start_out = 11
end_out = 39


# =========================================================
# Counters
# =========================================================

stable_count = 0
unstable_count = 0
skipped_count = 0


# =========================================================
# CSV output file
# =========================================================

csv_file = os.path.join(
    output_folder,
    "test.csv"
)


# =========================================================
# Feature names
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
# Function:
# Calculate 27 trajectory-cluster features
# =========================================================

def calculate_27_features(
    chandata,
    time,
    index
):

    # -----------------------------------------------------
    # Get 10 generator rotor angles at target sample
    # -----------------------------------------------------

    angles = [
        chandata[ch][index]
        for ch in ANGLE_CHANNELS
    ]


    # =====================================================
    # F1 - Arithmetic Mean
    # =====================================================

    F1 = (
        sum(angles)
        / len(angles)
    )


    # =====================================================
    # F2 - Degree of Dispersion
    # =====================================================

    F2 = (
        sum(
            abs(x - F1)
            for x in angles
        )
        / len(angles)
    )


    # =====================================================
    # F3 - Upper Envelope
    # =====================================================

    F3 = max(angles)


    # =====================================================
    # F4 - Lower Envelope
    # =====================================================

    F4 = min(angles)


    # =====================================================
    # F5 - Mid-range
    # =====================================================

    F5 = (
        F3 + F4
    ) / 2.0


    # =====================================================
    # F6 - Upper Envelope - Mean
    # =====================================================

    F6 = F3 - F1


    # =====================================================
    # F7 - Lower Envelope - Mean
    # =====================================================

    F7 = F4 - F1


    # =====================================================
    # F8 - Envelope Height
    # =====================================================

    F8 = F3 - F4


    # =====================================================
    # F9 - Mean - Mid-range
    # =====================================================

    F9 = F1 - F5


    # =====================================================
    # Function to calculate cluster quantities
    # at any sample
    # =====================================================

    def cluster_values(idx):

        values = [
            chandata[ch][idx]
            for ch in ANGLE_CHANNELS
        ]

        mean = (
            sum(values)
            / len(values)
        )

        dispersion = (
            sum(
                abs(x - mean)
                for x in values
            )
            / len(values)
        )

        upper = max(values)

        lower = min(values)

        mid = (
            upper + lower
        ) / 2.0

        height = (
            upper - lower
        )

        return (
            mean,
            dispersion,
            upper,
            lower,
            mid,
            height
        )


    # =====================================================
    # Find previous and next samples
    # =====================================================

    if index == 0:

        prev_index = index
        next_index = index + 1

    elif index == len(time) - 1:

        prev_index = index - 1
        next_index = index

    else:

        prev_index = index - 1
        next_index = index + 1


    # =====================================================
    # Cluster values at previous sample
    # =====================================================

    (
        mean_prev,
        dispersion_prev,
        upper_prev,
        lower_prev,
        mid_prev,
        height_prev
    ) = cluster_values(prev_index)


    # =====================================================
    # Cluster values at target sample
    # =====================================================

    (
        mean_now,
        dispersion_now,
        upper_now,
        lower_now,
        mid_now,
        height_now
    ) = cluster_values(index)


    # =====================================================
    # Cluster values at next sample
    # =====================================================

    (
        mean_next,
        dispersion_next,
        upper_next,
        lower_next,
        mid_next,
        height_next
    ) = cluster_values(next_index)


    # =====================================================
    # Time intervals
    # =====================================================

    if index == 0:

        h = (
            time[next_index]
            - time[index]
        )

    elif index == len(time) - 1:

        h = (
            time[index]
            - time[prev_index]
        )

    else:

        h = (
            time[next_index]
            - time[prev_index]
        ) / 2.0


    # Prevent division by zero
    if h == 0:

        h = 1.0


    # =====================================================
    # F10 - Gradient of Mean
    # =====================================================

    F10 = (
        mean_next - mean_prev
    ) / (2.0 * h)


    # =====================================================
    # F11 - Gradient of Dispersion
    # =====================================================

    F11 = (
        dispersion_next
        - dispersion_prev
    ) / (2.0 * h)


    # =====================================================
    # F12 - Gradient of Upper Envelope
    # =====================================================

    F12 = (
        upper_next
        - upper_prev
    ) / (2.0 * h)


    # =====================================================
    # F13 - Gradient of Lower Envelope
    # =====================================================

    F13 = (
        lower_next
        - lower_prev
    ) / (2.0 * h)


    # =====================================================
    # F14 - Gradient of Mid-range
    # =====================================================

    F14 = (
        mid_next
        - mid_prev
    ) / (2.0 * h)


    # =====================================================
    # F15 - Gradient of Envelope Height
    # =====================================================

    F15 = (
        height_next
        - height_prev
    ) / (2.0 * h)


    # =====================================================
    # F16-F21 - Curvature
    # =====================================================

    if (
        index == 0
        or index == len(time) - 1
    ):

        F16 = 0.0
        F17 = 0.0
        F18 = 0.0
        F19 = 0.0
        F20 = 0.0
        F21 = 0.0

    else:

        # -------------------------------------------------
        # F16 - Trajectory curvature
        # -------------------------------------------------

        sum_squared_difference = 0.0

        for ch in ANGLE_CHANNELS:

            x_prev = chandata[ch][prev_index]

            x_now = chandata[ch][index]

            x_next = chandata[ch][next_index]

            second_difference = (
                x_prev
                - 2.0 * x_now
                + x_next
            )

            sum_squared_difference += (
                second_difference ** 2
            )

        F16 = (
            math.sqrt(
                sum_squared_difference
            )
            / (h ** 2)
        )


        # -------------------------------------------------
        # F17 - Curvature of Mean
        # -------------------------------------------------

        F17 = abs(
            mean_prev
            - 2.0 * mean_now
            + mean_next
        ) / (h ** 2)


        # -------------------------------------------------
        # F18 - Curvature of Dispersion
        # -------------------------------------------------

        F18 = abs(
            dispersion_prev
            - 2.0 * dispersion_now
            + dispersion_next
        ) / (h ** 2)


        # -------------------------------------------------
        # F19 - Curvature of Upper Envelope
        # -------------------------------------------------

        F19 = abs(
            upper_prev
            - 2.0 * upper_now
            + upper_next
        ) / (h ** 2)


        # -------------------------------------------------
        # F20 - Curvature of Lower Envelope
        # -------------------------------------------------

        F20 = abs(
            lower_prev
            - 2.0 * lower_now
            + lower_next
        ) / (h ** 2)


        # -------------------------------------------------
        # F21 - Curvature of Mid-range
        # -------------------------------------------------

        F21 = abs(
            mid_prev
            - 2.0 * mid_now
            + mid_next
        ) / (h ** 2)


    # =====================================================
    # F22-F27 - Acceleration
    # =====================================================

    if (
        index == 0
        or index == len(time) - 1
    ):

        F22 = 0.0
        F23 = 0.0
        F24 = 0.0
        F25 = 0.0
        F26 = 0.0
        F27 = 0.0

    else:

        # -------------------------------------------------
        # Previous gradients
        # -------------------------------------------------

        dt_previous = (
            time[index]
            - time[prev_index]
        )

        dt_next = (
            time[next_index]
            - time[index]
        )


        # Mean gradient
        gradient_mean_prev = (
            mean_now - mean_prev
        ) / dt_previous

        gradient_mean_next = (
            mean_next - mean_now
        ) / dt_next


        # Dispersion gradient
        gradient_disp_prev = (
            dispersion_now
            - dispersion_prev
        ) / dt_previous

        gradient_disp_next = (
            dispersion_next
            - dispersion_now
        ) / dt_next


        # Upper envelope gradient
        gradient_upper_prev = (
            upper_now
            - upper_prev
        ) / dt_previous

        gradient_upper_next = (
            upper_next
            - upper_now
        ) / dt_next


        # Lower envelope gradient
        gradient_lower_prev = (
            lower_now
            - lower_prev
        ) / dt_previous

        gradient_lower_next = (
            lower_next
            - lower_now
        ) / dt_next


        # Mid-range gradient
        gradient_mid_prev = (
            mid_now
            - mid_prev
        ) / dt_previous

        gradient_mid_next = (
            mid_next
            - mid_now
        ) / dt_next


        # Envelope height gradient
        gradient_height_prev = (
            height_now
            - height_prev
        ) / dt_previous

        gradient_height_next = (
            height_next
            - height_now
        ) / dt_next


        # -------------------------------------------------
        # Accelerations
        # -------------------------------------------------

        F22 = (
            gradient_mean_next
            - gradient_mean_prev
        ) / h


        F23 = (
            gradient_disp_next
            - gradient_disp_prev
        ) / h


        F24 = (
            gradient_upper_next
            - gradient_upper_prev
        ) / h


        F25 = (
            gradient_lower_next
            - gradient_lower_prev
        ) / h


        F26 = (
            gradient_mid_next
            - gradient_mid_prev
        ) / h


        F27 = (
            gradient_height_next
            - gradient_height_prev
        ) / h


    # =====================================================
    # Return all 27 features
    # =====================================================

    return [
        F1,
        F2,
        F3,
        F4,
        F5,
        F6,
        F7,
        F8,
        F9,
        F10,
        F11,
        F12,
        F13,
        F14,
        F15,
        F16,
        F17,
        F18,
        F19,
        F20,
        F21,
        F22,
        F23,
        F24,
        F25,
        F26,
        F27
    ]


# =========================================================
# Create CSV
# =========================================================

with open(
    csv_file,
    "w",
    newline=""
) as f:

    writer = csv.writer(f)


    # -----------------------------------------------------
    # Header
    #
    # LABEL IS AT THE END
    # -----------------------------------------------------

    writer.writerow(
        [
            "OUT_Number",
            "Target_Time"
        ]
        + feature_names
        + [
            "Label"
        ]
    )


    # =====================================================
    # Process each OUT file
    # =====================================================

    for out_number in range(
        start_out,
        end_out + 1
    ):

        OUTFILE = os.path.join(
            output_folder,
            "Out" + str(out_number) + ".out"
        )


        print(
            "\nProcessing:",
            OUTFILE
        )


        # -------------------------------------------------
        # Check whether file exists
        # -------------------------------------------------

        if not os.path.exists(OUTFILE):

            print(
                "File not found - skipped"
            )

            skipped_count += 1

            continue


        try:

            # =============================================
            # Read OUT file
            # =============================================

            chnf = dyntools.CHNF(
                OUTFILE
            )

            (
                short_title,
                chanid,
                chandata
            ) = chnf.get_data()


            time = chandata["time"]


            # =============================================
            # Find sample closest to target time
            # =============================================

            target_index = min(
                range(len(time)),
                key=lambda i:
                    abs(
                        time[i]
                        - TARGET_TIME
                    )
            )


            actual_time = time[
                target_index
            ]


            # =============================================
            # Calculate maximum rotor-angle separation
            #
            # This is used ONLY for the stability label.
            #
            # It considers the complete simulation.
            # =============================================

            max_angle_spread = 0.0


            for i in range(
                len(time)
            ):

                angles = [
                    chandata[ch][i]
                    for ch in ANGLE_CHANNELS
                ]


                spread = (
                    max(angles)
                    - min(angles)
                )


                if (
                    spread
                    > max_angle_spread
                ):

                    max_angle_spread = spread


            # =============================================
            # Stability classification
            # =============================================

            if (
                max_angle_spread
                > ANGLE_LIMIT
            ):

                label =0   # "Unstable"

                unstable_count += 1

            else:

                label =1   # "Stable"

                stable_count += 1


            feature_start_time = timer.perf_counter()

            features = calculate_27_features(
                chandata,
                time,
                target_index
            )

            feature_end_time = timer.perf_counter()
            feature_processing_time = (
                feature_end_time - feature_start_time
            )
            feature_times.append(feature_processing_time) 
            
            print(
                "27 feature processing time =",
                feature_processing_time,
                "seconds"
            )


            # =============================================
            # Round ONLY for CSV output
            #
            # Calculations above use full precision.
            # =============================================

            features_for_csv = [
                round(value, 6)
                for value in features
            ]


            # =============================================
            # Write CSV row
            #
            # LABEL IS THE LAST COLUMN
            # =============================================

            writer.writerow(
                [
                    out_number,
                    round(TARGET_TIME, 6)
                ]
                + features_for_csv
                + [
                    label
                ]
            )


            # =============================================
            # Print result
            # =============================================

            print(
                "Target time =",
                round(TARGET_TIME, 6),
                "s"
            )

            print(
                "Actual time =",
                round(actual_time, 6),
                "s"
            )

            print(
                "Maximum angle spread =",
                round(
                    max_angle_spread,
                    2
                ),
                "degrees"
            )

            print(
                "Label =",
                label
            )


            # =============================================
            # Print 27 features
            # =============================================

            print(
                "27 Cluster Features:"
            )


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
                "ERROR processing Out"
                + str(out_number)
                + ".out:",
                e
            )

            skipped_count += 1


# =========================================================
# Final summary
# =========================================================

print(
    "\n========================================"
)

print(
    "Processing completed"
)

print(
    "========================================"
)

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
    "Feature target time :",
    TARGET_TIME,
    "seconds"
)

print(
    "CSV file             :",
    csv_file
)

print(
    "========================================"
)

if feature_times:
    average_time = sum(feature_times) / len(feature_times)

    print("\nAverage 27-feature processing time =",
        average_time ,
        "s")

    print("Average 27-feature processing time =",
        average_time * 1e6,
        "microseconds")