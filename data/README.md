# Data

`cluster_features_21cycles.csv` - the dataset used to train the final model.

- 5,863 PSS(R)E cases (3,186 unstable, 2,677 stable)
- Columns: `OUT_Number`, `Fault_Duration`, `Fault_Clear_Time`, `Target_Time`, `F1_Mean` ... `F27_Acceleration_Envelope_Height`, `Label`
- Features taken 21 cycles (0.42 s at 50 Hz) after fault clearing
- `Label`: 1 = stable, 0 = unstable (largest rotor-angle separation > 360 deg)

Raw PSS(R)E `.out` files are not stored in the repository (too large).
