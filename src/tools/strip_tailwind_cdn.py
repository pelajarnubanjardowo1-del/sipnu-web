"""
Hapus <script src="https://cdn.tailwindcss.com">, blok tailwind.config inline,
dan tag CDN dari semua template. Tag Lucide dipertahankan.
Jalankan sekali dari root proyek:
    python tools/strip_tailwind_cdn.py
"""
import re
from pathlib import Path

TEMPLATES = Path("templates")

PATTERN = re.compile(
    r'[ \t]*<script\s+src="https://cdn\.tailwindcss\.com"\s*>\s*</script>[ \t]*\r?\n'
    r'([ \t]*<script\s+src="https://unpkg\.com/lucide@latest"\s*>\s*</script>[ \t]*\r?\n)?'
    r'(?:[ \t]*<script>\s*tailwind\.config\s*=\s*\{[\s\S]*?</script>[ \t]*\r?\n)?',
    re.MULTILINE,
)

def repl(m):
    # hanya pertahankan script Lucide jika memang ada
    return m.group(1) or ""

def main():
    updated = 0
    for f in sorted(TEMPLATES.glob("*.html")):
        txt = f.read_text(encoding="utf-8")
        new = PATTERN.sub(repl, txt)
        if new != txt:
            f.write_text(new, encoding="utf-8")
            print("✓ updated:", f.name)
            updated += 1
    print(f"\nSelesai. {updated} file diperbarui.")

if __name__ == "__main__":
    main()