import re
from pathlib import Path

index_path = Path("index.html")
html = index_path.read_text(encoding="utf-8")

# Replace the hero section inside index.html
new_hero_inner = """
      <p class="eyebrow">1-on-1 Online Coaching</p>
      <h1>Math Coaching for Years 9 to 12 for ATAR Excellence</h1>
      <p class="hero-sub">Get all chapters practice worksheets for your child&rsquo;s grades for just AU$24.99 only.</p>
      <div class="trust-row">
        <span>Built by Expert Math Tutors</span>
      </div>
"""

# Match the <section class="hero">...</section> block (or <header class="hero"> if used)
pattern = re.compile(
    r'(<(?:section|div)\s+class="hero[^"]*"[^>]*>\s*<div\s+class="container[^"]*"[^>]*>)(.*?)(</div>\s*</(?:section|div)>)',
    re.DOTALL
)

if pattern.search(html):
    updated_html = pattern.sub(rf'\1{new_hero_inner}    \3', html, count=1)
    index_path.write_text(updated_html, encoding="utf-8")
    print("Successfully updated hero section in index.html.")
else:
    # Fallback: targeted string replacements if the hero wrapper uses different class names
    replacements = [
        ("1-on-1 Online Coaching • Sydney, Melbourne, Brisbane, Perth & Adelaide", "1-on-1 Online Coaching"),
        ("1-on-1 Online Coaching &bull; Sydney, Melbourne, Brisbane, Perth &amp; Adelaide", "1-on-1 Online Coaching"),
        ("First-Principles Australian Maths Coaching for Years 7–12 & ATAR Excellence", "Math Coaching for Years 9 to 12 for ATAR Excellence"),
        ("First-Principles Australian Maths Coaching for Years 7&ndash;12 &amp; ATAR Excellence", "Math Coaching for Years 9 to 12 for ATAR Excellence"),
        (
            "Personalised 1-on-1 tutoring across <strong>VCE Specialist & Methods</strong>, <strong>HSC Extension 1 & 2</strong>, <strong>QCE/WACE Senior Maths</strong>, and <strong>Years 7–10 Australian Curriculum</strong>—built around deep conceptual clarity rather than rote memorisation.",
            "Get all chapters practice worksheets for your child&rsquo;s grades for just AU$24.99 only."
        ),
        (
            "Personalised 1-on-1 tutoring across <strong>VCE Specialist &amp; Methods</strong>, <strong>HSC Extension 1 &amp; 2</strong>, <strong>QCE/WACE Senior Maths</strong>, and <strong>Years 7&ndash;10 Australian Curriculum</strong>&mdash;built around deep conceptual clarity rather than rote memorisation.",
            "Get all chapters practice worksheets for your child&rsquo;s grades for just AU$24.99 only."
        ),
    ]
    for old, new in replacements:
        html = html.replace(old, new)

    # Remove the two hero CTA buttons and clean up the trust strip
    html = re.sub(r'<a[^>]*>Book a 1-on-1 Diagnostic Session</a>\s*', '', html)
    html = re.sub(r'<a[^>]*>Download Free Formula &(?:amp;)? Exam Guides</a>\s*', '', html)
    html = re.sub(r'<span[^>]*>.*?IIT Guwahati.*?</span>\s*', '', html, flags=re.DOTALL)
    html = re.sub(r'<span[^>]*>.*?14\+ Years.*?</span>', '<span>Built by Expert Math Tutors</span>', html, flags=re.DOTALL)
    html = re.sub(r'<span[^>]*>.*?AEST / AEDT.*?</span>\s*', '', html, flags=re.DOTALL)

    index_path.write_text(html, encoding="utf-8")
    print("Applied targeted hero replacements to index.html.")