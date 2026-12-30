"""Syntax-check every .js file and every inline <script> under web/ with Node."""
import pathlib
import re
import subprocess
import sys
import tempfile

web = pathlib.Path(__file__).resolve().parent.parent / "web"
checked, failed = 0, []
with tempfile.TemporaryDirectory() as folder:
    targets = [(p.name, p) for p in sorted(web.rglob("*.js"))]
    for page in sorted(web.rglob("*.html")):
        blocks = re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>", page.read_text(encoding="utf-8"), re.S)
        for i, block in enumerate(b for b in blocks if b.strip()):
            path = pathlib.Path(folder, f"{page.stem}-{i}.js")
            path.write_text(block, encoding="utf-8")
            targets.append((f"{page.name} inline #{i + 1}", path))
    for label, path in targets:
        checked += 1
        if subprocess.run(["node", "--check", str(path)]).returncode:
            failed.append(label)
        else:
            print("OK", label)
print(f"JavaScript: {checked - len(failed)} passed, {len(failed)} failed, {checked} total")
sys.exit(1 if failed or not checked else 0)
