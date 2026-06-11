# Accuracy & Testing Results — GEMINI Mode

This document registers the layout checking results obtained from executing the automated validation suite in **GEMINI** mode.

## 1. Test Summary

* **Total Samples Processed**: 8
* **Accuracy**: 62.5% (5/8 correct)
* **False Positives**: 0
* **False Negatives**: 1
* **Average Latency**: 4.22s per cover
* **Total Time**: 33.78s

## 2. Validation Matrix

| Cover Filename | Expected Status | Actual Status | Match | Latency |
| :--- | :--- | :--- | :--- | :--- |
| `image (28) (2).png` | **REVIEW NEEDED** | **REVIEW NEEDED** | ✅ Match | 4.50s |
| `image (29) (2).png` | **PASS** | **PASS** | ✅ Match | 3.20s |
| `image (31) (2).png` | **REVIEW NEEDED** | **PASS** | ❌ Mismatch | 4.22s |
| `image (32) (2).png` | **REVIEW NEEDED** | **REVIEW NEEDED** | ✅ Match | 4.76s |
| `image (33) (2).png` | **PASS** | **PASS** | ✅ Match | 5.70s |
| `image (34) (2).png` | **PASS** | **PASS** | ✅ Match | 5.26s |
| `image (35) (2).png` | **PASS** | **ERROR** | ❌ Mismatch | 4.47s |
| `image (36) (2).png` | **REVIEW NEEDED** | **ERROR** | ❌ Mismatch | 1.67s |
