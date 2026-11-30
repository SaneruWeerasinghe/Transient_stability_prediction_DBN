#PSS(R)E Xplore release 36.06.00

# Dynamic simulation file for IEEE 39-bus system with all faults and load disconnection
dyr_file = r"D:\Aca sem 7\Data analytics in power systems\ieee39 bus\IEEE39BusPowerSystem.dyr"

# ---------------------------------------------------------
# All transmission lines(34 lines)
# ---------------------------------------------------------

lines = [
    (1, 2),
    (1, 39),
    (2, 3),
    (2, 25),
    (3, 4),
    (3, 18),
    (4, 5),
    (4, 14),
    (5, 6),
    (5, 8),
    (6, 7),
    (6, 11),
    (7, 8),
    (8, 9),
    (9, 39),
    (10, 11),
    (10, 13),
    (13, 14),
    (14, 15),
    (15, 16),
    (16, 17),
    (16, 19),
    (16, 21),
    (16, 24),
    (17, 18),
    (17, 27),
    (21, 22),
    (22, 23),
    (23, 24),
    (25, 26),
    (26, 27),
    (26, 28),
    (26, 29),
    (28, 29)
]

# ---------------------------------------------------------
# Generator buses in IEEE 39-bus system
# ---------------------------------------------------------

gen_no = [30, 31, 32, 33, 34, 35, 36, 37, 38, 39]


# ---------------------------------------------------------
# Load buses in IEEE 39-bus system
# ---------------------------------------------------------

loadBuses = [3, 4, 7, 8, 12, 15, 16, 18, 20, 21, 23, 24, 25, 26, 27, 28, 29, 31, 39]

# ---------------------------------------------------------
# Transmission buses in IEEE 39-bus system
# ---------------------------------------------------------

fault_buses = [
    1, 2, 3, 4, 5, 6, 7, 8, 9, 10,
    11, 12, 13, 14, 15, 16, 17, 18, 19, 20,
    21, 22, 23, 24, 25, 26, 27, 28, 29
]

# ---------------------------------------------------------
# Load buses where loads are changed for different operating points 
# ---------------------------------------------------------

load_buses = [
    3, 4, 7, 8, 12, 15, 16, 18, 20,
    21, 23
]

# ---------------------------------------------------------
# Generator buses where dispatch is changed for different operating points 
# ---------------------------------------------------------

gen_buses = [30,  32, 33,  34, 35, 36]

_i, _f = psspy.getbatdefaults()

output_folder = r"D:\Aca sem 7\Data analytics in power systems\ieee39 bus\load change for operating points"

# ---------------------------------------------------------
# Percentages of load and generation to be used for creating different operating points
# ---------------------------------------------------------

percentages = [70, 75, 80, 85, 90, 95, 100, 102, 104, 106, 107] 

# ---------------------------------------------------------
# Fault durations
# ---------------------------------------------------------

fault_durations = [0.1, 0.2, 0.3, 0.5]

# =========================================================
# Generator Trip
# =========================================================

def run_generator_trip(sav_file, start_simulation_number):

    for simulation_number, gen in enumerate(gen_no,start=start_simulation_number):

        psspy.case(sav_file)
        psspy.dyre_new_2([1, 1, 1, 1],dyr_file)
        psspy.set_freq_relay_v_thresh(0.01)
        psspy.set_relang(1,31,r"""1""")
            
        psspy.chsb(0,1,[-1,-1,-1,1,1,0])
        psspy.chsb(0,1,[-1,-1,-1,1,7,0])
        psspy.chsb(0,1,[-1,-1,-1,1,13,0])
        
        # Output file
        output_file = output_folder + r"\Out" + str(simulation_number) + ".out"

    
        # Start simulation
        psspy.strt_2([1, 0],output_file)
        psspy.run(1,1.0,100,1,10)

        # Trip selected generator
        psspy.dist_machine_trip(gen,r"1")

        # Continue until 10 seconds
        psspy.run(1,10.0,100,1,10)

        print(
            "Completed simulation:",
            simulation_number,
            "Generator bus:",
            gen
        )


# ---------------------------------------------------------
# Function to run a simulation with a load disconnection
# ---------------------------------------------------------

def run_load_simulation(sav_file, start_simulation_number):

    for simulation_number, bus in enumerate(loadBuses, start=start_simulation_number):
        
        psspy.case(sav_file)
        psspy.dyre_new_2([1, 1, 1, 1],dyr_file)
        psspy.set_freq_relay_v_thresh(0.01)
        psspy.set_relang(1,31,r"""1""")
        
        psspy.chsb(0,1,[-1,-1,-1,1,1,0])
        psspy.chsb(0,1,[-1,-1,-1,1,7,0])
        psspy.chsb(0,1,[-1,-1,-1,1,13,0])

        output_file = output_folder + r"\Out" + str(simulation_number) + ".out"

        # Start dynamic simulation
        psspy.strt_2([1, 0],output_file)
        psspy.run(1,1.0,100,1,10)

        # Disconnect the selected load
        psspy.load_chng_4(bus,' 1', [0, _i, _i, _i], [_f] * 6)
        psspy.run(1,10.0,100,1,10)



# =========================================================
# Bus Fault with Disconnection
# =========================================================

def run_bus_fault_with_disconnection(fault_duration, sav_file, start_simulation_number):

    for simulation_number, bus in enumerate(fault_buses,start=start_simulation_number):

        psspy.case(sav_file)
        psspy.dyre_new_2([1, 1, 1, 1],dyr_file)
        psspy.set_freq_relay_v_thresh(0.01)
        psspy.set_relang(1,31,r"""1""")
    
        psspy.chsb(0,1,[-1,-1,-1,1,1,0])
        psspy.chsb(0,1,[-1,-1,-1,1,7,0])
        psspy.chsb(0,1,[-1,-1,-1,1,13,0])

        output_file = output_folder + r"\Out" + str(simulation_number) + ".out"

        # Start dynamic simulation
        psspy.strt_2([1, 0],output_file)
        psspy.run(1,1.0,100,1,10)

        # Apply 3-phase fault
        psspy.dist_3phase_bus_fault(bus,0,1,345.0,[0.0, -0.2E+10])

        fault_clear_time = 1.0 + fault_duration
        psspy.run(1,fault_clear_time,100,1,10)

        # Clear fault
        psspy.dist_clear_fault(1)

        # Trip/disconnect faulted bus
        psspy.dist_bus_trip(bus)

        # Continue until 10 seconds
        psspy.run(1,10.0,100,1,10)

        print("Completed:", output_file)


# =========================================================
# Bus Fault without Disconnection
# =========================================================

def run_bus_fault(fault_duration,sav_file,start_simulation_number):

    for simulation_number, bus in enumerate(fault_buses,start=start_simulation_number):

        # Load case and dynamic model
        psspy.case(sav_file)
        psspy.dyre_new_2([1, 1, 1, 1],dyr_file)
        psspy.set_freq_relay_v_thresh(0.01)
        psspy.set_relang(1,31,r"""1""")
    
        psspy.chsb(0,1,[-1,-1,-1,1,1,0])
        psspy.chsb(0,1,[-1,-1,-1,1,7,0])
        psspy.chsb(0,1,[-1,-1,-1,1,13,0])

        output_file = output_folder + r"\Out" + str(simulation_number) + ".out"

        # Start dynamic simulation
        psspy.strt_2([1, 0],output_file)
        psspy.run(1,1.0,100,1,10)
        
        # Apply 3-phase fault
        psspy.dist_3phase_bus_fault(bus,0,1,345.0,[0.0, -0.2E+10])

        # Run until fault clearing time
        fault_clear_time = 1.0 + fault_duration
        psspy.run(1,fault_clear_time,100,1,10)

        # Clear fault
        psspy.dist_clear_fault(1)

        # Continue until 10 seconds
        psspy.run(1,10.0,100,1,10)

        print(
            "Completed simulation:",
            simulation_number,
            "Bus:",
            bus,
            "Fault duration:",
            fault_duration
        )


# ---------------------------------------------------------
# Function to run one line-fault and tripping simulation
# ---------------------------------------------------------

def run_line_fault_with_tripping_simulation(fault_duration, sav_file, start_simulation_number):


    for simulation_number, (from_bus, to_bus) in enumerate(lines, start=start_simulation_number):
        
        psspy.case(sav_file)
        psspy.dyre_new_2([1, 1, 1, 1],dyr_file)
        psspy.set_freq_relay_v_thresh(0.01)
        psspy.set_relang(1,31,r"""1""")
        
        psspy.chsb(0,1,[-1,-1,-1,1,1,0])
        psspy.chsb(0,1,[-1,-1,-1,1,7,0])
        psspy.chsb(0,1,[-1,-1,-1,1,13,0])

        output_file = output_folder + r"\Out" + str(simulation_number) + ".out"

        # Start dynamic simulation
        psspy.strt_2([1, 0],output_file)
        psspy.run(1,1.0,100,1,10)

        # Apply three-phase fault to the line
        psspy.dist_branch_fault(from_bus,to_bus,r"""1""",1,345.0,[0.0, -0.2E+10])

        # Fault remains until fault_duration seconds
        fault_clear_time = 1.0 + fault_duration
        psspy.run(1,fault_clear_time,100,1,10)

        # Clear the fault and trip line
        psspy.dist_clear_fault(1)
        psspy.dist_branch_trip(from_bus,to_bus,r"""1""")
        psspy.run(1,10.0,100,1,10)
        


# ---------------------------------------------------------
# Function to run one line-fault without tripping simulation
# ---------------------------------------------------------


def run_line_fault_without_tripping_simulation(fault_duration, sav_file, start_simulation_number):
    
    for simulation_number, (from_bus, to_bus) in enumerate(lines, start=start_simulation_number):

        psspy.case(sav_file)
        psspy.dyre_new_2([1, 1, 1, 1],dyr_file)
        psspy.set_freq_relay_v_thresh(0.01)
        psspy.set_relang(1,31,r"""1""")
        
        psspy.chsb(0,1,[-1,-1,-1,1,1,0])
        psspy.chsb(0,1,[-1,-1,-1,1,7,0])
        psspy.chsb(0,1,[-1,-1,-1,1,13,0])

        output_file = output_folder + r"\Out" + str(simulation_number) + ".out"

        # Start dynamic simulation
        psspy.strt_2([1, 0],output_file)
        psspy.run(1,1.0,100,1,10)

        # Apply three-phase fault to the line
        psspy.dist_branch_fault(from_bus,to_bus,r"""1""",1,345.0,[0.0, -0.2E+10])

        # Fault remains until fault_duration seconds
        fault_clear_time = 1.0 + fault_duration
        psspy.run(1,fault_clear_time,100,1,10)

        # Clear the fault 
        psspy.dist_clear_fault(1)
        psspy.run(1,10.0,100,1,10)



# =========================================================
# Load/Generator change for different operating points
# =========================================================

def change_operating_point(load_buses, gen_buses, percentage):

    factor = percentage / 100.0

    # Adjust loads
    for bus in load_buses:

        ierr, mva = psspy.loddt2(bus, ' 1', 'MVA', 'NOM')

        if ierr != 0:
            print("Error reading load at bus", bus, "ierr =", ierr)
            continue

        PL = mva.real
        QL = mva.imag

        ierr, il = psspy.loddt2(bus, ' 1', 'IL', 'NOM')
        if ierr != 0:
            print("Error reading current load at bus", bus)
            continue

        IP = il.real
        IQ = il.imag

        ierr, yl = psspy.loddt2(bus, ' 1', 'YL', 'NOM')
        if ierr != 0:
            print("Error reading admittance load at bus", bus)
            continue

        YP = yl.real
        YQ = yl.imag

        psspy.load_chng_7(
            bus,
            ' 1',
            [_i, _i, _i, _i, _i, _i, _i],
            [
                PL * factor,
                QL * factor,
                IP * factor,
                IQ * factor,
                YP * factor,
                YQ * factor,
                _f,
                _f
            ],
            _s,
            _s
        )

    # Adjust generators
    for bus in gen_buses:

        ierr, PG = psspy.macdat(bus, '1', 'P')

        if ierr != 0:
            print("Error reading generator at bus", bus)
            continue

        psspy.machine_chng_2(
            bus,
            '1',
            [_i, _i, _i, _i, _i, _i],
            [
                PG * factor,
                _f, _f, _f, _f, _f,
                _f, _f, _f, _f, _f,
                _f, _f, _f, _f, _f, _f
            ]
        )

    print(
        "\nSystem load and generation adjusted to",
        percentage,
        "%"
    )
    
    
# =========================================================
# Calling the functions to create different operating points and run simulations for each operating point
# ========================================================= 

    
# for k, percentage in enumerate(percentages, start=1):
    
#     # Reload ORIGINAL RAW for each operating point
#     psspy.read(0,r"""D:\Aca sem 7\Data analytics in power systems\ieee39 bus\IEEE39BusPowerSystemLoadInterptible.raw""")
    
#     change_operating_point(load_buses, gen_buses, percentage)
#     output_file = output_folder + r"\IEEE39BusPowerSystemLoadInterptible_converted" +str(k)
#     psspy.fnsl([0,0,0,1,1,1,99,0])
#     psspy.cong(0)
#     psspy.conl(0,1,1,[0,0],[50.0,25.0,50.0,25.0])
#     psspy.conl(0,1,2,[0,0],[50.0,25.0,50.0,25.0])
#     psspy.conl(0,1,3,[0,0],[50.0,25.0,50.0,25.0])
#     psspy.save(output_file)
    
operating_points = [
    output_folder + r"\IEEE39BusPowerSystemLoadInterptible_converted1.sav",
    output_folder + r"\IEEE39BusPowerSystemLoadInterptible_converted2.sav",
    output_folder + r"\IEEE39BusPowerSystemLoadInterptible_converted3.sav",
    output_folder + r"\IEEE39BusPowerSystemLoadInterptible_converted4.sav",
    output_folder + r"\IEEE39BusPowerSystemLoadInterptible_converted5.sav",
    output_folder + r"\IEEE39BusPowerSystemLoadInterptible_converted6.sav",
    output_folder + r"\IEEE39BusPowerSystemLoadInterptible_converted7.sav",
    output_folder + r"\IEEE39BusPowerSystemLoadInterptible_converted8.sav",
    output_folder + r"\IEEE39BusPowerSystemLoadInterptible_converted9.sav",
    output_folder + r"\IEEE39BusPowerSystemLoadInterptible_converted10.sav",
    output_folder + r"\IEEE39BusPowerSystemLoadInterptible_converted11.sav"
]
        
        
simulation_number = 1387

for sav_file in operating_points:

    # # Generator trips: 10 simulations
    # run_generator_trip(sav_file, simulation_number)
    # simulation_number += len(gen_no)

    # Bus faults with disconnection
    # for fault_duration in fault_durations:
    #     run_bus_fault_with_disconnection(fault_duration, sav_file, simulation_number)
    #     simulation_number += len(fault_buses)

    # Bus faults without disconnection
    for fault_duration in fault_durations:
        run_bus_fault(fault_duration, sav_file, simulation_number)
        simulation_number += len(fault_buses)

    # # Line faults with tripping
    # for fault_duration in fault_durations:
    #     run_line_fault_with_tripping_simulation(fault_duration, sav_file, simulation_number)
    #     simulation_number += len(lines)

    # # Line faults without tripping
    # for fault_duration in fault_durations:
    #     run_line_fault_without_tripping_simulation(fault_duration, sav_file, simulation_number)
    #     simulation_number += len(lines)

    # # Load disconnection
    # run_load_simulation(sav_file, simulation_number)
    # simulation_number += len(loadBuses)