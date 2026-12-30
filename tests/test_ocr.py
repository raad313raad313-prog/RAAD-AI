import io
import shutil
import pytest
import app.main  # noqa: F401
from app import ocr

pytestmark = pytest.mark.skipif(not (shutil.which("tesseract") and shutil.which("pdftoppm")), reason="OCR tools missing")
Image = pytest.importorskip("PIL.Image")


def picture(fmt):
    from PIL import ImageDraw, ImageFont
    img = Image.new("RGB", (900, 200), "white")
    ImageDraw.Draw(img).text((40, 60), "INVOICE TOTAL 4821", fill="black", font=ImageFont.load_default(size=60))
    out = io.BytesIO()
    img.save(out, fmt)
    return out.getvalue()


def test_image_ocr():
    assert "4821" in ocr.ocr_image(picture("PNG"))


def test_scanned_pdf_ocr():
    assert "4821" in ocr.pdf_text(picture("PDF"))
