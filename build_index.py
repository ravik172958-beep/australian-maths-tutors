import re
import json
from datetime import date
from pathlib import Path

DOMAIN = "https://www.australianmathstutors.com"
GUMROAD_URL = "https://mathtutors.gumroad.com/l/year-10-maths-bundle"
SYLLABUS_FILE = Path("syllabus.json")
WORKSHEETS_DIR = Path("worksheets")
OUT_HTML = Path("grade-10-maths.html")
SITEMAP_FILE = Path("sitemap.xml")

TIERS = [
    {"slug": "sheet-1", "label": "Sheet 1 (Easy)", "cls": "tier-1"},
    {"slug": "sheet-2", "label": "Sheet 2 (Moderate)", "cls": "tier-2"},
    {"slug": "sheet-3", "label": "Sheet 3 (Extension)", "cls": "tier-3"},
]

def slugify(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9\s-]", "", text).strip().lower()
    return re.sub(r"[\s-]+", "-", clean)

def build_grade_10_index():
    syllabus = json.loads(SYLLABUS_FILE.read_text(encoding="utf-8"))
    chapter_cards = []
    nav_pills = []
    total_sheets = 0

    for ch in syllabus:
        ch_num = ch["chapter_num"]
        ch_title = ch["chapter_title"]
        ch_id = f"chapter-{ch_num}"
        nav_pills.append(f'<a href="#{ch_id}" class="ch-pill">Ch {ch_num}: {ch_title}</a>')

        rows = []
        for sub in ch["subtopics"]:
            sub_slug = f"{sub['code'].lower()}-{slugify(sub['title'])}"
            is_10a = "10A" in sub["code"].upper() or "10A" in sub["title"].upper()
            badge_10a = '<span class="tag-10a">10A</span>' if is_10a else ""

            links = []
            for t in TIERS:
                rel_path = f"worksheets/{sub_slug}-{t['slug']}.html"
                if (WORKSHEETS_DIR / f"{sub_slug}-{t['slug']}.html").exists():
                    total_sheets += 1
                    links.append(f'<a href="{rel_path}" class="sheet-btn {t["cls"]}">{t["label"]}</a>')

            search_blob = f"{sub['code']} {sub['title']} {sub.get('focus', '')} {ch_title}".lower()
            rows.append(f"""
            <div class="sub-row" data-search="{search_blob}">
              <div class="sub-info">
                <div class="sub-title">
                  <span class="sub-code">{sub['code']}</span> {sub['title']} {badge_10a}
                </div>
                <p class="sub-focus">{sub.get('focus', '')}</p>
              </div>
              <div class="sub-links">
                {"".join(links)}
              </div>
            </div>""")

        chapter_cards.append(f"""
        <section id="{ch_id}" class="ch-section">
          <div class="ch-head">
            <h2>Chapter {ch_num}: {ch_title}</h2>
            <span class="ch-count">{len(ch['subtopics'])} Subtopics &bull; {len(ch['subtopics']) * 3} Worksheets</span>
          </div>
          <div class="sub-list">
            {"".join(rows)}
          </div>
        </section>""")

    html = f"""<!DOCTYPE html>
<html lang="en-AU">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Year 10 &amp; 10A Maths Worksheets (All {total_sheets} Free Printable Sheets) | Australian Maths Tutors</title>
  <meta name="description" content="Free Victorian Curriculum Year 10 &amp; 10A Maths worksheets across all 11 chapters. Includes Foundation, Standard, and VCE-Prep Extension sheets with step-by-step worked solutions." />
  <link rel="canonical" href="{DOMAIN}/grade-10-maths.html" />
  <link rel="stylesheet" href="styles.css" />
  <link rel="icon" type="image/png" sizes="32x32" href="/favicon.png" />
  <style>
    .dir-wrap {{ max-width: 1080px; margin: 0 auto; padding: 36px 20px 72px; }}
    .hero-box {{ background: var(--surface-alt); border: 1px solid var(--border); border-radius: 12px; padding: 28px; margin-bottom: 24px; }}
    .hero-box h1 {{ font-size: 1.9rem; margin-bottom: 10px; }}
    .bundle-banner {{ background: linear-gradient(135deg, rgba(56, 189, 248, 0.14), rgba(16, 185, 129, 0.10)); border: 1px solid var(--accent); border-radius: 10px; padding: 20px 24px; margin-bottom: 24px; display: flex; justify-content: space-between; align-items: center; gap: 18px; flex-wrap: wrap; }}
    .search-bar {{ width: 100%; padding: 12px 16px; border-radius: 8px; border: 1px solid var(--border); background: var(--surface); color: var(--text); font-size: 1rem; margin-bottom: 16px; }}
    .pill-row {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 28px; }}
    .ch-pill {{ font-size: 0.8rem; padding: 5px 10px; border-radius: 6px; background: var(--surface-alt); border: 1px solid var(--border); color: var(--muted); text-decoration: none; }}
    .ch-pill:hover {{ border-color: var(--accent); color: var(--accent); }}
    .ch-section {{ background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 22px; margin-bottom: 24px; }}
    .ch-head {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; border-bottom: 1px solid var(--border); padding-bottom: 12px; margin-bottom: 14px; }}
    .ch-head h2 {{ font-size: 1.3rem; color: var(--accent); margin: 0; }}
    .ch-count {{ font-size: 0.82rem; color: var(--muted); }}
    .sub-row {{ display: flex; justify-content: space-between; align-items: center; gap: 16px; padding: 12px 0; border-bottom: 1px solid rgba(255,255,255,0.06); flex-wrap: wrap; }}
    .sub-row:last-child {{ border-bottom: none; }}
    .sub-info {{ flex: 1 1 380px; }}
    .sub-title {{ font-weight: 600; font-size: 1rem; color: var(--text); margin-bottom: 4px; }}
    .sub-code {{ color: var(--accent); font-weight: 700; margin-right: 4px; }}
    .tag-10a {{ font-size: 0.7rem; font-weight: 700; padding: 2px 6px; border-radius: 4px; background: rgba(245, 158, 11, 0.16); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.35); margin-left: 6px; }}
    .sub-focus {{ font-size: 0.86rem; color: var(--muted); margin: 0; }}
    .sub-links {{ display: flex; flex-wrap: wrap; gap: 8px; }}
    .sheet-btn {{ font-size: 0.8rem; font-weight: 600; padding: 6px 11px; border-radius: 6px; text-decoration: none; border: 1px solid var(--border); background: var(--surface-alt); transition: transform 0.1s ease; }}
    .sheet-btn:hover {{ transform: translateY(-1px); }}
    .tier-1 {{ color: #10b981; border-color: rgba(16, 185, 129, 0.35); }}
    .tier-2 {{ color: #38bdf8; border-color: rgba(56, 189, 248, 0.35); }}
    .tier-3 {{ color: #f59e0b; border-color: rgba(245, 158, 11, 0.35); }}
  </style>
</head>
<body>
  <header class="navbar">
    <div class="container nav-inner">
      <a href="index.html" class="brand">Australian<span>Maths</span>Tutors</a>
      <nav>
        <a href="index.html">Home</a>
        <a href="grade-10-maths.html" class="active">Year 10 Worksheets</a>
        <a href="vce-specialist-methods.html">VCE (VIC)</a>
        <a href="hsc-extension-maths.html">HSC Extension (NSW)</a>
        <a href="resources.html">Free Notes &amp; Papers</a>
        <a href="index.html#book" class="btn-nav">Book Trial Lesson</a>
      </nav>
    </div>
  </header>

  <main class="dir-wrap">
    <section class="hero-box">
      <h1>Year 10 &amp; 10A Maths Practice Worksheets ({total_sheets} Sheets)</h1>
      <p style="color: var(--muted); max-width: 760px;">Victorian Curriculum Year 10 and 10A practice worksheets organised by chapter and subtopic. Every subtopic includes three progressive difficulty tiers (Foundation, Standard, and VCE-Prep Extension) with full step-by-step worked solutions.</p>
    </section>

    <aside id="bundle" class="bundle-banner">
      <div>
        <h3 style="margin-bottom: 4px;">Download All {total_sheets} Year 10 &amp; 10A Worksheets + Worked Solutions (PDF Bundle)</h3>
        <p style="color: var(--muted); font-size: 0.92rem; margin: 0;">Get all 11 chapters compiled into clean, printable A4 PDFs with separate Answer Key &amp; Worked Solutions pages after every worksheet.</p>
      </div>
      <a href="{GUMROAD_URL}" target="_blank" rel="noopener noreferrer" class="btn-primary">Get Complete Bundle (AU$24.99) &rarr;</a>
    </aside>

    <input type="search" id="ws-search" class="search-bar" placeholder="Filter by topic, code, or keyword (e.g., surds, 4f, quadratics, bearings, logarithms)..." />

    <div class="pill-row">
      {"".join(nav_pills)}
    </div>

    {"".join(chapter_cards)}
  </main>

  <footer class="footer">
    <div class="container footer-inner">
      <p>&copy; 2026 AustralianMathsTutors.com &bull; Victorian Curriculum Year 10 &amp; 10A Mathematics</p>
      <div class="footer-links">
        <a href="grade-10-maths.html">All Year 10 Topics</a>
        <a href="vce-specialist-methods.html">VCE Coaching</a>
        <a href="sitemap.xml">Sitemap</a>
      </div>
    </div>
  </footer>

  <script>
    const searchInput = document.getElementById('ws-search');
    searchInput.addEventListener('input', () => {{
      const q = searchInput.value.trim().toLowerCase();
      document.querySelectorAll('.ch-section').forEach(sec => {{
        let visibleCount = 0;
        sec.querySelectorAll('.sub-row').forEach(row => {{
          const match = !q || row.dataset.search.includes(q);
          row.style.display = match ? 'flex' : 'none';
          if (match) visibleCount++;
        }});
        sec.style.display = visibleCount > 0 ? 'block' : 'none';
      }});
    }});
  </script>
</body>
</html>
"""
    OUT_HTML.write_text(html, encoding="utf-8")
    print(f"Generated {OUT_HTML} linking {total_sheets} worksheets.")

    # Add grade-10-maths.html to sitemap.xml if missing
    if SITEMAP_FILE.exists():
        sm = SITEMAP_FILE.read_text(encoding="utf-8")
        loc = f"{DOMAIN}/grade-10-maths.html"
        if loc not in sm:
            entry = f"""  <url>
    <loc>{loc}</loc>
    <lastmod>{date.today().isoformat()}</lastmod>
    <priority>0.9</priority>
  </url>
</urlset>"""
            SITEMAP_FILE.write_text(sm.replace("</urlset>", entry), encoding="utf-8")
            print("Updated sitemap.xml with grade-10-maths.html.")

    # Add "Year 10 Worksheets" link to navbar on existing root HTML pages
    for page_name in ["index.html", "resources.html", "vce-specialist-methods.html", "hsc-extension-maths.html"]:
        p = Path(page_name)
        if p.exists():
            txt = p.read_text(encoding="utf-8")
            if "grade-10-maths.html" not in txt and '<a href="vce-specialist-methods.html">' in txt:
                txt = txt.replace(
                    '<a href="vce-specialist-methods.html">',
                    '<a href="grade-10-maths.html">Year 10 Worksheets</a>\n        <a href="vce-specialist-methods.html">',
                    1
                )
                p.write_text(txt, encoding="utf-8")
                print(f"Added Year 10 Worksheets nav link to {page_name}.")

if __name__ == "__main__":
    build_grade_10_index()