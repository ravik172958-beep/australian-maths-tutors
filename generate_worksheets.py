import os
import re
import sys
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

# Free-tier safe pause between requests (~12 RPM max)
SLEEP_SECONDS = 5.0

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
# FREE-TIER MODEL DISCOVERY & RETRY HANDLER
# ==========================================
def slugify(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9\s-]", "", text).strip().lower()
    return re.sub(r"[\s-]+", "-", clean)

def get_free_tier_models(client: genai.Client) -> List[str]:
    """Selects only fast Flash models suitable for Free Tier quota."""
    preferred = [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
    ]
    try:
        live_names = {
            m.name.replace("models/", "")
            for m in client.models.list()
            if "generateContent" in (m.supported_actions or [])
        }
        matched = [m for m in preferred if m in live_names]
        if matched:
            print(f"Active Free-Tier models detected: {matched}\n")
            return matched
    except Exception:
        pass
    return preferred

ACTIVE_MODELS: List[str] = []

class DailyQuotaReached(Exception):
    pass

def generate_verified_worksheet(client: genai.Client, chapter: dict, subtopic: dict, tier: dict) -> WorksheetPayload:
    global ACTIVE_MODELS
    if not ACTIVE_MODELS:
        ACTIVE_MODELS = get_free_tier_models(client)

    prompt = f"""
You are a senior Victorian Curriculum (Year 10 & 10A) and VCE Mathematics author and Chief Examiner.
Generate AND mathematically verify a complete, original 10-question practice worksheet aligned strictly to:
- Chapter {chapter['chapter_num']}: {chapter['chapter_title']}
- Subtopic {subtopic['code']}: {subtopic['title']}
- Syllabus Scope: {subtopic['focus']}
- Difficulty Level: {tier['label']} — {tier['description']}

STRICT SYLLABUS & QUALITY RULES:
1. Stay 100% inside Subtopic {subtopic['code']}. Do NOT pull in concepts from later chapters.
2. Structure:
   - Q1 to Q4: 4 Multiple-Choice Questions (1 mark each), with realistic distractors based on common student sign/algebra errors.
   - Q5 to Q8: 4 Short-Answer Fluency Questions (3 marks each, with parts a, b, c).
   - Q9 to Q10: 2 Extended Problem-Solving / Reasoning Questions (3–4 marks each, with parts a, b, and optional c).
3. Self-Audit Before Output:
   - Double-check every arithmetic calculation, sign, algebraic simplification, and exact surd/fraction form.
   - Verify that `correct_letter` in Q1–Q4 matches the exact verified answer in `options`.
   - Ensure every `<svg>` diagram matches the exact numbers in the question text.
4. Formatting:
   - Wrap ALL mathematical expressions, equations, variables, and numbers with units in $...$ (inline) or $$...$$ (display).
   - Escape backslashes properly in JSON (e.g., \\frac, \\sqrt, \\sin, \\pi).
   - Use Australian spelling (factorise, rationalise, trapezium, centre).
   - Whenever a question involves geometry, coordinate grids, bearings, right/non-right triangles, graphs, or Venn diagrams, include a clean, accurately proportioned inline `<svg width="320" height="170" viewBox="0 0 320 170">` with `stroke="#38bdf8"` and light labels `fill="#f3f4f6"`. Otherwise set `svg_diagram` to null.
"""

    last_error = None
    for attempt in range(1, 6):
        for model_id in ACTIVE_MODELS:
            try:
                resp = client.models.generate_content(
                    model=model_id,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=WorksheetPayload,
                        temperature=0.3,
                    ),
                )
                payload = WorksheetPayload.model_validate_json(resp.text)
                time.sleep(SLEEP_SECONDS)
                return payload
            except Exception as e:
                last_error = e
                err_str = str(e)

                # Stop immediately if a prepay/billed key with $0 balance is used
                if "402" in err_str or "prepayment" in err_str.lower():
                    raise RuntimeError(
                        "This API key is attached to a $0 Prepay billing project. "
                        "Create a new API key in an unbilled Free-Tier project in Google AI Studio."
                    )

                # Stop cleanly if Free-Tier daily request quota is exhausted
                if "429" in err_str and ("per day" in err_str.lower() or "quota" in err_str.lower() and attempt >= 3):
                    raise DailyQuotaReached("Daily Free-Tier quota reached! Re-run this script tomorrow to resume automatically.")

                if "404" in err_str:
                    continue

                wait_time = attempt * 10
                print(f"      [Retry {attempt}/5 | {model_id}] Temporary server load, waiting {wait_time}s...")
                time.sleep(wait_time)

    raise RuntimeError(f"Failed after 5 retries: {last_error}")

# ==========================================
# HTML BUILDER & SITEMAP UPDATER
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
        <h3 style="margin-bottom: 4px;">Get All 320+ Year 10 &amp; 10A Worksheets + Worked Solutions (PDF Bundle)</h3>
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

    print("\n--- Compiling 11 Merged Chapter PDFs for Gumroad (Questions Followed by Separate Solutions Page) ---")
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
                        await page.wait_for_timeout(400)

                        # Move all solutions out of question cards and append them on a new page after the worksheet
                        await page.evaluate("""() => {
                            const main = document.querySelector('main.ws-wrap');
                            const headerTitle = document.querySelector('.ws-header h1')?.innerText || 'Worksheet';
                            const cards = Array.from(document.querySelectorAll('article.ws-card'));

                            const solSection = document.createElement('section');
                            solSection.className = 'pdf-solutions-section';

                            const heading = document.createElement('h2');
                            heading.className = 'ws-sec-title';
                            heading.textContent = `Answer Key & Worked Solutions — ${headerTitle}`;
                            solSection.appendChild(heading);

                            cards.forEach(card => {
                                const qNum = card.querySelector('.q-num')?.textContent?.trim() || '';
                                const details = card.querySelector('details.sol-box');
                                const solContent = details?.querySelector('.sol-content');

                                if (solContent) {
                                    const item = document.createElement('div');
                                    item.className = 'pdf-sol-item';

                                    const label = document.createElement('div');
                                    label.className = 'pdf-sol-qnum';
                                    label.textContent = `Question ${qNum.replace('.', '')}`;
                                    item.appendChild(label);

                                    item.appendChild(solContent.cloneNode(true));
                                    solSection.appendChild(item);
                                }

                                // Remove the solution box from the question card so students only see questions
                                if (details) details.remove();
                            });

                            main.appendChild(solSection);
                        }""")

                        await page.add_style_tag(content="""
                            @media print {
                                .pdf-solutions-section {
                                    page-break-before: always;
                                    break-before: page;
                                }
                                .pdf-sol-item {
                                    break-inside: avoid;
                                    margin-bottom: 12px;
                                    padding: 10px 12px;
                                    background: #f8fafc !important;
                                    color: #111827 !important;
                                    border: 1px solid #cbd5e1 !important;
                                    border-radius: 6px;
                                }
                                .pdf-sol-qnum {
                                    font-weight: 700;
                                    color: #0f172a !important;
                                    margin-bottom: 4px;
                                    font-size: 0.95rem;
                                }
                                .sol-content {
                                    background: transparent !important;
                                    color: #111827 !important;
                                    border: none !important;
                                    padding: 0 !important;
                                    margin-top: 0 !important;
                                }
                                .ans-correct { color: #047857 !important; }
                            }
                        """)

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
    syllabus = json.loads(SYLLABUS_FILE.read_text(encoding="utf-8"))

    # Compile-only mode: skips HTML generation and API key check
    if "--compile-only" in sys.argv:
        asyncio.run(compile_chapter_pdfs(syllabus))
        print("\nPDF recompilation complete! Ready to upload gumroad_pdfs/ to Gumroad.")
        return

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY environment variable not found. Run: set GEMINI_API_KEY=your_key")

    client = genai.Client(api_key=api_key)
    WORKSHEETS_DIR.mkdir(exist_ok=True)

    total_tasks = sum(len(ch["subtopics"]) * len(DIFFICULTY_TIERS) for ch in syllabus)
    completed = 0

    print(f"Starting Free-Tier Generator for {total_tasks} Year 10 & 10A worksheets...\n")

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

                print(f"[{completed}/{total_tasks}] Generating & Verifying: {filename} ...")
                try:
                    verified_data = generate_verified_worksheet(client, chapter, subtopic, tier)
                    html_output = render_html_page(chapter, subtopic, tier, verified_data, filename)
                    filepath.write_text(html_output, encoding="utf-8")
                    append_to_sitemap(f"{DOMAIN}/worksheets/{filename}")
                    print(f"   -> Saved {filename} & updated sitemap.xml")
                except DailyQuotaReached as dq:
                    print(f"\n[PAUSED] {dq}")
                    return
                except RuntimeError as re_err:
                    print(f"\n[STOPPED] {re_err}")
                    return
                except Exception as e:
                    print(f"   [ERROR] Skipped {filename} due to unexpected error: {e}")
                    time.sleep(15)

    # Compile all generated HTML files into 11 Chapter PDFs for Gumroad
    asyncio.run(compile_chapter_pdfs(syllabus))
    print("\nAll tasks complete! Ready to push to GitHub and upload gumroad_pdfs/ to Gumroad.")

if __name__ == "__main__":
    main()
