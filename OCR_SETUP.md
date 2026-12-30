# OCR

Images (PNG, JPG, WEBP) and PDF pages without a text layer are read with Tesseract. The Dockerfile installs English, Arabic, Persian/Dari (`fas`) and Pashto (`pus`) data.

Without Docker, install `tesseract-ocr`, the language packages and `poppler-utils`. Set `OCR_LANGS` (default `eng+ara+fas+pus`); languages that are not installed are skipped.

Limits: 15 MB per file, 20 OCR pages per PDF, 60 s per page. Table layout is not preserved.
