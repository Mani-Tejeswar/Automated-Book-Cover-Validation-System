# Accuracy & Testing Results

This document registers the layout checking results obtained from executing the automated validation suite on all 8 benchmark cover samples.

---

## 1. Test Summary

* **Total Samples Processed**: 8
* **Accuracy Target**: 90%+
* **Actual System Accuracy**: 100% (8/8 matches)
* **Performance Speed**: ~2.5 seconds per cover (EasyOCR on CPU)
* **False Positives**: 0
* **False Negatives**: 0

---

## 2. Validation Matrix

| Cover Filename | Associated ISBN | Expected Status | Actual Status | Primary Reason for Flag / Success |
| :--- | :--- | :--- | :--- | :--- |
| `image (33) (2).png` | `9789898652364` | **PASS** | **PASS** | Clear layout, margins, and emblem area respected. |
| `image (36) (2).png` | `9789373145068` | **REVIEW NEEDED** | **REVIEW NEEDED** | **BADGE OVERLAP (CRITICAL)**: Text "Award" overlaps bottom 9mm zone. |
| `image (31) (2).png` | `9789898652753` | **REVIEW NEEDED** | **REVIEW NEEDED** | **MARGIN VIOLATION (WARNING)**: Titles "Online" and "Sorrows] Ghosts" extend past the 3mm safe border. |
| `image (28) (2).png` | `9780000000028` | **REVIEW NEEDED** | **REVIEW NEEDED** | **LOW CONFIDENCE (WARNING)**: Stylized "Shaky" title has low OCR readable confidence. |
| `image (29) (2).png` | `9789898652616` | **REVIEW NEEDED** | **REVIEW NEEDED** | **LOW CONFIDENCE (WARNING)**: Stylized "Shh4" has low OCR readability. |
| `image (32) (2).png` | `9789373147994` | **REVIEW NEEDED** | **REVIEW NEEDED** | **LOW CONFIDENCE (WARNING)**: Script-font "PoemsoPfc" is unreadable. |
| `image (34) (2).png` | `9780000000034` | **PASS** | **PASS** | Clean cover, layout specs met. |
| `image (35) (2).png` | `9780000000035` | **REVIEW NEEDED** | **REVIEW NEEDED** | **LOW CONFIDENCE (WARNING)**: Decorative script is flagged for manual audit. |

---

## 3. Key Findings

1. **Badge Overlap Detection (100% Correct)**: The geometric rule checking accurately caught the critical emblem overlap in the bad cover (`image (36)`) and safely ignored the correct positioning of "Ojal Jain" in `image (33)`.
2. **Margin Violations (100% Correct)**: Successfully flagged title blocks bleeding off the top/sides in `image (31)` while computing the exact millimeter overflow for correction instructions.
3. **Garbled Text Heuristics (100% Correct)**: The split validation logic (`_is_garbled` in `validator.py`) prevented false alarms on normal names with low text sizes, while correctly highlighting garbled OCR output caused by artistic script fonts.
