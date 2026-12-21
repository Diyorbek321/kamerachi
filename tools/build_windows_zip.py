"""Windows uchun tarqatma: dist/kamerachi-windows.zip (ichida kamerachi/ papkasi).

    uv run --with markdown python tools/build_windows_zip.py

- QOLLANMA.md -> QOLLANMA.html (brauzerda ochiladi)
- .bat/.ps1 -> CRLF; .ps1 -> UTF-8 BOM (Windows PowerShell 5.1 BOM'siz faylni noto'g'ri o'qiydi)
- modellar ichiga qo'shiladi (monoblokda GitHub'dan yuklash shart emas)
- .python-version = 3.12 (barcha kutubxonalarning Windows paketlari bor)
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "dist" / "kamerachi-windows.zip"
PREFIX = "kamerachi"
PYTHON_VERSION = "3.12\n"

FILES = [
    "KAMERACHI.bat", "setup.sh", "QOLLANMA.md", "DOKON-ORNATISH.md", "README.md", "pyproject.toml", "uv.lock",
    "models/SHA256SUMS",
    "config.example.yaml", "config.shop.example.yaml", "schedule.example.csv", ".env.example", "agent/classroom_agent.py",
]
GLOBS = ["src/kamerachi/*.py", "src/kamerachi/shop/*.py", "src/kamerachi/demo/*.py", "src/kamerachi/panel/*.py",
         "src/kamerachi/panel/static/*", "windows/*.ps1", "sinf-agenti/*", "models/*.onnx"]
MODELS_MIN_BYTES = 80_000_000

STYLE = """
:root{--bg:#fff;--fg:#1d2330;--muted:#5b6474;--line:#e3e6eb;--code:#f4f6f8;--accent:#1d4ed8;--note:#fff8e1}
@media (prefers-color-scheme:dark){:root{--bg:#121417;--fg:#e6e8ec;--muted:#9aa1ad;--line:#2b3038;
--code:#1c2026;--accent:#7aa2ff;--note:#2a2410}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:16px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:860px;margin:auto;padding:24px 16px 80px}
h1{font-size:28px;line-height:1.25}h2{margin-top:44px;padding-top:12px;border-top:1px solid var(--line)}
h3{margin-top:28px}a{color:var(--accent)}code{background:var(--code);padding:1px 5px;border-radius:4px;font-size:.92em}
pre{background:var(--code);padding:12px 14px;border-radius:8px;overflow-x:auto}pre code{padding:0}
table{border-collapse:collapse;width:100%;margin:12px 0;display:block;overflow-x:auto}
th,td{border:1px solid var(--line);padding:7px 10px;text-align:left;vertical-align:top}th{background:var(--code)}
blockquote{margin:12px 0;padding:8px 14px;background:var(--note);border-left:4px solid #f59e0b;border-radius:4px}
hr{display:none}nav{background:var(--code);border-radius:8px;padding:10px 16px;margin:16px 0}
nav ul{margin:6px 0 0;padding:0;list-style:none;columns:2}@media (max-width:600px){nav ul{columns:1}}
"""


def render_guide(text: str) -> str:
    md = markdown.Markdown(extensions=["tables", "fenced_code", "toc"])
    body = md.convert(text)
    items = "".join(
        f'<li><a href="#{t["id"]}">{t["name"]}</a></li>' for t in md.toc_tokens[0]["children"]
    )
    title, _, rest = body.partition("</h1>")
    return (
        '<!doctype html><html lang="uz"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>Kamerachi qo'llanmasi</title><style>{STYLE}</style></head><body><main>"
        f"{title}</h1><nav><b>Mundarija</b><ul>{items}</ul></nav>{rest}</main></body></html>"
    )


def windows_bytes(path: Path) -> bytes:
    data = path.read_bytes()
    if path.suffix in (".bat", ".ps1"):
        text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\n", "\r\n")
        if path.suffix == ".bat" and not text.isascii():
            raise SystemExit(f"{path}: .bat faylda faqat ASCII bo'lishi kerak (cmd kodlash)")
        data = (b"\xef\xbb\xbf" if path.suffix == ".ps1" else b"") + text.encode("utf-8")
    return data


def collect() -> list[Path]:
    paths = [ROOT / name for name in FILES]
    for pattern in GLOBS:
        paths += sorted(ROOT.glob(pattern))
    missing = [p for p in paths if not p.is_file()]
    if missing:
        raise SystemExit(f"Topilmadi: {missing}")
    models = sum(p.stat().st_size for p in paths if p.suffix == ".onnx")
    if models < MODELS_MIN_BYTES:
        raise SystemExit("Modellar to'liq emas — avval: uv run kamerachi download-model")
    return paths


def main() -> int:
    paths = collect()
    OUT.parent.mkdir(exist_ok=True)
    guide = render_guide((ROOT / "QOLLANMA.md").read_text(encoding="utf-8"))
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in paths:
            arcname = f"{PREFIX}/{path.relative_to(ROOT).as_posix()}"
            store = zipfile.ZIP_STORED if path.suffix == ".onnx" else zipfile.ZIP_DEFLATED
            zf.writestr(zipfile.ZipInfo.from_file(path, arcname), windows_bytes(path), compress_type=store)
        zf.writestr(f"{PREFIX}/QOLLANMA.html", guide)
        zf.writestr(f"{PREFIX}/.python-version", PYTHON_VERSION)
        zf.writestr(f"{PREFIX}/data/.keep", "")
    size = OUT.stat().st_size / 1e6
    sys.stdout.write(f"{OUT} ({size:.0f} MB, {len(paths) + 3} fayl)\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
