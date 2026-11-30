# PSS(R)E Xplore 36 automation script
# =============================================================================
#  Dataset_Creation_Paper.py
#
#  IEEE 39-bus transient-stability dataset, generated the way the DBN paper
#  describes it (Section IV-A, "Data Generation"):
#
#    * 10 load levels: 75 %, 80 %, ..., 120 % of the base load
#    * 5 random generator dispatches at every load level  -> 50 operating points
#    * a three-phase fault on each of the 34 transmission lines
#    * the fault is cleared after 5, 9 or 19 cycles by tripping the faulted line
#
#    -> 50 x 34 x 3 = 5,100 simulations  (Out1.out ... Out5100.out)
#
#  Run it the same way as Dataset_Creation.py
#  (PSS(R)E GUI: File > Run Automation File).
#
#  STAGE 1 makes the 50 operating points  (load flow, checks, conversion, .sav)
#  STAGE 2 runs the 5,100 dynamic simulations (.out)
#  Both stages can be re-run at any time: finished work is detected and skipped,
#  so if PSS(R)E stops half-way, just run the script again.
#
#  Afterwards run Extract_Dataset_All_Cycles.py to build the CSV datasets.
# =============================================================================

import os
import csv
import time
import random

# Set to True only if you run this from a normal Python prompt instead of the
# PSS(R)E GUI (the GUI already has PSS(R)E loaded).
STANDALONE = False

if STANDALONE:
    import psse3606  # noqa: F401  (puts PSS(R)E on the Python path)
    import psspy
    psspy.psseinit(50000)
else:
    import psspy

_i = psspy.getdefaultint()
_f = psspy.getdefaultreal()
_s = psspy.getdefaultchar()


# =============================================================================
# USER SETTINGS
# =============================================================================

# Base case (RAW or SAV) and dynamic data - the same files as before
BASE_CASE = r"D:\Aca sem 7\Data analytics in power systems\ieee39 bus\IEEE39BusPowerSystemLoadInterptible.raw"
DYR_FILE = r"D:\Aca sem 7\Data analytics in power systems\ieee39 bus\IEEE39BusPowerSystem.dyr"

# New folder for this dataset (created automatically)
WORK_FOLDER = r"D:\Aca sem 7\Data analytics in power systems\ieee39 bus\paper_dataset"

FREQ = 50.0                         # Hz - used to turn cycles into seconds

LOAD_LEVELS = [75, 80, 85, 90, 95, 100, 105, 110, 115, 120]   # % of base load
N_DISPATCH = 5                      # random generator dispatches per load level
DISPATCH_SPREAD = 0.20              # each generator's share changes randomly by up to +/-20 %

CLEAR_CYCLES = [5, 9, 19]           # fault durations in cycles (paper)
FAULT_TIME = 1.0                    # s - fault applied here
END_TIME = 10.0                     # s - end of every simulation

TRIP_LINE = True                    # clear the fault by opening the faulted line
                                    # (keep True: without tripping, faults on lines that
                                    #  share a "from" bus are identical simulations)
FAULT_END = "from"                  # fault at the "from" bus end of the line ("to" = other end)

DELT = 0.5 / FREQ                   # integration step = half a cycle (0.01 s at 50 Hz).
                                    # Fault, clearing and feature times then fall exactly
                                    # on time steps. Set DELT = None to keep the PSS(R)E default.

REFERENCE_MACHINE = (31, "1")       # angles written relative to this machine (same as before)
LOAD_CONVERSION = [50.0, 25.0, 50.0, 25.0]   # CONL settings, same as your earlier cases

SEED = 2026                         # same seed -> exactly the same 50 dispatches every run
MAX_TRIES = 30                      # new random draws allowed if a load flow fails

RUN_STAGE_1 = True                  # make operating points
RUN_STAGE_2 = True                  # run dynamic simulations
QUIET = False                       # True = hide PSS(R)E progress text (faster in the GUI)

# The 34 transmission lines of the IEEE 39-bus system (transformers excluded)
LINES = [
    (1, 2), (1, 39), (2, 3), (2, 25), (3, 4), (3, 18), (4, 5), (4, 14),
    (5, 6), (5, 8), (6, 7), (6, 11), (7, 8), (8, 9), (9, 39), (10, 11),
    (10, 13), (13, 14), (14, 15), (15, 16), (16, 17), (16, 19), (16, 21), (16, 24),
    (17, 18), (17, 27), (21, 22), (22, 23), (23, 24), (25, 26), (26, 27), (26, 28),
    (26, 29), (28, 29),
]

# Used only if PSS(R)E cannot list the loads / machines automatically
LOAD_BUSES_FALLBACK = [3, 4, 7, 8, 12, 15, 16, 18, 20, 21, 23, 24, 25, 26, 27, 28, 29, 31, 39]
GEN_BUSES_FALLBACK = [30, 31, 32, 33, 34, 35, 36, 37, 38, 39]

# =============================================================================
# FILES (created inside WORK_FOLDER)
# =============================================================================

SAV_FOLDER = os.path.join(WORK_FOLDER, "operating_points")
OUT_FOLDER = os.path.join(WORK_FOLDER, "out_files")
OP_TABLE = os.path.join(WORK_FOLDER, "operating_points.csv")
SIM_TABLE = os.path.join(WORK_FOLDER, "simulation_metadata.csv")
ERROR_LOG = os.path.join(WORK_FOLDER, "errors.log")


# =============================================================================
# SMALL HELPERS
# =============================================================================

def log_error(message):
    print("ERROR:", message)
    with open(ERROR_LOG, "a") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S  ") + message + "\n")


def read_rows(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def append_row(path, row, fieldnames):
    is_new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if is_new:
            writer.writeheader()
        writer.writerow(row)


def first_list(arr):
    # psspy array functions return [[...]]: one list per requested quantity
    if arr and isinstance(arr[0], (list, tuple)):
        return list(arr[0])
    return list(arr)


def close_enough(a, b, tol=1e-3):
    return abs(a - b) <= tol * max(1.0, abs(b))


# =============================================================================
# READING THE CASE
# =============================================================================

def open_base_case():
    if BASE_CASE.lower().endswith(".sav"):
        ierr = psspy.case(BASE_CASE)
    else:
        ierr = psspy.read(0, BASE_CASE)
    if ierr != 0:
        raise RuntimeError("Could not open the base case (ierr=%s): %s" % (ierr, BASE_CASE))


def list_loads():
    try:
        e1, nums = psspy.aloadint(-1, 2, "NUMBER")
        e2, ids = psspy.aloadchar(-1, 2, "ID")
        if e1 == 0 and e2 == 0:
            loads = list(zip(first_list(nums), first_list(ids)))
            if loads:
                return loads
    except Exception:
        pass
    print("Note: using LOAD_BUSES_FALLBACK (could not list loads automatically)")
    return [(b, "1") for b in LOAD_BUSES_FALLBACK]


def list_machines():
    try:
        e1, nums = psspy.amachint(-1, 2, "NUMBER")
        e2, ids = psspy.amachchar(-1, 2, "ID")
        if e1 == 0 and e2 == 0:
            machines = list(zip(first_list(nums), first_list(ids)))
            if machines:
                return machines
    except Exception:
        pass
    print("Note: using GEN_BUSES_FALLBACK (could not list machines automatically)")
    return [(b, "1") for b in GEN_BUSES_FALLBACK]


def machine_in_service(bus, mid):
    try:
        ierr, status = psspy.macint(bus, mid, "STATUS")
        return ierr != 0 or status == 1
    except Exception:
        return True


def is_swing_bus(bus):
    ierr, bus_type = psspy.busint(bus, "TYPE")
    return ierr == 0 and bus_type == 3


def get_load(bus, lid):
    # [PL, QL, IP, IQ, YP, YQ] - nominal constant-power, -current and -admittance parts
    values = []
    for part in ("MVA", "IL", "YL"):
        ierr, c = psspy.loddt2(bus, lid, part, "NOM")
        if ierr != 0 or c is None:
            if part == "MVA":
                raise RuntimeError("Cannot read load at bus %s id %s (ierr=%s)" % (bus, lid, ierr))
            c = 0j
        values += [c.real, c.imag]
    return values


def get_machine_value(bus, mid, code):
    try:
        ierr, value = psspy.macdat(bus, mid, code)
    except Exception:
        return None
    return value if ierr == 0 else None


def usable_pmax(pmax, p_base):
    # RAW files often use 9999 for "no limit": ignore values that are not real ratings
    if pmax is None or pmax <= 0 or pmax >= 9000 or pmax < p_base:
        return None
    return pmax


# =============================================================================
# CHANGING LOADS AND GENERATORS
# Different PSS(R)E versions name these API functions differently, so several
# versions are tried and the result is read back to confirm it really changed.
# =============================================================================

_WORKING_LOAD_FUNCTION = None
_WORKING_MACHINE_FUNCTION = None


def _load_writers():
    # The first six real values are PL, QL, IP, IQ, YP, YQ in every version
    return [
        ("load_chng_7", lambda b, i, v: psspy.load_chng_7(b, i, [_i] * 7, v + [_f, _f], _s, _s)),
        ("load_chng_6", lambda b, i, v: psspy.load_chng_6(b, i, [_i] * 7, v + [_f, _f], _s)),
        ("load_chng_5", lambda b, i, v: psspy.load_chng_5(b, i, [_i] * 7, v + [_f, _f])),
        ("load_chng_4", lambda b, i, v: psspy.load_chng_4(b, i, [_i] * 4, v)),
    ]


def set_load(bus, lid, values):
    global _WORKING_LOAD_FUNCTION
    writers = _load_writers()
    if _WORKING_LOAD_FUNCTION is not None:
        writers = [w for w in writers if w[0] == _WORKING_LOAD_FUNCTION]
    for name, write in writers:
        try:
            ierr = write(bus, lid, list(values))
        except Exception:
            continue
        if ierr == 0 and all(close_enough(a, b) for a, b in zip(get_load(bus, lid), values)):
            _WORKING_LOAD_FUNCTION = name
            return
    raise RuntimeError("Could not change the load at bus %s id %s" % (bus, lid))


def _machine_writers():
    # The first real value is PG in every version
    return [
        ("machine_chng_2", lambda b, m, p: psspy.machine_chng_2(b, m, [_i] * 6, [p] + [_f] * 16)),
        ("machine_chng_3", lambda b, m, p: psspy.machine_chng_3(b, m, [_i] * 6, [p] + [_f] * 16)),
        ("machine_chng_4", lambda b, m, p: psspy.machine_chng_4(b, m, [_i] * 6, [p] + [_f] * 16, _s)),
    ]


def set_machine_p(bus, mid, p):
    global _WORKING_MACHINE_FUNCTION
    writers = _machine_writers()
    if _WORKING_MACHINE_FUNCTION is not None:
        writers = [w for w in writers if w[0] == _WORKING_MACHINE_FUNCTION]
    for name, write in writers:
        try:
            ierr = write(bus, mid, float(p))
        except Exception:
            continue
        value = get_machine_value(bus, mid, "P")
        if ierr == 0 and value is not None and close_enough(value, p):
            _WORKING_MACHINE_FUNCTION = name
            return
    raise RuntimeError("Could not change the output of machine %s id %s" % (bus, mid))


def random_dispatch(p_base, p_max, factor, spread, rng):
    """New MW outputs for the dispatchable machines.

    * total output = factor x (total base output), so generation follows the load level
    * each machine's share is multiplied by a random number in [1 - spread, 1 + spread]
    * outputs stay within [0, p_max] (p_max None = no limit); any excess is shared
      among the machines that still have room
    """
    n = len(p_base)
    target = factor * sum(p_base)
    weights = [pb * rng.uniform(1.0 - spread, 1.0 + spread) for pb in p_base]
    total_w = sum(weights)
    p = [target * w / total_w for w in weights]
    hi = [float("inf") if m is None else m for m in p_max]
    for _ in range(100):
        p = [min(x, h) for x, h in zip(p, hi)]
        deficit = target - sum(p)
        free = [j for j in range(n) if p[j] < hi[j] - 1e-9]
        if deficit < 1e-6 or not free:
            break
        share = sum(p[j] for j in free)
        for j in free:
            p[j] += deficit * p[j] / share
    return p


def solve_power_flow():
    # Full Newton-Raphson: tap/area/phase-shift adjustments off, dc taps and switched
    # shunts on, var limits applied automatically
    psspy.fnsl([0, 0, 0, 1, 1, 0, 99, 0])        # start from the case voltages
    if psspy.solved() != 0:
        psspy.fnsl([0, 0, 0, 1, 1, 1, 99, 0])    # retry from a flat start
    return psspy.solved() == 0


def voltage_range():
    try:
        ierr, v = psspy.abusreal(-1, 1, "PU")
        v = first_list(v)
        if ierr == 0 and v:
            return min(v), max(v)
    except Exception:
        pass
    return None, None


def convert_and_save(path):
    # Prepare the case for dynamics, exactly as for your earlier operating points
    psspy.cong(0)
    psspy.conl(0, 1, 1, [0, 0], LOAD_CONVERSION)
    psspy.conl(0, 1, 2, [0, 0], LOAD_CONVERSION)
    psspy.conl(0, 1, 3, [0, 0], LOAD_CONVERSION)
    psspy.ordr(0)
    psspy.fact()
    psspy.tysl(0)
    ierr = psspy.save(path)
    if ierr != 0:
        raise RuntimeError("Could not save %s (ierr=%s)" % (path, ierr))


# =============================================================================
# STAGE 1: OPERATING POINTS
# =============================================================================

def stage1_operating_points():
    print("\n" + "=" * 70)
    print("STAGE 1 - operating points: %d load levels x %d dispatches = %d"
          % (len(LOAD_LEVELS), N_DISPATCH, len(LOAD_LEVELS) * N_DISPATCH))
    print("=" * 70)
    os.makedirs(SAV_FOLDER, exist_ok=True)

    open_base_case()
    loads = list_loads()
    machines = [m for m in list_machines() if machine_in_service(*m)]
    swing = [m for m in machines if is_swing_bus(m[0])]
    if len(swing) != 1:
        raise RuntimeError("Expected exactly one swing (type 3) machine, found: %s" % swing)
    swing = swing[0]

    base_load = {ld: get_load(*ld) for ld in loads}
    base_p = {m: get_machine_value(m[0], m[1], "P") for m in machines}
    dispatchable = [m for m in machines if m != swing and (base_p[m] or 0.0) > 0.0]
    p_max = {m: usable_pmax(get_machine_value(m[0], m[1], "PMAX"), base_p[m] or 0.0) for m in machines}

    total_base_load = sum(v[0] + v[2] + v[4] for v in base_load.values())
    print("Loads found          :", len(loads), "(total %.1f MW at base)" % total_base_load)
    print("Machines in service  :", len(machines))
    print("Swing machine        : bus %s id %s (absorbs losses and mismatch)" % swing)
    print("Randomly dispatched  :", [m[0] for m in dispatchable])

    fieldnames = (["OP_ID", "Load_Level", "Dispatch", "Attempts", "Status", "SAV_File",
                   "Total_Load_MW", "Swing_MW", "Vmin_pu", "Vmax_pu"]
                  + ["P_%s_%s" % (b, str(m).strip()) for b, m in machines])
    finished = {int(r["OP_ID"]) for r in read_rows(OP_TABLE) if r["Status"] == "ok"}

    op_id = 0
    for level in LOAD_LEVELS:
        factor = level / 100.0
        for d in range(1, N_DISPATCH + 1):
            op_id += 1
            sav = os.path.join(SAV_FOLDER, "OP%02d_load%d_dispatch%d.sav" % (op_id, level, d))
            if op_id in finished and os.path.exists(sav):
                print("OP%02d already done - skipped" % op_id)
                continue

            rng = random.Random(SEED * 1000 + op_id)   # reproducible for every OP
            ok = False
            for attempt in range(1, MAX_TRIES + 1):
                open_base_case()
                for ld in loads:
                    set_load(ld[0], ld[1], [v * factor for v in base_load[ld]])
                new_p = random_dispatch([base_p[m] for m in dispatchable],
                                        [p_max[m] for m in dispatchable],
                                        factor, DISPATCH_SPREAD, rng)
                for m, p in zip(dispatchable, new_p):
                    set_machine_p(m[0], m[1], p)

                if not solve_power_flow():
                    continue
                swing_p = get_machine_value(swing[0], swing[1], "P")
                if swing_p is None or swing_p < 0.0:
                    continue
                if p_max[swing] is not None and swing_p > p_max[swing]:
                    continue
                ok = True
                break

            row = {"OP_ID": op_id, "Load_Level": level, "Dispatch": d, "Attempts": attempt}
            if not ok:
                row["Status"] = "failed"
                append_row(OP_TABLE, row, fieldnames)
                log_error("OP%02d (load %d %%, dispatch %d): no converged load flow in %d tries"
                          % (op_id, level, d, MAX_TRIES))
                continue

            vmin, vmax = voltage_range()
            for b, m in machines:
                value = get_machine_value(b, m, "P")
                row["P_%s_%s" % (b, str(m).strip())] = None if value is None else round(value, 2)
            convert_and_save(sav)

            row.update({
                "Status": "ok",
                "SAV_File": os.path.basename(sav),
                "Total_Load_MW": round(total_base_load * factor, 1),
                "Swing_MW": round(swing_p, 2),
                "Vmin_pu": None if vmin is None else round(vmin, 4),
                "Vmax_pu": None if vmax is None else round(vmax, 4),
            })
            append_row(OP_TABLE, row, fieldnames)
            print("OP%02d  load %3d %%  dispatch %d  ok after %d try/tries  swing = %.1f MW"
                  % (op_id, level, d, attempt, swing_p))
            if vmin is not None and (vmin < 0.9 or vmax > 1.1):
                print("      warning: bus voltages %.3f - %.3f pu" % (vmin, vmax))


# =============================================================================
# STAGE 2: DYNAMIC SIMULATIONS
# =============================================================================

_TIME_STEP_WARNED = False


def set_time_step():
    global _TIME_STEP_WARNED
    if not DELT:
        return
    try:
        ierr = psspy.dynamics_solution_param_2([_i] * 8, [_f, _f, DELT, _f, _f, _f, _f, _f])
    except Exception as e:
        ierr = e
    if ierr != 0 and not _TIME_STEP_WARNED:
        print("WARNING: could not set DELT = %s s; the PSS(R)E default step is used." % DELT)
        _TIME_STEP_WARNED = True


def run_one_simulation(sav, out_path, from_bus, to_bus, cycles):
    clear_time = FAULT_TIME + cycles / FREQ

    ierr = psspy.case(sav)
    if ierr != 0:
        raise RuntimeError("could not open %s (ierr=%s)" % (sav, ierr))
    ierr = psspy.dyre_new_2([1, 1, 1, 1], DYR_FILE)
    if ierr != 0:
        raise RuntimeError("could not read the dyr file (ierr=%s)" % ierr)
    set_time_step()
    psspy.set_freq_relay_v_thresh(0.01)
    psspy.set_relang(1, REFERENCE_MACHINE[0], REFERENCE_MACHINE[1])

    # Same channels, same order as before:
    #   channels 1-10 = machine rotor angles, then machine speeds, then bus voltages
    psspy.chsb(0, 1, [-1, -1, -1, 1, 1, 0])
    psspy.chsb(0, 1, [-1, -1, -1, 1, 7, 0])
    psspy.chsb(0, 1, [-1, -1, -1, 1, 13, 0])

    strt_ierr = psspy.strt_2([1, 0], out_path)
    psspy.run(1, FAULT_TIME, 100, 1, 10)

    if FAULT_END == "from":
        fault_bus, other_bus = from_bus, to_bus
    else:
        fault_bus, other_bus = to_bus, from_bus
    ierr = psspy.dist_branch_fault(fault_bus, other_bus, "1", 1, 345.0, [0.0, -0.2E+10])
    if ierr != 0:
        raise RuntimeError("dist_branch_fault failed (ierr=%s)" % ierr)

    psspy.run(1, clear_time, 100, 1, 10)

    ierr = psspy.dist_clear_fault(1)
    if ierr != 0:
        raise RuntimeError("dist_clear_fault failed (ierr=%s)" % ierr)
    if TRIP_LINE:
        ierr = psspy.dist_branch_trip(from_bus, to_bus, "1")
        if ierr != 0:
            raise RuntimeError("dist_branch_trip failed (ierr=%s)" % ierr)

    psspy.run(1, END_TIME, 100, 1, 10)
    return strt_ierr, clear_time, fault_bus


def stage2_simulations():
    n_ops = len(LOAD_LEVELS) * N_DISPATCH
    per_op = len(LINES) * len(CLEAR_CYCLES)
    print("\n" + "=" * 70)
    print("STAGE 2 - simulations: %d OPs x %d lines x %d clearing times = %d"
          % (n_ops, len(LINES), len(CLEAR_CYCLES), n_ops * per_op))
    print("=" * 70)
    os.makedirs(OUT_FOLDER, exist_ok=True)

    ops = {}
    for r in read_rows(OP_TABLE):
        if r["Status"] == "ok":
            ops[int(r["OP_ID"])] = r
    missing = [k for k in range(1, n_ops + 1) if k not in ops]
    if missing:
        print("WARNING: operating points missing (their simulations are skipped):", missing)

    finished = {int(r["OUT_Number"]) for r in read_rows(SIM_TABLE) if r["Status"] == "ok"}
    fieldnames = ["OUT_File", "OUT_Number", "OP_ID", "Load_Level", "Dispatch",
                  "From_Bus", "To_Bus", "Fault_Bus", "Clear_Cycles", "Fault_Duration",
                  "Fault_Time", "Clear_Time", "End_Time", "Line_Tripped", "strt_ierr",
                  "Status", "Run_Seconds"]

    total = n_ops * per_op
    t_start = time.time()
    n_run = 0
    for op_id in range(1, n_ops + 1):
        if op_id not in ops:
            continue
        op = ops[op_id]
        sav = os.path.join(SAV_FOLDER, op["SAV_File"])
        for li, (fb, tb) in enumerate(LINES):
            for ci, cycles in enumerate(CLEAR_CYCLES):
                # Fixed numbering: OUT number depends only on (OP, line, clearing time)
                sim_no = (op_id - 1) * per_op + li * len(CLEAR_CYCLES) + ci + 1
                if sim_no in finished:
                    continue
                out_name = "Out%d.out" % sim_no
                t0 = time.time()
                row = {"OUT_File": out_name, "OUT_Number": sim_no, "OP_ID": op_id,
                       "Load_Level": op["Load_Level"], "Dispatch": op["Dispatch"],
                       "From_Bus": fb, "To_Bus": tb, "Clear_Cycles": cycles,
                       "Fault_Duration": round(cycles / FREQ, 6), "Fault_Time": FAULT_TIME,
                       "End_Time": END_TIME, "Line_Tripped": int(TRIP_LINE)}
                try:
                    strt_ierr, clear_time, fault_bus = run_one_simulation(
                        sav, os.path.join(OUT_FOLDER, out_name), fb, tb, cycles)
                    row.update({"Fault_Bus": fault_bus, "Clear_Time": round(clear_time, 6),
                                "strt_ierr": strt_ierr, "Status": "ok"})
                except Exception as e:
                    row.update({"Status": "error: %s" % e})
                    log_error("%s (OP%02d, line %d-%d, %d cycles): %s" % (out_name, op_id, fb, tb, cycles, e))
                row["Run_Seconds"] = round(time.time() - t0, 2)
                append_row(SIM_TABLE, row, fieldnames)
                n_run += 1
                print("[%d/%d] %s  OP%02d  line %d-%d  %d cycles  %s  (%.1f s)"
                      % (sim_no, total, out_name, op_id, fb, tb, cycles, row["Status"], row["Run_Seconds"]))

    print("\nStage 2 finished: %d simulations run in %.1f min" % (n_run, (time.time() - t_start) / 60))


# =============================================================================
# MAIN
# =============================================================================

os.makedirs(WORK_FOLDER, exist_ok=True)
if QUIET:
    try:
        psspy.progress_output(6, "", [0, 0])
    except Exception:
        pass

if RUN_STAGE_1:
    stage1_operating_points()
if RUN_STAGE_2:
    stage2_simulations()

ok_sims = [r for r in read_rows(SIM_TABLE) if r["Status"] == "ok"]
print("\n" + "=" * 70)
print("DONE")
print("Operating points :", OP_TABLE)
print("Simulations      :", SIM_TABLE, "(%d successful rows)" % len(ok_sims))
print("OUT files        :", OUT_FOLDER)
if os.path.exists(ERROR_LOG):
    print("Some steps failed - see", ERROR_LOG)
print("Next step: run Extract_Dataset_All_Cycles.py")
print("=" * 70)
