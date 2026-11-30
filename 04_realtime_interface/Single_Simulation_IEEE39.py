#PSS(R)E Xplore release 36.06.00

# =========================================================
# Single dynamic simulation - IEEE 39-bus system
#
# Works in two ways:
#   A) Inside PSS(R)E (recommended): File > Run Automation File
#      -> set the case in the SETTINGS block below (no questions are asked
#         there, because typing answers into PSS(R)E's built-in Python is unreliable).
#   B) From VS Code / a terminal: answers questions one by one.
#      This needs a PSS(R)E licence that your normal Python can use.
#
# Case preparation, channels and faults are exactly the same as in the
# dataset generation script, so the result is comparable with the training data.
# =========================================================

# ---------------------------------------------------------
# Is this file being run by PSS(R)E itself?
# (PSS(R)E already provides 'psspy'; a normal Python does not.)
# ---------------------------------------------------------
try:
    psspy  # noqa: F821
    INSIDE_PSSE = True
except NameError:
    INSIDE_PSSE = False

import os
import re
import glob
import subprocess

if not INSIDE_PSSE:
    import psse3606  # noqa: F401  (puts PSS(R)E on the Python path)
import psspy

# ---------------------------------------------------------
# USER PATHS - edit these three lines
# ---------------------------------------------------------

RAW_FILE = r"D:\Aca sem 7\Data analytics in power systems\ieee39 bus\IEEE39BusPowerSystemLoadInterptible.raw"
DYR_FILE = r"D:\Aca sem 7\Data analytics in power systems\ieee39 bus\IEEE39BusPowerSystem.dyr"
OUTPUT_FOLDER = r"D:\Aca sem 7\Data analytics in power systems\ieee39 bus\Test cases"

# ---------------------------------------------------------
# SETTINGS - the case to simulate when running inside PSS(R)E
# (from VS Code you are asked these questions instead)
# ---------------------------------------------------------

ASK_QUESTIONS = not INSIDE_PSSE   # set to False to use these settings in VS Code too

LOAD_LEVEL = 100     # any value from 40 to 108 (%), e.g. 87.5
                     # (training data used 70, 75, 80, 85, 90, 95, 100, 102, 104, 106, 107)
EVENT = 1            # 1 = bus fault (no disconnection)
                     # 2 = bus fault with bus disconnection
                     # 3 = line fault (no tripping)
                     # 4 = line fault with line tripping
                     # 5 = generator trip
                     # 6 = load disconnection
TARGET = 16          # events 1-2: bus number (1-29)
                     # events 3-4: line as (from_bus, to_bus), e.g. (16, 17)
                     # event 5   : generator bus (30-39)
                     # event 6   : load bus
DURATION = 0.1       # fault duration in s (events 1-4 only)
END_TIME = 10.0      # total simulation time in s (10 s = same as the training data)

# ---------------------------------------------------------
# AFTER THE SIMULATION
# ---------------------------------------------------------

PLOT_RESULTS = True  # plot the results; PNG saved next to the .out file
PLOT_WHAT = ["ANGL"] # "ANGL" = rotor angles; add "SPD" (speeds) and/or "VOLT" (bus voltages)
                     # for extra panels, e.g. ["ANGL", "SPD"]
OPEN_IN_PSSE = False # True = also start PSS(R)E after the run (open the .out there yourself)
PSSE_EXE = r""       # leave empty to search automatically, or paste the full path, e.g.
                     # r"C:\Program Files\PTI\PSSE36\36.0\PSSBIN\psse36.exe"

# ---------------------------------------------------------
# System data (same as the dataset generation script)
# ---------------------------------------------------------

lines = [
    (1, 2), (1, 39), (2, 3), (2, 25), (3, 4), (3, 18), (4, 5), (4, 14),
    (5, 6), (5, 8), (6, 7), (6, 11), (7, 8), (8, 9), (9, 39), (10, 11),
    (10, 13), (13, 14), (14, 15), (15, 16), (16, 17), (16, 19), (16, 21),
    (16, 24), (17, 18), (17, 27), (21, 22), (22, 23), (23, 24), (25, 26),
    (26, 27), (26, 28), (26, 29), (28, 29)
]

gen_no = [30, 31, 32, 33, 34, 35, 36, 37, 38, 39]

loadBuses = [3, 4, 7, 8, 12, 15, 16, 18, 20, 21, 23, 24, 25, 26, 27, 28, 29, 31, 39]

fault_buses = list(range(1, 30))

# Buses whose load / generation are scaled to create the load level
load_buses = [3, 4, 7, 8, 12, 15, 16, 18, 20, 21, 23]
gen_buses = [30, 32, 33, 34, 35, 36]

# Load levels used in the training data (shown as quick choices)
percentages = [70, 75, 80, 85, 90, 95, 100, 102, 104, 106, 107]

# Any load level in this range is accepted (%)
LOAD_MIN = 40.0
LOAD_MAX = 108.0
fault_durations = [0.1, 0.2, 0.3, 0.5]

# Simulation timing (seconds)
FAULT_TIME = 1.0     # fault / event is applied at this time

# Output settings (time steps)
PRINT_EVERY = 100    # print every 100 time steps
WRITE_EVERY = 1      # write every 1 time step
PLOT_EVERY = 10      # plot every 10 time steps

# Fault types (menu order)
FAULT_TYPES = [
    "Bus fault (no disconnection)",
    "Bus fault with bus disconnection",
    "Line fault (no tripping)",
    "Line fault with line tripping",
    "Generator trip",
    "Load disconnection",
]


# =========================================================
# Starting PSS(R)E
# =========================================================

def start_psse():
    """A normal Python must initialise PSS(R)E first; inside PSS(R)E this is already done."""
    if not INSIDE_PSSE:
        ierr = psspy.psseinit(50)          # 50-bus size is enough for the 39-bus system
        if ierr != 0:
            print("psspy.psseinit returned ierr =", ierr)


start_psse()
_i = psspy.getdefaultint()
_f = psspy.getdefaultreal()
_s = psspy.getdefaultchar()


def licence_help(ierr):
    print("\n" + "!" * 64)
    print("PSS(R)E could not open the case (psspy.read ierr = {0}).".format(ierr))
    if not INSIDE_PSSE:
        print("If PSS(R)E printed 'License for PSS(R)E Base option not found',")
        print("this Python (e.g. VS Code) has no access to a PSS(R)E licence.")
        print("Run this file inside PSS(R)E instead:  File > Run Automation File")
        print("and set the case in the SETTINGS block at the top of the file.")
    else:
        print("Check RAW_FILE at the top of this file.")
    print("!" * 64)


# =========================================================
# Input helpers (used only when ASK_QUESTIONS is True)
# =========================================================

def ask(prompt):
    try:
        return raw_input(prompt)      # Python 2  # noqa: F821
    except NameError:
        return input(prompt)          # Python 3


def ask_choice(title, options):
    """Show a numbered list and return the index of the chosen option."""
    print("\n" + title)
    for n, label in enumerate(options, start=1):
        print("  {0}. {1}".format(n, label))
    while True:
        s = ask("Enter choice (1-{0}): ".format(len(options))).strip()
        if s.isdigit() and 1 <= int(s) <= len(options):
            return int(s) - 1
        print("  Invalid choice, try again.")


def ask_from_list(prompt, valid):
    """Ask for an integer that must be in 'valid'."""
    print("\nValid values: " + ", ".join(str(v) for v in valid))
    while True:
        s = ask(prompt).strip()
        if s.lstrip("-").isdigit() and int(s) in valid:
            return int(s)
        print("  Not a valid value, try again.")


def ask_line():
    """Ask for from-bus and to-bus of a line; returns (from, to) as in 'lines'."""
    print("\nAvailable lines (from-to):")
    for k in range(0, len(lines), 6):
        print("  " + "   ".join("{0}-{1}".format(a, b) for a, b in lines[k:k + 6]))
    while True:
        fb = ask("From bus number: ").strip()
        tb = ask("To bus number  : ").strip()
        if fb.isdigit() and tb.isdigit():
            fb, tb = int(fb), int(tb)
            if (fb, tb) in lines:
                return fb, tb
            if (tb, fb) in lines:
                return tb, fb
        print("  That line does not exist, try again.")


def ask_duration():
    """Ask for the fault duration (choices + custom value)."""
    options = ["{0} s".format(d) for d in fault_durations] + ["Other (type a value)"]
    idx = ask_choice("Select fault duration:", options)
    if idx < len(fault_durations):
        return fault_durations[idx]
    while True:
        try:
            d = float(ask("Fault duration in seconds: "))
            if d > 0:
                return d
        except ValueError:
            pass
        print("  Enter a positive number.")


def ask_end_time(duration):
    """Ask for the total simulation time in seconds."""
    min_time = FAULT_TIME + (duration if duration is not None else 0.0)
    print("\nThe event is applied at t = {0} s.".format(FAULT_TIME))
    while True:
        try:
            t = float(ask("Total simulation time in seconds (more than {0}): ".format(min_time)))
            if t > min_time:
                return t
        except ValueError:
            pass
        print("  Enter a number greater than {0}.".format(min_time))


def fmt_pct(p):
    """87.0 -> '87', 87.5 -> '87.5'"""
    return "{0:g}".format(p)


def training_range_note(p):
    if p < min(percentages) or p > max(percentages):
        print("Note: {0} % is outside the training load range ({1}-{2} %); "
              "the model's prediction for this case is an extrapolation.".format(
                  fmt_pct(p), min(percentages), max(percentages)))


def ask_load_level():
    """Training load levels as quick choices, or any value from LOAD_MIN to LOAD_MAX."""
    options = ["{0} %".format(p) for p in percentages] + \
              ["Other (type any value from {0} to {1} %)".format(fmt_pct(LOAD_MIN), fmt_pct(LOAD_MAX))]
    idx = ask_choice("Select load level (training data used the levels listed):", options)
    if idx < len(percentages):
        return float(percentages[idx])
    while True:
        try:
            p = float(ask("Load level in % ({0}-{1}): ".format(fmt_pct(LOAD_MIN), fmt_pct(LOAD_MAX))))
            if LOAD_MIN <= p <= LOAD_MAX:
                return p
        except ValueError:
            pass
        print("  Enter a number from {0} to {1}.".format(fmt_pct(LOAD_MIN), fmt_pct(LOAD_MAX)))


def ask_case():
    percentage = ask_load_level()
    fault_idx = ask_choice("Select type of fault / event:", FAULT_TYPES)
    duration = None
    if fault_idx in (0, 1):
        target = ask_from_list("Bus number to fault: ", fault_buses)
        duration = ask_duration()
    elif fault_idx in (2, 3):
        target = ask_line()
        duration = ask_duration()
    elif fault_idx == 4:
        target = ask_from_list("Generator bus number to trip: ", gen_no)
    else:
        target = ask_from_list("Load bus number to disconnect: ", loadBuses)
    end_time = ask_end_time(duration)
    return percentage, fault_idx, target, duration, end_time


def case_from_settings():
    """Check the SETTINGS block; returns the case or None if something is wrong."""
    problems = []
    try:
        load_ok = LOAD_MIN <= float(LOAD_LEVEL) <= LOAD_MAX
    except (TypeError, ValueError):
        load_ok = False
    if not load_ok:
        problems.append("LOAD_LEVEL must be a number from {0} to {1}".format(fmt_pct(LOAD_MIN), fmt_pct(LOAD_MAX)))
    if EVENT not in range(1, 7):
        problems.append("EVENT must be 1-6")
    fault_idx = EVENT - 1
    target = TARGET
    duration = DURATION if fault_idx in (0, 1, 2, 3) else None
    if fault_idx in (0, 1) and target not in fault_buses:
        problems.append("for a bus fault, TARGET must be a bus 1-29")
    if fault_idx in (2, 3):
        if isinstance(target, (tuple, list)) and len(target) == 2:
            target = tuple(target)
            if target not in lines and (target[1], target[0]) in lines:
                target = (target[1], target[0])
        if target not in lines:
            problems.append("for a line fault, TARGET must be a line such as (16, 17)")
    if fault_idx == 4 and target not in gen_no:
        problems.append("for a generator trip, TARGET must be a generator bus 30-39")
    if fault_idx == 5 and target not in loadBuses:
        problems.append("for a load disconnection, TARGET must be one of {0}".format(loadBuses))
    if duration is not None and not duration > 0:
        problems.append("DURATION must be > 0")
    if not END_TIME > FAULT_TIME + (duration or 0.0):
        problems.append("END_TIME must be after the fault is cleared")
    if problems:
        print("\nPlease fix the SETTINGS block:")
        for p in problems:
            print("  -", p)
        return None
    return float(LOAD_LEVEL), fault_idx, target, duration, float(END_TIME)


# =========================================================
# Case preparation (load level) - unchanged from the dataset script
# =========================================================

def change_operating_point(load_bus_list, gen_bus_list, percentage):
    """Scale loads and generator MW by the given percentage."""
    factor = percentage / 100.0

    for bus in load_bus_list:
        ierr, mva = psspy.loddt2(bus, ' 1', 'MVA', 'NOM')
        if ierr != 0:
            print("Error reading load at bus", bus, "ierr =", ierr)
            continue
        PL, QL = mva.real, mva.imag

        ierr, il = psspy.loddt2(bus, ' 1', 'IL', 'NOM')
        if ierr != 0:
            print("Error reading current load at bus", bus)
            continue
        IP, IQ = il.real, il.imag

        ierr, yl = psspy.loddt2(bus, ' 1', 'YL', 'NOM')
        if ierr != 0:
            print("Error reading admittance load at bus", bus)
            continue
        YP, YQ = yl.real, yl.imag

        psspy.load_chng_7(
            bus, ' 1',
            [_i, _i, _i, _i, _i, _i, _i],
            [PL * factor, QL * factor, IP * factor, IQ * factor,
             YP * factor, YQ * factor, _f, _f],
            _s, _s
        )

    for bus in gen_bus_list:
        ierr, PG = psspy.macdat(bus, '1', 'P')
        if ierr != 0:
            print("Error reading generator at bus", bus)
            continue
        psspy.machine_chng_2(
            bus, '1',
            [_i, _i, _i, _i, _i, _i],
            [PG * factor, _f, _f, _f, _f, _f, _f, _f, _f,
             _f, _f, _f, _f, _f, _f, _f, _f]
        )

    print("System load and generation set to {0} %".format(fmt_pct(percentage)))


def prepare_case(percentage):
    """Read the RAW file, set the load level, solve and convert the case.
    Returns True (ready), False (power flow failed) or None (case could not be opened)."""
    ierr = psspy.read(0, RAW_FILE)
    if ierr != 0:
        licence_help(ierr)
        return None

    if percentage != 100:
        change_operating_point(load_buses, gen_buses, percentage)

    psspy.fnsl([0, 0, 0, 1, 1, 1, 99, 0])
    if psspy.solved() != 0:
        print("Power flow did NOT converge at {0} % - simulation cancelled.".format(fmt_pct(percentage)))
        return False

    psspy.cong(0)
    psspy.conl(0, 1, 1, [0, 0], [50.0, 25.0, 50.0, 25.0])
    psspy.conl(0, 1, 2, [0, 0], [50.0, 25.0, 50.0, 25.0])
    psspy.conl(0, 1, 3, [0, 0], [50.0, 25.0, 50.0, 25.0])

    sav_file = os.path.join(OUTPUT_FOLDER, "IEEE39Bus_converted_{0}pct".format(fmt_pct(percentage).replace(".", "p")))
    psspy.save(sav_file)
    return True


# =========================================================
# Simulation - unchanged, plus error checks
# =========================================================

def check(ierr, what):
    if ierr != 0:
        raise RuntimeError("{0} failed (ierr = {1})".format(what, ierr))


def start_dynamics(output_file):
    """Load dynamic models, set up channels and run until the event time."""
    check(psspy.dyre_new_2([1, 1, 1, 1], DYR_FILE), "Reading the DYR file")
    psspy.set_freq_relay_v_thresh(0.01)
    psspy.set_relang(1, 31, r"""1""")

    psspy.chsb(0, 1, [-1, -1, -1, 1, 1, 0])     # channels 1-10: rotor angles
    psspy.chsb(0, 1, [-1, -1, -1, 1, 7, 0])     # machine speeds
    psspy.chsb(0, 1, [-1, -1, -1, 1, 13, 0])    # bus voltages

    ierr = psspy.strt_2([1, 0], output_file)
    if ierr != 0:
        print("Note: psspy.strt_2 returned ierr = {0} (check the PSS(R)E messages)".format(ierr))
    psspy.run(1, FAULT_TIME, PRINT_EVERY, WRITE_EVERY, PLOT_EVERY)


def run_simulation(fault_idx, target, duration, end_time, output_file):
    """
    fault_idx : index in FAULT_TYPES
    target    : bus (int) / (from, to) line / generator bus / load bus
    duration  : fault duration in s (None for gen trip and load disconnection)
    end_time  : total simulation time in s
    """
    start_dynamics(output_file)

    if fault_idx in (0, 1):                      # bus faults
        bus = target
        check(psspy.dist_3phase_bus_fault(bus, 0, 1, 345.0, [0.0, -0.2E+10]), "Applying the bus fault")
        psspy.run(1, FAULT_TIME + duration, PRINT_EVERY, WRITE_EVERY, PLOT_EVERY)
        check(psspy.dist_clear_fault(1), "Clearing the fault")
        if fault_idx == 1:
            check(psspy.dist_bus_trip(bus), "Tripping the bus")
        psspy.run(1, end_time, PRINT_EVERY, WRITE_EVERY, PLOT_EVERY)

    elif fault_idx in (2, 3):                    # line faults
        from_bus, to_bus = target
        check(psspy.dist_branch_fault(from_bus, to_bus, r"""1""", 1, 345.0, [0.0, -0.2E+10]),
              "Applying the line fault")
        psspy.run(1, FAULT_TIME + duration, PRINT_EVERY, WRITE_EVERY, PLOT_EVERY)
        check(psspy.dist_clear_fault(1), "Clearing the fault")
        if fault_idx == 3:
            check(psspy.dist_branch_trip(from_bus, to_bus, r"""1"""), "Tripping the line")
        psspy.run(1, end_time, PRINT_EVERY, WRITE_EVERY, PLOT_EVERY)

    elif fault_idx == 4:                         # generator trip
        check(psspy.dist_machine_trip(target, r"""1"""), "Tripping the generator")
        psspy.run(1, end_time, PRINT_EVERY, WRITE_EVERY, PLOT_EVERY)

    elif fault_idx == 5:                         # load disconnection
        check(psspy.load_chng_4(target, ' 1', [0, _i, _i, _i], [_f] * 6), "Disconnecting the load")
        psspy.run(1, end_time, PRINT_EVERY, WRITE_EVERY, PLOT_EVERY)


def build_file_name(fault_idx, target, duration, percentage):
    names = ["BusFault", "BusFaultTrip", "LineFault", "LineFaultTrip", "GenTrip", "LoadDisc"]
    if isinstance(target, tuple):
        tag = "{0}-{1}".format(target[0], target[1])
    else:
        tag = str(target)
    name = "Out_{0}_{1}".format(names[fault_idx], tag)
    if duration is not None:
        name += "_{0}s".format(str(duration).replace(".", "p"))
    name += "_{0}pct.out".format(fmt_pct(percentage).replace(".", "p"))
    return os.path.join(OUTPUT_FOLDER, name)


def summarise(output_file):
    """Quick result: largest rotor-angle separation (same 360 deg rule as the dataset)."""
    try:
        import dyntools
        _, chanid, chandata = dyntools.CHNF(output_file).get_data()
        time = chandata["time"]
        angle_channels = [ch for ch in chanid if ch != "time"
                          and str(chanid[ch]).strip().upper().startswith("ANGL")]
        if not angle_channels:
            angle_channels = list(range(1, 11))
        spread = max(max(chandata[ch][i] for ch in angle_channels)
                     - min(chandata[ch][i] for ch in angle_channels) for i in range(len(time)))
        verdict = "UNSTABLE" if spread > 360.0 else "STABLE"
        print("Largest rotor-angle separation = {0:.1f} deg  ->  {1}".format(spread, verdict))
    except Exception as e:
        print("(Could not read the .out file for a summary: {0})".format(e))


# =========================================================
# Showing the results
# =========================================================

def find_psse_exe():
    """Path of the PSS(R)E program: PSSE_EXE if given, otherwise searched for."""
    if PSSE_EXE and os.path.isfile(PSSE_EXE):
        return PSSE_EXE
    candidates = []
    try:
        import psse3606  # its folder sits next to PSSBIN in the PSS(R)E installation
        root = os.path.dirname(os.path.dirname(os.path.abspath(psse3606.__file__)))
        candidates += glob.glob(os.path.join(root, "PSSBIN", "psse*.exe"))
    except Exception:
        pass
    for base in (r"C:\Program Files\PTI", r"C:\Program Files (x86)\PTI"):
        candidates += glob.glob(os.path.join(base, "**", "PSSBIN", "psse*.exe"), recursive=True)
    gui = [c for c in candidates if re.fullmatch(r"psse\d+\.exe", os.path.basename(c).lower())]
    return (gui or candidates or [None])[0]


def copy_to_clipboard(text):
    try:
        subprocess.run("clip", input=text, text=True, check=True, shell=True,   # Windows
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def open_in_psse(output_file):
    """Start PSS(R)E in the output folder and put the .out path on the clipboard."""
    if INSIDE_PSSE:
        print("\nTo plot it here: File > Open, file type 'Channel Output File (*.out)', then pick")
        print("   ", output_file)
        return
    exe = find_psse_exe()
    if exe is None:
        print("\nPSS(R)E program not found - paste its path into PSSE_EXE at the top of this file.")
        return
    try:
        subprocess.Popen([exe], cwd=os.path.dirname(output_file))
    except Exception as e:
        print("\nCould not start PSS(R)E ({0}): {1}".format(exe, e))
        return
    copied = copy_to_clipboard(output_file)
    print("\nStarting PSS(R)E:", exe)
    print("In PSS(R)E: File > Open, file type 'Channel Output File (*.out)', then select")
    print("   ", output_file)
    if copied:
        print("(The path is on your clipboard - paste it into the file name box with Ctrl+V.)")


def plot_results(output_file, event_time, clear_time):
    """Rotor angles, speeds and bus voltages from the .out file (saved as a PNG)."""
    try:
        import matplotlib
        if INSIDE_PSSE:
            matplotlib.use("Agg")           # no pop-up windows inside PSS(R)E
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib is not installed (pip install matplotlib) - no plot made.")
        return
    try:
        import dyntools
        _, chanid, chandata = dyntools.CHNF(output_file).get_data()
    except Exception as e:
        print("(Could not read the .out file for plotting: {0})".format(e))
        return

    t = chandata["time"]
    labels = {"ANGL": "Rotor angle (deg, relative to gen 31)",
              "SPD": "Speed deviation (pu)",
              "VOLT": "Bus voltage (pu)"}
    groups = [(p, labels[p]) for p in PLOT_WHAT if p in labels]
    found = []
    for prefix, ylabel in groups:
        chans = [ch for ch in chanid if ch != "time"
                 and str(chanid[ch]).strip().upper().startswith(prefix)]
        if chans:
            found.append((prefix, ylabel, sorted(chans)))
    if not found:
        print("(No angle/speed/voltage channels found to plot.)")
        return

    height = 5.5 if len(found) == 1 else 3.3 * len(found)
    fig, axes = plt.subplots(len(found), 1, sharex=True, figsize=(11, height), squeeze=False)
    for ax, (prefix, ylabel, chans) in zip(axes[:, 0], found):
        for ch in chans:
            name = " ".join(str(chanid[ch]).split("[")[0].split())
            if prefix == "ANGL":
                name = name.replace("ANGL", "Gen")      # "ANGL 30" -> "Gen 30"
            ax.plot(t, chandata[ch], lw=1.2, label=name)
        ax.axvline(event_time, color="r", ls="--", lw=0.8)
        if clear_time is not None:
            ax.axvline(clear_time, color="g", ls="--", lw=0.8)
        ax.set_ylabel(ylabel)
        ax.grid(alpha=0.3)
        if len(chans) <= 12:
            ax.legend(fontsize=7, ncol=5, loc="upper left")
    axes[-1, 0].set_xlabel("Time (s)   (red = event, green = fault cleared)")
    title = os.path.basename(output_file)
    if found[0][0] == "ANGL":                    # add the stability verdict to the title
        chans = found[0][2]
        spread = max(max(chandata[ch][i] for ch in chans) - min(chandata[ch][i] for ch in chans)
                     for i in range(len(t)))
        title += "\nLargest angle separation = {0:.1f} deg -> {1}".format(
            spread, "UNSTABLE" if spread > 360.0 else "STABLE")
    axes[0, 0].set_title(title)
    fig.tight_layout()
    png = os.path.splitext(output_file)[0] + ".png"
    fig.savefig(png, dpi=150)
    print("Plot saved:", png)
    if not INSIDE_PSSE:
        plt.show()                          # close the window to continue
    plt.close(fig)


# =========================================================
# Main
# =========================================================

def main():
    if not os.path.isfile(RAW_FILE):
        print("RAW file not found:", RAW_FILE)
        return
    if not os.path.isfile(DYR_FILE):
        print("DYR file not found:", DYR_FILE)
        return
    if not os.path.isdir(OUTPUT_FOLDER):
        os.makedirs(OUTPUT_FOLDER)

    print("Running {0}".format("inside PSS(R)E (using the SETTINGS block)" if not ASK_QUESTIONS
                               else "from Python (asking questions)"))
    while True:
        if ASK_QUESTIONS:
            try:
                percentage, fault_idx, target, duration, end_time = ask_case()
            except (EOFError, RuntimeError, OSError):
                print("Typed answers are not available here - using the SETTINGS block instead.")
                case = case_from_settings()
                if case is None:
                    return
                percentage, fault_idx, target, duration, end_time = case
        else:
            case = case_from_settings()
            if case is None:
                return
            percentage, fault_idx, target, duration, end_time = case

        output_file = build_file_name(fault_idx, target, duration, percentage)

        print("\n---------------------------------------------")
        print("Load level : {0} %".format(fmt_pct(percentage)))
        print("Event      : {0}".format(FAULT_TYPES[fault_idx]))
        print("Location   : {0}".format(target))
        if duration is not None:
            print("Duration   : {0} s".format(duration))
        print("Sim. time  : {0} s".format(end_time))
        print("Output     : {0}".format(output_file))
        print("---------------------------------------------")
        training_range_note(percentage)

        ready = prepare_case(percentage)
        if ready is None:
            return                          # case could not be opened: nothing else can work
        if ready:
            try:
                run_simulation(fault_idx, target, duration, end_time, output_file)
                print("\nCompleted:", output_file)
                summarise(output_file)
                if OPEN_IN_PSSE:
                    open_in_psse(output_file)
                if PLOT_RESULTS:
                    plot_results(output_file, FAULT_TIME,
                                 FAULT_TIME + duration if duration is not None else None)
            except RuntimeError as e:
                print("\nSimulation stopped:", e)

        if not ASK_QUESTIONS:
            break
        try:
            again = ask("\nRun another simulation? (y/n): ").strip().lower()
        except (EOFError, RuntimeError, OSError):
            break
        if again != "y":
            break


main()
