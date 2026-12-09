import os
import re
import json
import time
import asyncio
from datetime import date
from pathlib import Path
from typing import List, Optional
from pydantic import BaseModel, Field
from google import genai
from google.genai import types
from pypdf import PdfWriter

# ==========================================
# CONFIGURATION
# ==========================================
DOMAIN = "https://www.australianmathstutors.com"
WORKSHEETS_DIR = Path("worksheets")
PDF_OUT_DIR = Path("gumroad_pdfs")
SYLLABUS_FILE = Path("syllabus.json")
SITEMAP_FILE = Path("sitemap.xml")

# Use gemini-2.5-flash for fast, high-accuracy structured generation
MODEL_NAME = "gemini-2.5-flash"

# Free-tier rate limit pause (seconds between API calls).
# Set to 4.5 for Free Tier (~13 RPM safe). Set to 0.5 if using a paid billing key.
SLEEP_SECONDS = 4.5

DIFFICULTY_TIERS = [
    {
        "sheet_num": 1,
        "slug": "sheet-1",
        "label": "Sheet 1 • Foundation / Easy",
        "badge_color": "#10b981",
        "description": "Core fluency, standard textbook procedures, direct formula application, and clear scaffolded steps."
    },
    {
        "sheet_num": 2,
        "slug": "sheet-2",
        "label": "Sheet 2 • Standard / Moderate",
        "badge_color": "#38bdf8",
        "description": "Multi-step algebraic manipulation, reverse problems, negative/fractional coefficients, and applied contexts."
    },
    {
        "sheet_num": 3,
        "slug": "sheet-3",
        "label": "Sheet 3 • Extension / VCE Prep (Hard)",
        "badge_color": "#f59e0b",
        "description": "10A separator questions, literal/parameter problems, geometric proofs, and VCE Mathematical Methods-style reasoning."
    }
]

# ==========================================
# PYDANTIC SCHEMAS FOR STRUCTURED OUTPUT
# ==========================================
class MCQItem(BaseModel):
    number: int
    prompt_html: str = Field(description="Question stem using $...$ or $$...$$ for LaTeX math.")
    options: List[str] = Field(description="Exactly 4 options labeled A, B, C, D without prefix letters.")
    correct_letter: str = Field(description="One of A, B, C, or D.")
    solution_html: str = Field(description="Concise, accurate step-by-step worked solution in HTML/LaTeX.")
    svg_diagram: Optional[str] = Field(default=None, description="Clean inline <svg> diagram if visual context is needed, else null.")

class SubPart(BaseModel):
    label: str = Field(description="a, b, or c")
    text_html: str

class ShortAnswerItem(BaseModel):
    number: int
    marks: int
    prompt_html: str
    parts: List[SubPart]
    solution_html: str = Field(description="Step-by-step worked solution for each part a, b, c.")
    svg_diagram: Optional[str] = Field(default=None, description="Clean inline <svg> diagram if needed, else null.")

class ExtendedItem(BaseModel):
    number: int
    marks: int
    prompt_html: str
    parts: List[SubPart]
    solution_html: str = Field(description="Complete, rigorous step-by-step worked solution.")
    svg_diagram: Optional[str] = Field(default=None, description="Clean inline <svg> diagram if geometry/graphing/trig is involved.")

class WorksheetPayload(BaseModel):
    mcqs: List[MCQItem] = Field(description="Exactly 4 Multiple-Choice Questions (Q1-Q4).")
    short_answers: List[ShortAnswerItem] = Field(description="Exactly 4 Short-Answer Fluency Questions (Q5-Q8).")
    extended_questions: List[ExtendedItem] = Field(description="Exactly 2 Problem-Solving & Reasoning Questions (Q9-Q10).")

# ==========================================
# AGENT 1 & AGENT 2: GENERATE + MATH AUDIT
# ==========================================
def slugify(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9\s-]", "", text).strip().lower()
    return re.sub(r"[\s-]+", "-", clean)

def generate_and_verify_worksheet(client: genai.Client, chapter: dict, subtopic: dict, tier: dict) -> WorksheetPayload:
    # --- AGENT 1: Curriculum & Problem Generator ---
    prompt_agent_1 = f"""
You are a senior Victorian Curriculum (Year 10 & 10A) and VCE Mathematics author.
Generate a complete, original 10-question practice worksheet aligned strictly to:
- Chapter {chapter['chapter_num']}: {chapter['chapter_title']}
- Subtopic {subtopic['code']}: {subtopic['title']}
- Syllabus Scope: {subtopic['focus']}
- Difficulty Level: {tier['label']} — {tier['description']}

STRICT RULES:
1. Stay 100% inside Subtopic {subtopic['code']}. Do NOT pull in concepts from later chapters.
2. Structure:
   - Q1 to Q4: 4 Multiple-Choice Questions (1 mark each), with realistic distractors based on common student sign/algebra errors.
   - Q5 to Q8: 4 Short-Answer Fluency Questions (3 marks each, with parts a, b, c).
   - Q9 to Q10: 2 Extended Problem-Solving / Reasoning Questions (3–4 marks each, with parts a, b, and optional c).
3. Formatting:
   - Wrap ALL mathematical expressions, equations, variables, and numbers with units in $...$ (inline) or $$...$$ (display).
   - Escape backslashes properly in JSON (e.g., \\frac, \\sqrt, \\sin, \\pi).
   - Use Australian spelling (factorise, rationalise, trapezium, centre).
   - Whenever a question involves geometry, coordinate grids, bearings, right/non-right triangles, graphs, or Venn diagrams, include a clean, accurately proportioned inline `<svg width="320" height="170" viewBox="0 0 320 170">` with `stroke="#38bdf8"` and light labels `fill="#f3f4f6"`. Otherwise set `svg_diagram` to null.
"""
    resp1 = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt_agent_1,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=WorksheetPayload,
            temperature=0.4,
        ),
    )
    time.sleep(SLEEP_SECONDS)

    # --- AGENT 2: Independent Mathematical & LaTeX Auditor ---
    prompt_agent_2 = f"""
You are an independent VCE/Year 10 Mathematics Chief Examiner auditing a worksheet before publication.
Inspect the JSON worksheet below for Subtopic {subtopic['code']} ({subtopic['title']} - {tier['label']}).

Audit Checklist:
1. Independently re-solve EVERY single question (Q1 through Q10, all subparts).
2. Verify that `correct_letter` in Q1-Q4 matches the exact verified answer and appears in `options`.
3. Fix any arithmetic errors, sign mistakes, wrong denominators, unsimplified surds/fractions, or broken LaTeX syntax.
4. Ensure any `<svg>` diagram labels match the numbers in the question text.
5. Return the final, 100% verified JSON object in the exact same schema.

WORKSHEET TO AUDIT:
{resp1.text}
"""
    resp2 = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt_agent_2,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=WorksheetPayload,
            temperature=0.1,
        ),
    )
    time.sleep(SLEEP_SECONDS)

    return WorksheetPayload.model_validate_json(resp2.text)

# ==========================================
# AGENT 3: HTML BUILDER & SITEMAP UPDATER
# ==========================================
def render_html_page(chapter: dict, subtopic: dict, tier: dict, data: WorksheetPayload, filename: str) -> str:
    total_marks = 4 + sum(q.marks for q in data.short_answers) + sum(q.marks for q in data.extended_questions)
    canonical_url = f"{DOMAIN}/worksheets/{filename}"

    mcq_blocks = []
    letters = ["A", "B", "C", "D"]
    for q in data.mcqs:
        svg_html = f'<div class="svg-wrap">{q.svg_diagram}</div>' if q.svg_diagram else ""
        opts_html = "".join(
            f'<div class="mcq-opt"><strong>{letters[i]}.</strong> {opt}</div>'
            for i, opt in enumerate(q.options[:4])
        )
        mcq_blocks.append(f"""
        <article class="ws-card">
          <div class="q-head">
            <p class="q-stem"><span class="q-num">{q.number}.</span> {q.prompt_html}</p>
            <span class="q-marks">[1 mark]</span>
          </div>
          {svg_html}
          <div class="mcq-grid">{opts_html}</div>
          <details class="sol-box no-print">
            <summary>Show Answer &amp; Worked Solution</summary>
            <div class="sol-content">
              <p class="ans-correct">Correct Answer: {q.correct_letter}</p>
              <div>{q.solution_html}</div>
            </div>
          </details>
        </article>""")

    sa_blocks = []
    for q in data.short_answers:
        svg_html = f'<div class="svg-wrap">{q.svg_diagram}</div>' if q.svg_diagram else ""
        parts_html = "".join(f"<li>{p.text_html}</li>" for p in q.parts)
        sa_blocks.append(f"""
        <article class="ws-card">
          <div class="q-head">
            <p class="q-stem"><span class="q-num">{q.number}.</span> {q.prompt_html}</p>
            <span class="q-marks">[{q.marks} marks]</span>
          </div>
          {svg_html}
          <ol class="part-list">{parts_html}</ol>
          <details class="sol-box no-print">
            <summary>Show Answer &amp; Worked Solution</summary>
            <div class="sol-content">{q.solution_html}</div>
          </details>
        </article>""")

    ext_blocks = []
    for q in data.extended_questions:
        svg_html = f'<div class="svg-wrap">{q.svg_diagram}</div>' if q.svg_diagram else ""
        parts_html = "".join(f"<li>{p.text_html}</li>" for p in q.parts)
        ext_blocks.append(f"""
        <article class="ws-card">
          <div class="q-head">
            <p class="q-stem"><span class="q-num">{q.number}.</span> {q.prompt_html}</p>
            <span class="q-marks">[{q.marks} marks]</span>
          </div>
          {svg_html}
          <ol class="part-list">{parts_html}</ol>
          <details class="sol-box no-print">
            <summary>Show Answer &amp; Worked Solution</summary>
            <div class="sol-content">{q.solution_html}</div>
          </details>
        </article>""")

    return f"""<!DOCTYPE html>
<html lang="en-AU">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Year 10 Maths Worksheet: {subtopic['code']} {subtopic['title']} ({tier['label']}) | Australian Maths Tutors</title>
  <meta name="description" content="Victorian Curriculum Year 10 &amp; 10A Maths practice worksheet on {subtopic['code']} {subtopic['title']} ({tier['label']}). Includes MCQs, short-answer, and problem-solving questions with worked solutions." />
  <link rel="canonical" href="{canonical_url}" />
  <link rel="alternate" hreflang="en-AU" href="{canonical_url}" />
  <link rel="stylesheet" href="../styles.css" />
  <link rel="icon" type="image/png" sizes="32x32" href="/favicon.png" />

  <!-- KaTeX for Crisp Mathematical Typesetting -->
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css" crossorigin="anonymous" />
  <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js" crossorigin="anonymous"></script>
  <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js" crossorigin="anonymous"
    onload="renderMathInElement(document.body, {{
      delimiters: [
        {{left: '$$', right: '$$', display: true}},
        {{left: '$', right: '$', display: false}}
      ],
      throwOnError: false
    }});"></script>

  <style>
    .ws-wrap {{ max-width: 960px; margin: 0 auto; padding: 36px 20px 64px; }}
    .ws-header {{ background: var(--surface-alt); border: 1px solid var(--border); border-radius: 10px; padding: 26px; margin-bottom: 30px; }}
    .badge-row {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }}
    .ws-badge {{ font-size: 0.78rem; font-weight: 700; padding: 4px 10px; border-radius: 5px; background: rgba(56, 189, 248, 0.14); color: var(--accent); border: 1px solid rgba(56, 189, 248, 0.3); }}
    .ws-badge.tier {{ color: {tier['badge_color']}; border-color: {tier['badge_color']}; background: rgba(255,255,255,0.04); }}
    .ws-header-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; flex-wrap: wrap; }}
    .ws-sec-title {{ font-size: 1.25rem; margin: 28px 0 14px; color: var(--accent); border-bottom: 1px solid var(--border); padding-bottom: 8px; }}
    .ws-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 20px 22px; margin-bottom: 16px; }}
    .q-head {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 14px; margin-bottom: 12px; }}
    .q-stem {{ font-weight: 600; color: var(--text); }}
    .q-num {{ color: var(--accent); font-weight: 700; margin-right: 6px; }}
    .q-marks {{ font-size: 0.82rem; color: var(--muted); white-space: nowrap; }}
    .mcq-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 10px; margin-top: 10px; }}
    .mcq-opt {{ background: var(--surface-alt); border: 1px solid var(--border); padding: 9px 12px; border-radius: 6px; font-size: 0.95rem; }}
    .part-list {{ list-style-type: lower-alpha; padding-left: 24px; color: #e5e7eb; }}
    .part-list li {{ margin-bottom: 8px; }}
    .svg-wrap {{ display: flex; justify-content: center; margin: 14px 0; }}
    .sol-box {{ margin-top: 14px; }}
    .sol-box summary {{ display: inline-block; cursor: pointer; font-size: 0.85rem; font-weight: 600; color: var(--accent); background: rgba(56, 189, 248, 0.1); border: 1px solid rgba(56, 189, 248, 0.3); padding: 6px 12px; border-radius: 6px; user-select: none; }}
    .sol-content {{ margin-top: 10px; padding: 14px; background: #090e1a; border: 1px solid var(--border); border-radius: 6px; font-size: 0.94rem; color: #d1d5db; }}
    .ans-correct {{ color: #34d399; font-weight: 700; margin-bottom: 6px; }}
    .student-strip {{ display: none; }}
    .bundle-cta {{ margin-top: 36px; background: var(--surface-alt); border: 1px solid var(--accent); border-radius: 10px; padding: 24px; display: flex; justify-content: space-between; align-items: center; gap: 18px; flex-wrap: wrap; }}

    @media print {{
      body {{ background: #ffffff !important; color: #111827 !important; }}
      .navbar, .footer, .no-print {{ display: none !important; }}
      .ws-wrap {{ padding: 0; max-width: 100%; }}
      .ws-header, .ws-card, .mcq-opt {{ background: #ffffff !important; color: #111827 !important; border: 1px solid #cbd5e1 !important; break-inside: avoid; }}
      .q-stem, .q-num, .part-list, .ws-sec-title {{ color: #111827 !important; }}
      .ws-badge {{ background: #f1f5f9 !important; color: #0f172a !important; border: 1px solid #cbd5e1 !important; }}
      .student-strip {{ display: grid; grid-template-columns: 2fr 1fr 1fr; gap: 16px; margin-top: 16px; padding-top: 12px; border-top: 1px solid #cbd5e1; font-size: 0.9rem; }}
      svg text {{ fill: #111827 !important; }}
      svg line, svg rect, svg circle, svg polygon, svg path {{ stroke: #111827 !important; }}
    }}
  </style>
</head>
<body>
  <header class="navbar no-print">
    <div class="container nav-inner">
      <a href="../index.html" class="brand">Australian<span>Maths</span>Tutors</a>
      <nav>
        <a href="../index.html">Home</a>
        <a href="../grade-10-maths.html">Year 10 Worksheets</a>
        <a href="../vce-specialist-methods.html">VCE (VIC)</a>
        <a href="../hsc-extension-maths.html">HSC Extension (NSW)</a>
        <a href="../index.html#book" class="btn-nav">Book Trial Lesson</a>
      </nav>
    </div>
  </header>

  <main class="ws-wrap">
    <header class="ws-header">
      <div class="badge-row">
        <span class="ws-badge">Chapter {chapter['chapter_num']}: {chapter['chapter_title']}</span>
        <span class="ws-badge">Subtopic {subtopic['code']}</span>
        <span class="ws-badge tier">{tier['label']}</span>
      </div>
      <div class="ws-header-top">
        <div>
          <h1 style="font-size: 1.75rem; margin-bottom: 8px;">{subtopic['code']} {subtopic['title']} &mdash; Sheet {tier['sheet_num']}</h1>
          <p style="color: var(--muted); font-size: 0.95rem; max-width: 680px;">{subtopic['focus']}</p>
        </div>
        <button onclick="window.print()" class="btn-primary no-print">Download PDF / Print</button>
      </div>
      <div class="student-strip">
        <div><strong>Name:</strong> ___________________________</div>
        <div><strong>Date:</strong> ______________</div>
        <div><strong>Score:</strong> _____ / {total_marks}</div>
      </div>
    </header>

    <h2 class="ws-sec-title">Section A: Multiple-Choice Questions (1 mark each)</h2>
    {"".join(mcq_blocks)}

    <h2 class="ws-sec-title">Section B: Short-Answer Fluency Questions</h2>
    {"".join(sa_blocks)}

    <h2 class="ws-sec-title">Section C: Problem-Solving &amp; Reasoning</h2>
    {"".join(ext_blocks)}

    <aside class="bundle-cta no-print">
      <div>
        <h3 style="margin-bottom: 4px;">Get All 330+ Year 10 &amp; 10A Worksheets + Worked Solutions (PDF Bundle)</h3>
        <p style="color: var(--muted); font-size: 0.93rem;">Download all 11 chapters (Easy, Moderate &amp; VCE-Prep Extension sheets) neatly organised into printable PDFs for <strong>AU$24.99</strong>.</p>
      </div>
      <a href="../grade-10-maths.html#bundle" class="btn-primary">Get Complete Bundle (AU$24.99) &rarr;</a>
    </aside>
  </main>

  <footer class="footer no-print">
    <div class="container footer-inner">
      <p>&copy; 2026 AustralianMathsTutors.com &bull; Victorian Curriculum Year 10 &amp; 10A Mathematics</p>
      <div class="footer-links">
        <a href="../grade-10-maths.html">All Year 10 Topics</a>
        <a href="../vce-specialist-methods.html">VCE Coaching</a>
        <a href="../sitemap.xml">Sitemap</a>
      </div>
    </div>
  </footer>
</body>
</html>
"""

def append_to_sitemap(url: str):
    if not SITEMAP_FILE.exists():
        return
    content = SITEMAP_FILE.read_text(encoding="utf-8")
    if url in content:
        return
    today_str = date.today().isoformat()
    entry = f"""  <url>
    <loc>{url}</loc>
    <lastmod>{today_str}</lastmod>
    <priority>0.8</priority>
  </url>
</urlset>"""
    updated = content.replace("</urlset>", entry)
    SITEMAP_FILE.write_text(updated, encoding="utf-8")

# ==========================================
# GUMROAD PDF COMPILER (11 CHAPTER PDFs)
# ==========================================
async def compile_chapter_pdfs(syllabus: list):
    from playwright.async_api import async_playwright
    PDF_OUT_DIR.mkdir(exist_ok=True)
    temp_dir = PDF_OUT_DIR / "_temp_pages"
    temp_dir.mkdir(exist_ok=True)

    print("\n--- Compiling 11 Merged Chapter PDFs for Gumroad ---")
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()

        for chapter in syllabus:
            ch_num = chapter["chapter_num"]
            ch_slug = slugify(chapter["chapter_title"])
            merger = PdfWriter()
            added_count = 0

            for sub in chapter["subtopics"]:
                sub_slug = f"{sub['code'].lower()}-{slugify(sub['title'])}"
                for tier in DIFFICULTY_TIERS:
                    html_file = WORKSHEETS_DIR / f"{sub_slug}-{tier['slug']}.html"
                    if html_file.exists():
                        pdf_part = temp_dir / f"{html_file.stem}.pdf"
                        await page.goto(html_file.resolve().as_uri(), wait_until="networkidle")
                        await page.wait_for_timeout(400)  # allow KaTeX rendering to finish
                        await page.pdf(
                            path=str(pdf_part),
                            format="A4",
                            margin={"top": "14mm", "bottom": "14mm", "left": "12mm", "right": "12mm"},
                            print_background=False
                        )
                        merger.append(str(pdf_part))
                        added_count += 1

            if added_count > 0:
                out_pdf = PDF_OUT_DIR / f"Chapter_{ch_num:02d}_{ch_slug}_({added_count}_Worksheets).pdf"
                merger.write(str(out_pdf))
                merger.close()
                print(f"[PDF READY] {out_pdf.name}")

        await browser.close()

# ==========================================
# MAIN EXECUTION LOOP
# ==========================================
def main():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY environment variable not found. Run: set GEMINI_API_KEY=your_key")

    client = genai.Client(api_key=api_key)
    WORKSHEETS_DIR.mkdir(exist_ok=True)

    syllabus = json.loads(SYLLABUS_FILE.read_text(encoding="utf-8"))
    total_tasks = sum(len(ch["subtopics"]) * len(DIFFICULTY_TIERS) for ch in syllabus)
    completed = 0

    print(f"Starting 3-Agent Pipeline for {total_tasks} Year 10 & 10A worksheets...\n")

    for chapter in syllabus:
        for subtopic in chapter["subtopics"]:
            sub_slug = f"{subtopic['code'].lower()}-{slugify(subtopic['title'])}"
            for tier in DIFFICULTY_TIERS:
                completed += 1
                filename = f"{sub_slug}-{tier['slug']}.html"
                filepath = WORKSHEETS_DIR / filename

                # Resume capability: skip if already generated
                if filepath.exists():
                    print(f"[{completed}/{total_tasks}] Skipping existing: {filename}")
                    continue

                print(f"[{completed}/{total_tasks}] Generating & Auditing: {filename} ...")
                try:
                    verified_data = generate_and_verify_worksheet(client, chapter, subtopic, tier)
                    html_output = render_html_page(chapter, subtopic, tier, verified_data, filename)
                    filepath.write_text(html_output, encoding="utf-8")
                    append_to_sitemap(f"{DOMAIN}/worksheets/{filename}")
                    print(f"   -> Saved {filename} & updated sitemap.xml")
                except Exception as e:
                    print(f"   [ERROR] Failed on {filename}: {e}")
                    print("   -> Pausing 30s before continuing (you can also re-run script anytime to resume)...")
                    time.sleep(30)

    # Compile all generated HTML files into 11 Chapter PDFs for Gumroad
    asyncio.run(compile_chapter_pdfs(syllabus))
    print("\nAll tasks complete! Ready to push to GitHub and upload gumroad_pdfs/ to Gumroad.")

if __name__ == "__main__":
    main()
