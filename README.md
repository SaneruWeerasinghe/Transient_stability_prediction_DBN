# Transient Stability Assessment of the IEEE 39-Bus System using a Deep Belief Network

Predicting, **0.42 s (21 cycles) after a fault is cleared**, whether the IEEE 39-bus (New England) system will stay in synchronism, using rotor-angle trajectories from PSS®E and a Deep Belief Network (DBN).

Mini project by **M.T.L. Munasinghe** and **W.N.A.D.S.K. Weerasinghe**.
Method based on R. Zhang, J. Wu, B. Li and Y. Lu, *“Transient Stability Prediction of Power Systems Based on Deep Belief Networks”*, IEEE, 2018.

![Methodology](images/methodology.png)

---

## Results at a glance

| | Value |
|---|---|
| Final model | DBN **27-64-64-2** (2 RBM layers + softmax) |
| Prediction instant | 21 cycles = 0.42 s after fault clearing (50 Hz) |
| 4-fold cross-validation accuracy | **99.51 ± 0.25 %** |
| Held-out test accuracy (874 unseen cases) | **99.43 %** |
| Stable / unstable recall (test) | 99.75 % / 99.17 % |
| Missed instabilities / false alarms (test) | 4 of 480 / 1 of 394 |
| ROC-AUC (test) | 1.00 |
| Prediction time | ≈ 0.6 ms per case (DBN + scaling) |

![Cross-validation table](images/training/cv_results_table.png)
![Confusion matrix and ROC](images/training/confusion_matrix_and_roc.png)

---

## Workflow

```mermaid
flowchart LR
    A[IEEE 39-bus case<br/>RAW + DYR] --> B[01 Dataset generation<br/>PSS®E dynamic simulations]
    B --> C[.out files<br/>rotor angles ANGL]
    C --> D[02 Feature extraction<br/>27 cluster features at 21 cycles]
    D --> E[CSV dataset<br/>+ 360° stability label]
    E --> F[03 Model training<br/>Colab notebook]
    F --> G[dbn_tsa_params.npz<br/>trained DBN + scaler]
    G --> H[04 Real-time interface<br/>simulate, predict, compare]
```

### Step 1 — Generate the dataset (PSS®E) · `01_dataset_generation/`
- `Dataset_Creation.py`: runs the IEEE 39-bus simulations in PSS®E 36.6 (psspy).
  - 11 load levels (70–107 %), bus faults (with / without bus trip), line faults (with / without line trip), generator trips, load disconnections.
  - Fault durations 0.1 / 0.2 / 0.3 / 0.5 s, fault at t = 1.0 s, 10 s simulation, rotor angles relative to Gen 31.
  - **5,863 cases** in total.
- `Dataset_Creation_Paper.py`: an alternative generator following the paper’s random-dispatch operating points (resumable).

### Step 2 — Extract the 27 features · `02_feature_extraction/`
- `cluster_features.py`: computes the **27 trajectory-cluster features** from the 10 rotor angles in each `.out` file and writes them to a CSV with the stability label.
- `cluster_features_excel_timing.py`: same features, but reads each case’s own fault-clearing time; it reads each `.out` file, finds the sample 21 cycles after clearing and computes the **27 trajectory-cluster features** (position F1–F9, gradient F10–F15, curvature F16–F21, acceleration F22–F27), plus the label (unstable if the largest angle difference exceeds 360°).
- `Extract_Dataset_All_Cycles.py`: builds datasets for every odd cycle count 1–81, used for the accuracy-vs-cycles study.
- Feature definitions and equations: [`docs/27_Features_Table.docx`](docs/27_Features_Table.docx) and the image below.

![27 features](images/training/27_features_equations.png)

### Step 3 — Train the DBN (Google Colab) · `03_model_training/`
Main notebook: **`DBN_Transient_Stability_Final.ipynb`**

1. Load libraries, upload `cluster_features_21cycles.csv`.
2. Data checks: no missing / infinite values; **1,496 duplicates removed → 4,367 cases** (2,399 unstable, 1,968 stable).
3. Feature analysis: skewness, univariate ROC-AUC, correlation.
4. Preprocessing: **signed-log** sign(x)·ln(1+|x|) → **min-max [0, 1]**, inside a scikit-learn Pipeline (fitted on training data only).
5. Stratified **80 / 20 split** (874 test cases never used for tuning) and **stratified 4-fold CV** on the rest.
6. RBM epochs by the **elbow method** on reconstruction RMSE → **28 epochs**.
7. DBN training in two stages:
   - **Pre-training**: greedy layer-wise RBMs, CD-1, momentum, weight decay (no labels).
   - **Fine-tuning**: softmax output, back-propagation with Adam, cross-entropy, L2, early stopping (10 % validation, patience 40).
8. Baseline (paper settings, 27-40-40-2): CV 99.23 %.
9. **Grid search**: 96 combinations × 4 folds → best 64-64 hidden, RBM lr 0.5, momentum 0.9, RBM batch 64, fine-tune lr 0.003.
10. Final test on the held-out set, timing, and export of **`dbn_tsa_params.npz`** (parity-checked against the notebook model).

Other notebooks: `DBN_Accuracy_vs_Cycles.ipynb` (accuracy for 1–81 cycles) and `DBN_Transient_Stability_RotorAngles.ipynb` (raw rotor angles as inputs, for comparison).

| Elbow (RBM epochs) | Fine-tuning loss per fold |
|---|---|
| ![](images/training/rbm_elbow_epochs.png) | ![](images/training/finetuning_loss_curves.png) |

| Skewed raw features | MinMax vs signed-log + MinMax |
|---|---|
| ![](images/training/feature_skew_histograms.png) | ![](images/training/minmax_vs_signedlog.png) |

**Accuracy vs prediction time** — accuracy rises quickly and levels off after about 20 cycles; 21 cycles balances accuracy and warning time:

![Accuracy vs cycles](images/training/accuracy_vs_cycles.png)

### Step 4 — Real-time simulate-and-predict interface · `04_realtime_interface/`
![Interface](images/interface/interface_unstable_bus16_0p2s.png)

- `TSA_DBN_Interface.py`: desktop GUI (Tkinter + Matplotlib). A **DBN model** selector switches between the main model (27 cluster features at 21 cycles) and an optional second model (raw rotor angles at 33 cycles).
- `Simulate_and_Predict_IEEE39.py`: the engine (PSS®E simulation, feature extraction, DBN prediction, timing, logging). Can also be run on its own.
- `tsa_realtime_predict.py`: standalone predictor for an existing `.out` file.
- `Single_Simulation_IEEE39.py`: simulation only (no prediction).

What the interface does:
1. Choose the DBN model, load level (40–110 %), event type, bus / line, fault duration (0.01–1.0 s) and simulation time.
2. PSS®E runs the case → rotor angles → 27 features at 21 cycles → DBN prediction.
3. Shows the prediction (green STABLE / red UNSTABLE) with probabilities, the **simulated outcome** (360° rule) with a correct / wrong check, the warning time, a timing breakdown, the rotor-angle plot, run history and PSS®E messages.

| Stable case, correct | Unstable case, correct |
|---|---|
| ![](images/interface/stable_correct_bus16.png) | ![](images/interface/interface_unstable_bus16_0p2s.png) |

Typical timing: PSS®E simulation 0.2–0.4 s, reading the `.out` file ≈ 0.08 s, features ≈ 0.4 ms, DBN ≈ 0.25 ms.

---

## How to run

### Requirements
- **PSS®E 36.6 (Xplore or licensed)** with Python 3 (`psspy`, `dyntools`) — Windows.
- Python packages: see [`requirements.txt`](requirements.txt).
- IEEE 39-bus case files, included in [`ieee39_case/`](ieee39_case): `IEEE39BusPowerSystemLoadInterptible.raw` (network and power flow) and `IEEE39BusPowerSystem.dyr` (GENROU generators, IEEET1 exciters, TGOV1 governors).

### Quick start
1. **Dataset**: edit the RAW / DYR / output paths at the top of `01_dataset_generation/Dataset_Creation.py` and run it from PSS®E or a Python that can import `psspy`.
2. **Features**: set the `.out` folder, `FREQUENCY = 50` and `TARGET_CYCLES = 21` in `02_feature_extraction/cluster_features_excel_timing.py`, run it to get `cluster_features_21cycles.csv`.
3. **Training**: open `03_model_training/DBN_Transient_Stability_Final.ipynb` in Google Colab, run all cells, upload the CSV when asked (the dataset used is included: `data/cluster_features_21cycles.csv`), download `dbn_tsa_params.npz` at the end and place it in `models/` (the trained model used for the results above is already included there).
4. **Interface**: keep `TSA_DBN_Interface.py` and `Simulate_and_Predict_IEEE39.py` in the same folder, then
   ```bash
   python TSA_DBN_Interface.py
   ```
   Under **Files**, select the RAW, DYR and `models/dbn_tsa_params.npz` (paths are remembered). The rotor-angle model (`dbn_tsa_bundle.pkl`) is optional and not included.

> The scripts contain the authors' Windows paths (e.g. `D:\...\ieee39 bus\...`, `C:\Program Files\PTI\PSSE36\...`). Change `RAW_FILE`, `DYR_FILE`, `OUTPUT_FOLDER` and `MODEL_PATH` at the top of `Simulate_and_Predict_IEEE39.py` to your own folders, or pick the files in the interface.

---

## Repository structure

```
ieee39_case/             IEEE 39-bus PSS®E case: .raw and .dyr
01_dataset_generation/   PSS®E simulation scripts (dataset creation)
02_feature_extraction/   27-feature extraction from .out files
03_model_training/       Colab notebooks (final DBN, accuracy vs cycles, rotor-angle inputs)
04_realtime_interface/   GUI, simulate-and-predict engine, standalone predictor
images/                  methodology, training figures, interface screenshots
docs/                    27-feature table (Word)
models/                  trained DBN (dbn_tsa_params.npz, 27-64-64-2)
data/                    cluster_features_21cycles.csv (5,863 cases × 27 features + label)
```

---

## Limitations and future work
- **Fixed fault durations** (0.1 / 0.2 / 0.3 / 0.5 s) give few cases near each fault’s critical clearing time, so borderline cases are harder. Example found with the interface: a bus 2 fault cleared at 0.26 s (107 % load) was predicted stable but lost synchronism at 2.57 s.

  ![Limitation example](images/interface/limitation_bus2_0p26s.png)
- **Slow, multi-swing instabilities** that develop after the 0.42 s window can be missed.
- **Clean simulated data**: no PMU noise, delay or missing samples; one system and topology.
- **Future work**: sample clearing times around the CCT, time-adaptive prediction (re-predict with a longer window when unsure), training with PMU noise, comparison with SVM / random forest, larger systems.

---

## Reference
R. Zhang, J. Wu, B. Li and Y. Lu, “Transient Stability Prediction of Power Systems Based on Deep Belief Networks,” IEEE, 2018.
