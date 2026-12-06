# Activity Recognition — isolated ML experiment

A reproducible fitness-adjacent classification experiment using **real publicly available smartphone sensor data**. This experiment is intentionally **separate from the IronMetrics workout journal**: it does not train on the app's synthetic Demo Mode data, read private SQLite files, predict personal strength progression, or claim to recognize specific gym exercises.

## Dataset

[UCI Human Activity Recognition Using Smartphones](https://archive.ics.uci.edu/dataset/240/human+activity+recognition+using+smartphones), donated 2012, CC BY 4.0. Thirty participants completed six daily activities while carrying a waist-mounted smartphone. The original archive provides 561 engineered motion-sensor features and a **subject-disjoint** training/test split. The six target labels are walking, walking upstairs, walking downstairs, sitting, standing and lying — **not strength exercises**.

Source: Anguita et al., *A Public Domain Dataset for Human Activity Recognition Using Smartphones* (ESANN 2013). Follow attribution and dataset terms. Download the original **UCI HAR Dataset.zip** from UCI. Do **not** commit the dataset or extracted records to GitHub.

## Run locally (Python 3.12+)

From the repository root, activate your Python environment and run:

```bash
python -m pip install -e ".[ml,dev]"
python -m ml.activity_recognition --zip "path/to/UCI HAR Dataset.zip" --output ml/results/uci_har.json
python -m pytest -q
```

The script reads only known files inside the ZIP and never extracts untrusted paths onto disk. It reports held-out accuracy, macro-F1 and six-class confusion matrices for both a most-frequent-class baseline and a scaled logistic regression.

## Evaluation protocol

1. **Official person-disjoint train/test split**, not a random row split; a person's data never appears on both sides.
2. **Person-disjoint validation within the training set** to select regularization C from [0.1, 1.0, 10.0].
3. Standardization fitted inside the sklearn pipeline, not on all records in advance.
4. Refit the selected model on the full training split and evaluate the official test subjects only once.
5. Compare against a simple majority-class baseline. Use **macro-F1** because class-specific accuracy matters; examine the confusion matrix for similar classes.

The JSON output is generated from a genuine run; **no evaluation scores are hard-coded or claimed here**. Unit tests use small synthetic fixtures to verify the evaluation code, not to simulate a real benchmark.

## Why this is not yet a user-facing IronMetrics feature

The original UCI data comes from a 2012 waist-mounted Samsung smartphone setup and labels simple everyday activities. It cannot reliably identify bench press sets or assess fatigue or predict next week's 1RM. A production fitness-tracking model would need an appropriately labeled and independently validated gym dataset (ideally from the user's target device and population). This repository deliberately avoids those claims.

The complete UCI ZIP is relatively large; it is downloaded manually and kept local. `ml/results/` is gitignored to avoid publishing generated artifacts without review.
