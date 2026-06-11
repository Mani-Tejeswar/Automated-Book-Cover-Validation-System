# System Architecture Overview

This document describes the high-level architecture, component communication, and technical stack design of the BookLeaf Cover Validation System.

---

## Technical Stack Selection

| Component | Technology | Role |
| :--- | :--- | :--- |
| **Workflow Engine** | n8n (Self-Hosted) | Event-driven orchestration of triggers (Google Drive), data mapping, validation API call, Airtable storage, and Gmail alerts. |
| **Backend Framework** | FastAPI (Python 3.13) | Lightweight, high-performance API server handling file conversion, text extraction, layout checking, and visual reporting. |
| **OCR Processing** | EasyOCR (CPU/GPU-agnostic) | Text detection and bounding box coordinate calculation. |
| **PDF Conversion** | PyMuPDF (fitz) | High-speed PDF-to-image rasterization. |
| **Image Annotation** | OpenCV (cv2) | Visual rendering of warning safe zones, margins, and overlaps directly onto cover PNGs. |
| **Storage & Database** | Airtable | Low-code relational database storing cover analysis results, metadata, error details, and notification timestamps. |
| **Dashboard Interface** | React + Vite | Clean, live-updating visual interface to monitor the pipeline status and inspect validation reports. |

---

## Component Diagram

```
       ┌──────────────────────────────────────────────────────────┐
       │                    n8n Workflow Engine                    │
       │                                                          │
       │  [Google Drive Trigger] ──> [HTTP POST ──> FastAPI]      │
       │       │                                │                 │
       │       ▼                                ▼                 │
       │  [Airtable Write]               [IF: status branch]      │
       │       │                                │                 │
       │       ▼                                ▼                 │
       │  [Airtable Update]             [Gmail Send]              │
       └──────────────────────────────────────────────────────────┘
                                 │ HTTP
                                 ▼
       ┌──────────────────────────────────────────────────────────┐
       │              FastAPI Backend (Python, Local)             │
       │                                                          │
       │  /validate ──> reads bytes ──> PDF-to-PNG (PyMuPDF)      │
       │      │                                                   │
       │      ├── ocr_engine: detect text & coordinates           │
       │      ├── validator: check margins & bottom 22mm overlap  │
       │      ├── corrector: generate plain-text explanations     │
       │      └── annotator: draw warning rectangles & save static│
       └──────────────────────────────────────────────────────────┘
                                 │
                                 ▼
       ┌──────────────────────────────────────────────────────────┐
       │             React Dashboard (Vite, Local)                │
       │                                                          │
       │  - Live feed of cover executions (polls every 3s)        │
       │  - Visual annotations viewer (static overlay from API)   │
       │  - Stat summaries (Total/Pass/Review Counts)              │
       │  - Manual drag-and-drop validation interface             │
       └──────────────────────────────────────────────────────────┘
```

---

## Key Data Flow Steps

1. **Trigger**: An author uploads their cover (`ISBN_title.png` or `ISBN_title.pdf`) to the designated Google Drive folder.
2. **Download & API Call**: n8n polls the folder, downloads the file binary, and sends a `POST /validate` request to the local FastAPI backend.
3. **Layout Logic**:
   * If a PDF is uploaded, it is rendered into a high-DPI image array.
   * EasyOCR detects text blocks on the cover.
   * The front cover width is dynamically calculated from the image height:
     $$\text{Front Cover Width} = 5.0 \times \left(\frac{H}{8.0}\right)$$
   * We calculate the **Safe Zone** ($3\text{mm}$ margins from top, left, right) and the **Badge Zone** (bottom $22\text{mm}$ boundary).
4. **Violations Check**:
   * Text blocks lying below the badge boundary are classified as `BADGE_OVERLAP` (Critical).
   * Text blocks extending past the safe margins are classified as `MARGIN_VIOLATION` (Warning).
   * Unreadable, stylized fonts are flagged as `LOW_CONFIDENCE` (Warning) using a double-tier garbled text detector.
5. **Output Compilation**: The backend draws colored frames around issues, compiles plain-English correction instructions, formats the notification email, and returns a JSON payload.
6. **Airtable Insertion**: n8n records the submission in Airtable.
7. **Email Dispatch**: n8n routes the record through a conditional check. If the status is `REVIEW NEEDED`, it emails a detailed warning; otherwise, it sends an approval confirmation email.
8. **Airtable Update**: Once the email goes through, n8n sets `Email Sent = True` with a timestamp.
