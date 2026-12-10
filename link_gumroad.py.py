from pathlib import Path

GUMROAD_URL = "https://mathtutors.gumroad.com/l/year-10-maths-bundle"

# 1. Update all 321 generated HTML worksheets
worksheets_dir = Path("worksheets")
ws_updated = 0
for html_file in sorted(worksheets_dir.glob("*.html")):
    text = html_file.read_text(encoding="utf-8")
    if "../grade-10-maths.html#bundle" in text:
        updated = text.replace(
            'href="../grade-10-maths.html#bundle"',
            f'href="{GUMROAD_URL}" target="_blank" rel="noopener noreferrer"'
        )
        html_file.write_text(updated, encoding="utf-8")
        ws_updated += 1

print(f"Updated {ws_updated} worksheet HTML files.")

# 2. Update generate_worksheets.py template so future runs use the live link
gen_script = Path("generate_worksheets.py")
if gen_script.exists():
    text = gen_script.read_text(encoding="utf-8")
    if "../grade-10-maths.html#bundle" in text:
        updated = text.replace(
            'href="../grade-10-maths.html#bundle"',
            f'href="{GUMROAD_URL}" target="_blank" rel="noopener noreferrer"'
        )
        gen_script.write_text(updated, encoding="utf-8")
        print("Updated generate_worksheets.py template.")

# 3. Update any #bundle links in grade-10-maths.html and index.html
for page_name in ["grade-10-maths.html", "index.html"]:
    page_path = Path(page_name)
    if page_path.exists():
        text = page_path.read_text(encoding="utf-8")
        new_text = (
            text.replace('href="grade-10-maths.html#bundle"', f'href="{GUMROAD_URL}" target="_blank" rel="noopener noreferrer"')
                .replace('href="#bundle"', f'href="{GUMROAD_URL}" target="_blank" rel="noopener noreferrer"')
        )
        if new_text != text:
            page_path.write_text(new_text, encoding="utf-8")
            print(f"Updated bundle link(s) in {page_name}.")
