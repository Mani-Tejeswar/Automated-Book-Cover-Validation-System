# API Reference Document

This API reference details the FastAPI endpoints exposed on port `5001`.

---

## 1. Health Check

* **Endpoint**: `/health`
* **Method**: `GET`
* **Description**: Returns the active status of the service, system health, and database sizes. Used by n8n and the React dashboard.
* **Response Payload (`application/json`)**:
  ```json
  {
    "status": "ok",
    "service": "BookLeaf Cover Validator",
    "version": "1.0.0",
    "timestamp": "2026-06-08T18:31:00.123456+00:00",
    "results_in_store": 12
  }
  ```

---

## 2. Validate Cover File

* **Endpoint**: `/validate`
* **Method**: `POST`
* **Content-Type**: `multipart/form-data`
* **Description**: Receives a cover file upload (PDF or PNG), extracts text, evaluates margins, creates visual annotations, and returns a detailed status check.
* **Request Parameters**:
  * `file`: (Binary) The cover file (PDF, PNG, JPG).
  * `author_name`: (String, Optional, Default: `"Author"`) Author name for email formatting.
  * `author_email`: (String, Optional, Default: `""`) Author email.
* **Success Response (`application/json` - status 200)**:
  ```json
  {
    "isbn": "9789373145068",
    "filename": "9789373145068_TaintedByEmotion.png",
    "author_name": "Ojal Jain",
    "author_email": "ojal@example.com",
    "status": "REVIEW NEEDED",
    "confidence_score": 75.0,
    "detection_timestamp": "2026-06-08 18:30 UTC",
    "total_text_blocks": 5,
    "front_cover_blocks": 3,
    "issues_count": 1,
    "issues": [
      {
        "text": "Award",
        "confidence": 0.98,
        "bbox": [[719, 729], [765, 729], [765, 743], [719, 743]],
        "xmin": 719,
        "xmax": 765,
        "ymin": 729,
        "ymax": 743,
        "type": "BADGE_OVERLAP",
        "severity": "CRITICAL",
        "detail": "Text \"Award\" extends into the badge zone. Bottom edge at y=743px exceeds the badge boundary at y=741px."
      }
    ],
    "correction_instructions": "Step 1 [CRITICAL — Badge Zone Overlap]: The text \"Award\" is overlapping with the badge area at the bottom of the front cover...",
    "email_body": "Dear Ojal Jain,\n\nThank you for submitting your book cover...",
    "annotated_image_url": "http://localhost:5001/static/annotated_9789373145068.png",
    "image_dimensions": {
      "width": 983,
      "height": 782
    },
    "cover_geometry": {
      "fc_x_start": 494.2,
      "badge_y": 741.5,
      "safe_x_min": 505.8,
      "safe_x_max": 971.5,
      "safe_y_min": 11.5
    }
  }
  ```

---

## 3. Retrieve Live Dashboard Feed

* **Endpoint**: `/samples`
* **Method**: `GET`
* **Description**: Returns all processed cover reports stored in memory (keeps the last 100 runs). Used by the dashboard's history column.
* **Success Response (`application/json`)**:
  ```json
  {
    "total": 2,
    "results": [
      { "isbn": "9789373145068", "status": "REVIEW NEEDED", "...": "..." },
      { "isbn": "9789898652364", "status": "PASS", "...": "..." }
    ]
  }
  ```

---

## 4. Get Result by ISBN

* **Endpoint**: `/results/{isbn}`
* **Method**: `GET`
* **Description**: Look up the layout analysis details for a specific ISBN.
* **Response**: Returns the single validation JSON report or a `404 Not Found` if no cover has been validated under that ISBN.
