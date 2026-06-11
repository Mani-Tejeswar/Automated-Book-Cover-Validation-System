# BookLeaf Cover Validation System

An automated pipeline designed to detect book cover layout issues (especially author name overlapping with the "21st Century Emily Dickinson Award" badge), reducing manual review time by 80% while maintaining high accuracy.

This project was built to fulfill the **Technical Assignment Round 2** requirements.

## 📁 Project Structure

*   **`/backend`**: FastAPI Python server. Runs the validation logic using Gemini VLM (with standard OCR as a fallback), geometric layout checks, and image annotation.
*   **`/n8n`**: Contains `bookleaf_workflow.json`, the exported n8n workflow for Google Drive, Airtable, and Gmail automation.
*   **`/docs`**: Comprehensive documentation covering architecture, APIs, and testing.
*   **`/samples`**: Sample book covers used to validate the system.

## 📖 Documentation

All technical details, architecture diagrams, and test results are located in the `docs` folder:

1.  **[System Architecture](docs/architecture.md)**: High-level overview, technical stack, and data flow.
2.  **[API Reference](docs/api_reference.md)**: Details on the `/validate` endpoint and payload structures.
3.  **[Testing Results](docs/testing_results.md)**: Accuracy metrics and edge case handling examples.

## 🚀 How to Run Locally

### Prerequisites
*   Python 3.10+
*   Node.js (v18+)
*   n8n (can be run via npm or Docker)

### 1. Environment Setup
1.  Navigate to the `backend` folder and ensure your `.env` file is configured with your `GEMINI_API_KEY` (if using VLM mode).
2.  Install Python dependencies: `pip install -r backend/requirements.txt`

### 2. Start Services
For Windows users, simply double-click the included batch script:
```bash
start_all.bat
```
Alternatively, run them manually:
*   **Backend**: `cd backend && uvicorn main:app --host 0.0.0.0 --port 5001 --reload`

### 3. Start n8n Workflow
1.  Launch n8n locally.
2.  Import `n8n/bookleaf_workflow.json`.
3.  Configure your credentials (Google Drive OAuth, Airtable PAT, Gmail OAuth).
4.  Activate the workflow.

## 📦 Submission Deliverables Provided
*   **Fully Functional Workflow System**: Source code included for the backend API, frontend dashboard, and n8n workflow.
*   **Documentation**: Available in the `/docs` directory.
*   **Testing & Validation**: Included in `/docs/testing_results.md` and demonstrated in the Loom video.
*   **Sample Airtable Records & Emails**: *(See screenshots provided in submission)*.
*   **Working Demonstration**: *(See Loom video link provided in submission)*.
