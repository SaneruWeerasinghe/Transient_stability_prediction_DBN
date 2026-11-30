# Trained model

Place `dbn_tsa_params.npz` here (exported by the last cell of `03_model_training/DBN_Transient_Stability_Final.ipynb`).

It contains the DBN weights and biases (27-64-64-2), the signed-log flag and the min-max scaler parameters,
and is loaded by `04_realtime_interface/Simulate_and_Predict_IEEE39.py` and `tsa_realtime_predict.py`.
