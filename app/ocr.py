"""Local OCR with Tesseract; PDF pages are rendered with poppler's pdftoppm."""
import contextvars
import io
import os
import shutil
import subprocess
import tempfile
import threading

from pypdf import PdfReader

progress = contextvars.ContextVar("ocr_progress", default=None)
slots = threading.Semaphore(2)  # OCR is CPU heavy


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, check=True, timeout=60).stdout.decode("utf-8", "replace")


def languages():
    """Configured languages that are actually installed."""
    have = set(run("tesseract", "--list-langs").split())
    wanted = os.getenv("OCR_LANGS", "eng+ara+fas+pus").split("+")
    return "+".join(x for x in wanted if x in have)


def image_text(path):
    lang = languages()
    if not lang:
        raise ValueError("No configured OCR language is installed")
    return run("tesseract", path, "stdout", "-l", lang).strip()


def ocr_image(data):
    if not shutil.which("tesseract"):
        return ""
    with slots, tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "image")
        with open(path, "wb") as f:
            f.write(data)
        return image_text(path)


def pdf_text(data):
    """Use the text layer; OCR only the pages that have none (at most 20)."""
    pages = [p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages[:100]]
    empty = [i for i, t in enumerate(pages) if len(t.strip()) < 20][:20]
    if empty and shutil.which("tesseract") and shutil.which("pdftoppm"):
        with slots, tempfile.TemporaryDirectory() as folder:
            source = os.path.join(folder, "in.pdf")
            with open(source, "wb") as f:
                f.write(data)
            for done, i in enumerate(empty):
                if progress.get():
                    progress.get()(10 + 80 * done // len(empty))
                out = os.path.join(folder, "page")
                run("pdftoppm", "-f", str(i + 1), "-l", str(i + 1), "-scale-to", "2500",
                    "-png", "-singlefile", source, out)
                pages[i] = image_text(out + ".png") or pages[i]
    return "\n".join(pages)
