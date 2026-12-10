import re
from pathlib import Path

GUMROAD_URL = "https://mathtutors.gumroad.com/l/year-10-maths-bundle"

# ==========================================
# PART 1: STYLE HOMEPAGE HERO & REMOVE AFTER-SCHOOL HOURS
# ==========================================
index_path = Path("index.html")
html = index_path.read_text(encoding="utf-8")

hero_css = """
  <style>
    .hero-pill {
      display: inline-block;
      font-size: 0.8rem;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: #38bdf8;
      background: rgba(56, 189, 248, 0.14);
      border: 1px solid rgba(56, 189, 248, 0.35);
      padding: 6px 14px;
      border-radius: 999px;
      margin-bottom: 16px;
    }
    .hero-title {
      font-size: clamp(2rem, 4vw, 3.1rem);
      font-weight: 800;
      line-height: 1.15;
      color: #f8fafc;
      margin-bottom: 16px;
      max-width: 780px;
    }
    .hero-title .accent-text {
      background: linear-gradient(90deg, #38bdf8, #34d399);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
    }
    .hero-offer {
      font-size: 1.12rem;
      line-height: 1.6;
      color: #e2e8f0;
      background: rgba(15, 23, 42, 0.75);
      border-left: 4px solid #10b981;
      padding: 14px 18px;
      border-radius: 8px;
      max-width: 680px;
      margin-bottom: 22px;
    }
    .hero-offer strong {
      color: #34d399;
    }
    .hero-actions {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      align-items: center;
      margin-bottom: 22px;
    }
    .btn-bundle {
      display: inline-block;
      background: linear-gradient(135deg, #10b981, #059669);
      color: #ffffff !important;
      font-weight: 700;
      font-size: 0.98rem;
      padding: 13px 22px;
      border-radius: 8px;
      text-decoration: none;
      box-shadow: 0 6px 20px rgba(16, 185, 129, 0.28);
      transition: transform 0.15s ease, box-shadow 0.15s ease;
    }
    .btn-bundle:hover {
      transform: translateY(-2px);
      box-shadow: 0 8px 24px rgba(16, 185, 129, 0.38);
    }
    .btn-browse {
      display: inline-block;
      background: rgba(56, 189, 248, 0.12);
      color: #38bdf8 !important;
      border: 1px solid rgba(56, 189, 248, 0.4);
      font-weight: 600;
      font-size: 0.95rem;
      padding: 12px 20px;
      border-radius: 8px;
      text-decoration: none;
    }
    .btn-browse:hover {
      background: rgba(56, 189, 248, 0.2);
    }
    .expert-badge {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      font-size: 0.9rem;
      font-weight: 600;
      color: #cbd5e1;
      background: rgba(255, 255, 255, 0.05);
      border: 1px solid rgba(148, 163, 184, 0.25);
      padding: 7px 14px;
      border-radius: 6px;
    }
    .expert-dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: #38bdf8;
      display: inline-block;
    }
  </style>
</head>"""

if ".hero-pill" not in html:
    html = html.replace("</head>", hero_css, 1)

new_hero_inner = f"""
      <span class="hero-pill">1-on-1 Online Coaching</span>
      <h1 class="hero-title">Math Coaching for Years 9 to 12 for <span class="accent-text">ATAR Excellence</span></h1>
      <p class="hero-offer">
        Get <strong>Year 10 All-Chapters Practice Worksheets</strong> for your child&rsquo;s grade for just <strong>AU$24.99</strong> only.
      </p>
      <div class="hero-actions">
        <a href="{GUMROAD_URL}" target="_blank" rel="noopener noreferrer" class="btn-bundle">Download Year 10 Bundle (AU$24.99) &rarr;</a>
        <a href="grade-10-maths.html" class="btn-browse">Browse Free Year 10 Worksheets</a>
      </div>
      <div class="expert-badge">
        <span class="expert-dot"></span> Built by Expert Math Tutors
      </div>
"""

pattern = re.compile(
    r'(<(?:section|div)\s+class="hero[^"]*"[^>]*>\s*<div\s+class="container[^"]*"[^>]*>)(.*?)(</div>\s*</(?:section|div)>)',
    re.DOTALL
)
html = pattern.sub(rf'\1{new_hero_inner}    \3', html, count=1)

# Remove "3. Convenient Australian After-School Hours" and renumber "4." to "3."
html = re.sub(
    r'<div[^>]*>\s*<h[23][^>]*>\s*3\.\s*Convenient Australian After-School Hours\s*</h[23]>.*?</div>\s*',
    '',
    html,
    flags=re.DOTALL
)
html = html.replace("4. Transparent AUD Pricing", "3. Transparent AUD Pricing")

index_path.write_text(html, encoding="utf-8")
print("1. Updated homepage hero styling, Gumroad link, and removed after-school hours card.")

# ==========================================
# PART 2: REMOVE FREE NOTES & PAPERS LINKS ACROSS ALL PAGES
# ==========================================
html_files = list(Path(".").glob("*.html")) + list(Path("worksheets").glob("*.html"))
updated_count = 0

for file_path in html_files:
    text = file_path.read_text(encoding="utf-8")
    new_text = re.sub(r'\s*<a href="(?:\.\./)?resources\.html"[^>]*>.*?</a>', '', text)
    if new_text != text:
        file_path.write_text(new_text, encoding="utf-8")
        updated_count += 1

print(f"2. Removed Free Notes & Papers / Free Resources links from {updated_count} HTML files.")

sitemap_path = Path("sitemap.xml")
if sitemap_path.exists():
    sm = sitemap_path.read_text(encoding="utf-8")
    new_sm = re.sub(
        r'\s*<url>\s*<loc>[^<]*resources\.html</loc>.*?</url>',
        '',
        sm,
        flags=re.DOTALL
    )
    if new_sm != sm:
        sitemap_path.write_text(new_sm, encoding="utf-8")
        print("3. Removed resources.html from sitemap.xml.")