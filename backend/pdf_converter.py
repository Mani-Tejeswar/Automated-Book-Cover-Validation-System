"""
pdf_converter.py — Convert PDF cover files to PNG images using PyMuPDF.

Why PyMuPDF?
  - Fast, no external dependencies (Poppler etc.)
  - High-quality rendering at custom DPI
  - Works entirely on CPU, no GPU needed
"""

import fitz  # PyMuPDF
import io
from PIL import Image
import numpy as np


def pdf_to_png(file_bytes: bytes, dpi: int = 200) -> np.ndarray:
    """
    Convert the first page of a PDF to a numpy array (RGB image).

    Args:
        file_bytes : Raw bytes of the PDF file
        dpi        : Render resolution. 200 DPI is sharp enough for OCR
                     without being too slow. (300 DPI is overkill for CPU.)

    Returns:
        numpy array of shape (H, W, 3) in RGB format — ready for EasyOCR
    """
    # Open the PDF from raw bytes (no temp file needed)
    doc = fitz.open(stream=file_bytes, filetype="pdf")

    if doc.page_count == 0:
        raise ValueError("PDF has no pages.")

    # We always process page 0 = the cover spread (Back | Spine | Front)
    page = doc[0]

    # Build a scaling matrix: 1 inch = 72 pts in PDF space
    # scale = dpi / 72 converts from PDF points to screen pixels
    scale = dpi / 72.0
    mat = fitz.Matrix(scale, scale)

    # Render the page to a pixel map
    pix = page.get_pixmap(matrix=mat, alpha=False)  # alpha=False = RGB only

    # Convert to PIL Image, then to numpy array for EasyOCR
    img_pil = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    img_array = np.array(img_pil)

    doc.close()
    return img_array


def png_bytes_to_array(file_bytes: bytes) -> np.ndarray:
    """
    Load a PNG (or any image) from raw bytes into a numpy array.
    Used when the uploaded file is already a PNG — no conversion needed.

    Returns:
        numpy array of shape (H, W, 3) in RGB format
    """
    img_pil = Image.open(io.BytesIO(file_bytes)).convert("RGB")
    return np.array(img_pil)


def array_to_png_bytes(img_array: np.ndarray) -> bytes:
    """
    Convert a numpy array back to PNG bytes.
    Used when we want to save or return an annotated image.
    """
    img_pil = Image.fromarray(img_array.astype("uint8"), "RGB")
    buf = io.BytesIO()
    img_pil.save(buf, format="PNG")
    return buf.getvalue()


def load_cover_image(file_bytes: bytes, filename: str) -> np.ndarray:
    """
    Smart loader — detects file type by extension and loads accordingly.

    Args:
        file_bytes : Raw bytes of the uploaded file
        filename   : Original filename (e.g. "9789898652364_text.pdf")

    Returns:
        numpy array (H, W, 3) RGB — ready for the detection pipeline
    """
    ext = filename.lower().rsplit(".", 1)[-1]

    if ext == "pdf":
        return pdf_to_png(file_bytes, dpi=200)
    elif ext in ("png", "jpg", "jpeg", "tiff", "bmp"):
        return png_bytes_to_array(file_bytes)
    else:
        raise ValueError(f"Unsupported file type: .{ext}. Supported: pdf, png, jpg")
