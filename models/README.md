# Trained model

`dbn_tsa_params.npz` - the final DBN (27-64-64-2) exported by the last cell of
`03_model_training/DBN_Transient_Stability_Final.ipynb`.

Contents: `W0..W2`, `b0..b2` (weights and biases), `signed_log` flag, `scaler_scale`,
`scaler_min`, `feature_range` (min-max scaler), `classes` [0 = unstable, 1 = stable]
and `features` (the 27 feature names, in order).

Loaded by `04_realtime_interface/Simulate_and_Predict_IEEE39.py` (TSAModel) and the interface.
