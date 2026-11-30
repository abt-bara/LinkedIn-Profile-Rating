"""
pdf_parser.py — LinkedIn PDF Parser (improved for 2-column layout)

LinkedIn PDFs have a known 2-column layout that confuses simple text extraction.
This parser handles it by:
1. Trying bounding-box based column separation
2. Falling back to raw text with smart section detection
3. Using page words with x-position to separate left/right columns
"""
import re
from pathlib import Path
from typing import Optional
import pdfplumber


# LinkedIn section headers (English + French)
SECTION_HEADERS = {
    "experience":      ["Experience", "Expérience professionnelle", "Professional Experience"],
    "education":       ["Education", "Formation", "Éducation"],
    "certifications":  ["Licenses & Certifications", "Certifications", "Licences et certifications"],
    "skills":          ["Skills", "Compétences"],
    "projects":        ["Projects", "Projets"],
    "recommendations": ["Recommendations", "Recommandations"],
    "languages":       ["Languages", "Langues"],
    "volunteer":       ["Volunteering", "Bénévolat"],
    "about":           ["Summary", "About", "Résumé", "À propos"],
    "courses":         ["Courses", "Cours"],
    "honors":          ["Honors & Awards", "Distinctions"],
}

# Flat set for fast lookup
ALL_HEADERS = {h.lower() for headers in SECTION_HEADERS.values() for h in headers}


def parse_linkedin_pdf(pdf_path: str) -> dict:
    """
    Parse a LinkedIn PDF and return a structured profile dict.
    Handles LinkedIn's 2-column layout.
    """
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    profile = {
        "name": "", "headline": "", "location": "",
        "about": "", "contact": "",
        "experience": [], "education": [], "certifications": [],
        "skills": [], "projects": [], "recommendations": [],
        "languages": [], "featured": "", "raw_text": "",
    }

    all_text_lines = []

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            # Strategy 1: extract words with positions → separate columns
            words = page.extract_words(x_tolerance=3, y_tolerance=3)
            if words:
                # LinkedIn PDFs have a left sidebar (~21-200px) and a main column (200+px)
                # The sidebar contains: Contact info, Top Skills, Certifications
                # The main column contains: Name, Headline, Education, Experience, etc.
                # We detect the split by finding the gap between left-side and right-side word clusters
                x_positions = sorted(set(round(w["x0"]) for w in words if w["x0"] > 100))
                # Main column starts at the first x > 150 that many words share
                # Safe default: use 200px as the split (works for standard LinkedIn PDF)
                main_col_start = 200.0
                if x_positions:
                    # Find first cluster of x > 150 (the main column)
                    candidates = [x for x in x_positions if x > 150]
                    if candidates:
                        main_col_start = float(candidates[0]) - 5

                # Sidebar = x0 < main_col_start, Main = x0 >= main_col_start
                sidebar_words = [w for w in words if w["x0"] < main_col_start]
                main_words    = [w for w in words if w["x0"] >= main_col_start]

                main_text    = _words_to_text(main_words)
                sidebar_text = _words_to_text(sidebar_words)

                # Sidebar: Top Skills, Certifications (small sidebar on left in LinkedIn PDFs)
                profile["_sidebar"] = profile.get("_sidebar", "") + "\n" + sidebar_text
                all_text_lines.extend(main_text.splitlines())
            else:
                # Fallback: plain text extraction
                text = page.extract_text() or ""
                all_text_lines.extend(text.splitlines())

    profile["raw_text"] = "\n".join(all_text_lines)
    _parse_lines(profile, all_text_lines)
    _extract_sidebar_skills(profile)

    return profile


def _words_to_text(words: list) -> str:
    """Reconstruct text from word objects, preserving line breaks."""
    if not words:
        return ""
    lines = []
    current_line_y = None
    current_line = []

    for word in sorted(words, key=lambda w: (round(w["top"], 1), w["x0"])):
        y = round(word["top"], 1)
        if current_line_y is None or abs(y - current_line_y) > 5:
            if current_line:
                lines.append(" ".join(current_line))
            current_line = [word["text"]]
            current_line_y = y
        else:
            current_line.append(word["text"])

    if current_line:
        lines.append(" ".join(current_line))

    return "\n".join(lines)


def _parse_lines(profile: dict, lines: list):
    """Walk lines and assign content to profile sections."""
    # First few lines = header info
    header_done = False
    header_lines = []

    current_section = None
    buffer = []

    def flush_buffer(section, buf):
        if not buf:
            return
        content = "\n".join(l for l in buf if l.strip())
        if not content:
            return
        if section == "about":
            profile["about"] = (profile["about"] + "\n" + content).strip()
        elif section in ("experience", "education", "certifications",
                         "skills", "projects", "recommendations", "languages"):
            profile[section].append(content)

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue

        # Detect section headers
        matched_section = _match_section(line)

        if matched_section:
            flush_buffer(current_section, buffer)
            buffer = []
            current_section = matched_section
            continue

        # First 10 non-empty non-header lines = name/headline/location/contact
        if not header_done and current_section is None:
            header_lines.append(line)
            if len(header_lines) >= 10:
                header_done = True
                _parse_header(profile, header_lines)
            continue

        buffer.append(line)

    flush_buffer(current_section, buffer)

    # If header wasn't extracted yet
    if not header_done and header_lines:
        _parse_header(profile, header_lines)


def _parse_header(profile: dict, lines: list):
    """Extract name, headline, location, contact from first few lines."""
    # From debug analysis of LinkedIn PDF structure:
    # Line format in main column (x >= 200):
    #   Line 1: "Elyes Temimi" (name)
    #   Line 2: "Computer Science Student | AI & Machine Learning Enthusiast |" (headline part 1)
    #   Line 3: "Python Developer" (headline continuation — no leading |)
    #   Line 4: "Ben Arous, Ben Arous, Tunisia" (location)
    #   Then education, etc.
    #
    # Sidebar column (x < 200) is handled separately via _extract_sidebar_skills

    name_set = False
    headline_set = False

    for i, line in enumerate(lines):
        line = line.strip()
        if not line:
            continue

        # Skip contact artifact lines (email, URLs, LinkedIn ID artifacts)
        if re.match(r'^[\w.+-]+@[\w.]+\.\w+$', line):
            profile["contact"] = profile.get("contact", "") + " " + line
            continue
        if re.match(r'^(http|www\.linkedin|www\.github|github\.com|linkedin\.com)', line.lower()):
            if "linkedin" in line.lower():
                profile["contact"] = profile.get("contact", "") + " LinkedIn:" + line
            elif "github" in line.lower():
                profile["contact"] = profile.get("contact", "") + " GitHub:" + line
            continue
        # Skip footer artifacts like "a41559314 (LinkedIn)"
        if re.match(r'^[a-z0-9]{8,}\s+\(LinkedIn\)', line, re.IGNORECASE):
            continue
        # Skip section headers
        if _match_section(line):
            break

        # Name: first real line that looks like a name (title case, no special chars)
        if not name_set and re.match(r'^[A-Z][a-z]+(\s+[A-Z][a-z]+)+$', line):
            profile["name"] = line
            name_set = True
            continue

        # Headline: line with pipe separator OR continuation of headline
        if not headline_set and "|" in line and len(line) > 15:
            profile["headline"] = line
            headline_set = True
            continue

        # Headline continuation: short line after headline with no | but looks like a job title
        if headline_set and not profile["location"] and len(line) > 3 and len(line) < 60:
            # Check it's not a location
            if not any(w in line.lower() for w in [
                "tunisia", "tunisie", "maroc", "algérie", "france", "canada",
                "ben arous", "tunis", "sfax", "sousse", "monastir", "ariana",
                "nabeul", "bizerte"
            ]):
                # Looks like a continuation of headline (title keywords)
                title_words = ["developer", "engineer", "student", "analyst", "designer",
                               "scientist", "intern", "manager", "architect", "consultant",
                               "researcher", "étudiant", "ingénieur"]
                if any(w in line.lower() for w in title_words) or (not profile["location"] and "|" not in line and len(line) < 40):
                    # Append as continuation — strip trailing | from previous part first
                    prev = profile["headline"].rstrip().rstrip("|").rstrip()
                    profile["headline"] = prev + " | " + line
                    continue

        # Location: contains known city/country names
        if not profile["location"] and any(w in line.lower() for w in [
            "tunisia", "tunisie", "maroc", "algérie", "france", "canada",
            "ben arous", "tunis", "sfax", "sousse", "monastir", "ariana",
            "manouba", "nabeul", "bizerte", "gabes", "gafsa", "algiers",
            "casablanca", "rabat", "paris", "montreal"
        ]):
            # Clean up duplicated city names (e.g. "Ben Arous, Ben Arous, Tunisia" → "Ben Arous, Tunisia")
            parts = [p.strip() for p in line.split(",")]
            seen = []
            for p in parts:
                if p not in seen:
                    seen.append(p)
            profile["location"] = ", ".join(seen)
            continue


def _match_section(line: str) -> Optional[str]:
    """Return section key if line matches a known header."""
    clean = line.strip().rstrip(":")
    for section, headers in SECTION_HEADERS.items():
        for h in headers:
            if clean.lower() == h.lower():
                return section
    return None


def _extract_sidebar_skills(profile: dict):
    """Extract skills and certs from the left-column sidebar text."""
    sidebar = profile.pop("_sidebar", "")
    if not sidebar:
        return

    lines = [l.strip() for l in sidebar.splitlines() if l.strip()]
    in_skills = False
    in_certs = False
    cert_buffer = []  # accumulate multi-line cert names

    def flush_cert():
        if cert_buffer:
            joined = " ".join(cert_buffer).strip()
            if joined:
                profile["certifications"].append(joined)
            cert_buffer.clear()

    for line in lines:
        # Skip artifacts
        if re.match(r'^page\s+\d+\s+of\s+\d+$', line.lower()):
            continue
        if re.match(r'^(contact|www\.|http)', line.lower()):
            continue

        if line.lower() in ("top skills", "skills", "compétences"):
            flush_cert()
            in_skills = True
            in_certs = False
            continue
        if line.lower() in ("certifications", "licenses & certifications", "licences et certifications"):
            flush_cert()
            in_certs = True
            in_skills = False
            continue

        if in_skills and len(line) < 60:
            # Avoid duplicating skills already added from main column
            if line not in profile["skills"]:
                profile["skills"].append(line)
        elif in_certs:
            # Multi-line cert: accumulate until we see a new cert (heuristic: new cert starts with capital)
            # Flush only if prev buffer has >= 5 words (enough to be a complete cert name)
            if cert_buffer and re.match(r'^[A-Z]', line):
                prev_word_count = len(" ".join(cert_buffer).split())
                if prev_word_count >= 5:
                    flush_cert()
            cert_buffer.append(line)

    flush_cert()  # flush last cert

    # Clean up education: remove PDF footer artifacts
    profile["education"] = [
        re.sub(r'\s*Page\s+\d+\s+of\s+\d+', '', e).strip()
        for e in profile["education"]
        if e.strip()
    ]


if __name__ == "__main__":
    import sys, json
    if len(sys.argv) > 1:
        result = parse_linkedin_pdf(sys.argv[1])
        display = {k: v for k, v in result.items() if k != "raw_text"}
        print(json.dumps(display, indent=2, ensure_ascii=False))
