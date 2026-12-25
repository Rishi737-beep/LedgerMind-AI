"""OCR layer.

Strategy (honest, no pretending):
1. Digital PDFs: extract embedded text with PyMuPDF — fast and accurate.
2. Scanned PDFs / images: PaddleOCR if the `paddleocr` package is installed.
3. If neither yields text, return a clear error; the user can still enter
   invoice details manually (document stays in `needs_review`).
"""
import importlib.util
from pathlib import Path

from app.core.config import OCR_LANG, PAGES_DIR

_paddle_engine = None


def paddleocr_available() -> bool:
    return importlib.util.find_spec("paddleocr") is not None


def _get_paddle_engine():
    global _paddle_engine
    if _paddle_engine is None:
        from paddleocr import PaddleOCR  # imported lazily; heavy optional dep
        try:
            _paddle_engine = PaddleOCR(use_angle_cls=True, lang=OCR_LANG)
        except TypeError:
            _paddle_engine = PaddleOCR(lang=OCR_LANG)
    return _paddle_engine


def _extract_lines(result) -> list[str]:
    """Normalise PaddleOCR 2.x ([bbox,(text,conf)] pages) and 3.x (rec_texts) results."""
    lines: list[str] = []

    def collect(obj):
        if isinstance(obj, dict):
            res = obj.get("res", obj)
            if isinstance(res, dict) and "rec_texts" in res:
                lines.extend(str(t) for t in res["rec_texts"])
                return
            for value in obj.values():
                collect(value)
        elif isinstance(obj, (list, tuple)):
            # PaddleOCR 2.x page: [[bbox, (text, confidence)], ...]
            if obj and isinstance(obj[0], (list, tuple)) and len(obj[0]) >= 2 \
                    and isinstance(obj[0][1], tuple):
                for entry in obj:
                    try:
                        txt = entry[1][0]
                        if txt:
                            lines.append(str(txt))
                    except Exception:
                        continue
                return
            for value in obj:
                collect(value)
        elif hasattr(obj, "rec_texts"):
            lines.extend(str(t) for t in obj.rec_texts)
        elif hasattr(obj, "json"):
            try:
                collect(obj.json)
            except Exception:
                pass

    collect(result)
    return lines


def _ocr_image(image_path: Path) -> str:
    engine = _get_paddle_engine()
    if hasattr(engine, "predict"):  # PaddleOCR 3.x
        result = engine.predict(str(image_path))
    else:                            # PaddleOCR 2.x
        result = engine.ocr(str(image_path), cls=True)
    return "\n".join(_extract_lines(result))


def _render_pdf_pages(pdf_path: Path, doc_id: int) -> list[Path]:
    import fitz  # PyMuPDF
    out_dir = PAGES_DIR / str(doc_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(str(pdf_path))
    images = []
    for i, page in enumerate(doc):
        pix = page.get_pixmap(dpi=200)
        img_path = out_dir / f"page-{i+1:03d}.png"
        pix.save(str(img_path))
        images.append(img_path)
    return images


def _pdf_embedded_text(pdf_path: Path) -> str:
    import fitz
    doc = fitz.open(str(pdf_path))
    return "\n".join(page.get_text() for page in doc)


def ocr_file(file_path: Path, doc_id: int) -> tuple[str, str, str | None]:
    """Returns (text, source, error). source: pdf_text | paddleocr | none."""
    suffix = file_path.suffix.lower()
    errors = []

    if suffix == ".pdf":
        try:
            text = _pdf_embedded_text(file_path)
            if len(text.strip()) >= 40:
                return text, "pdf_text", None
            errors.append("PDF has little embedded text (likely scanned).")
        except Exception as exc:  # pragma: no cover - defensive
            errors.append(f"PDF text extraction failed: {exc}")

        if not paddleocr_available():
            errors.append(
                "PaddleOCR is not installed, so scanned PDFs cannot be OCR'd yet. "
                "Install backend requirements (Python 3.11 recommended for PaddlePaddle) "
                "or enter the invoice details manually."
            )
            return "", "none", " ".join(errors)

        try:
            texts = []
            for img in _render_pdf_pages(file_path, doc_id):
                texts.append(_ocr_image(img))
            joined = "\n".join(texts)
            if joined.strip():
                return joined, "paddleocr", None
            errors.append("PaddleOCR produced no text (page may be blank or too low quality).")
        except Exception as exc:
            errors.append(f"PaddleOCR failed: {exc}")
        return "", "none", " ".join(errors)

    # Image upload
    if not paddleocr_available():
        return "", "none", (
            "PaddleOCR is not installed, so images cannot be OCR'd yet. "
            "Install backend requirements (Python 3.11 recommended) or enter details manually."
        )
    try:
        text = _ocr_image(file_path)
        if text.strip():
            return text, "paddleocr", None
        return "", "none", "PaddleOCR produced no text (image may be blurry or too low resolution)."
    except Exception as exc:
        return "", "none", f"PaddleOCR failed: {exc}"
