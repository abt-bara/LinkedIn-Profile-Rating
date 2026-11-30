# LinkedIn Profile Evaluation — Overall Scoring & Coherence Framework

## Source: Khormologia Video (May 2024) + LinkedIn Best Practices

---

## The Khormologia Scoring Benchmark

> A LinkedIn profile should score **above 70%** (on Resume Worded or equivalent) to be considered professionally optimized.

### Score Bands

| Score | Level | Meaning |
|-------|-------|---------|
| 90–100% | Excellent | Top 5% — recruiters will find you |
| 75–89% | Strong | Well-optimized, competitive |
| 60–74% | Average | Present but won't stand out |
| 40–59% | Weak | Missing key sections or poor quality |
| 0–39% | Very Weak | Effectively invisible to recruiters |

---

## Profile Completeness Checklist (From Khormologia's 9-Page Checklist)

### Section 1: Top Card
- [ ] Professional headshot (not casual, not group photo)
- [ ] No #OpenToWork public frame
- [ ] Custom banner (not default grey)
- [ ] Banner communicates role + skills within 3 seconds
- [ ] Headline: Role + 3 keywords
- [ ] First 50 chars of headline are strong
- [ ] Custom URL (firstname-lastname format)
- [ ] Portfolio link in contact section
- [ ] Company/university linked

### Section 2: About/Summary
- [ ] Section exists and is not empty
- [ ] Written in one consistent language
- [ ] No copy-paste from other sections
- [ ] 10+ target JD keywords embedded
- [ ] Ends with call-to-action / what you're seeking
- [ ] Minimum 3 paragraphs

### Section 3: Featured
- [ ] No CV uploaded
- [ ] No cover letter uploaded
- [ ] Contains project links, achievements, or portfolio
- [ ] All items are professional and relevant

### Section 4: Experience
- [ ] At least 1 experience entry
- [ ] Every bullet uses action verbs (not "responsible for")
- [ ] At least one quantified result per entry
- [ ] ≤5 skills tagged per entry
- [ ] Dates are complete (month + year)
- [ ] Employer linked to LinkedIn page

### Section 5: Education
- [ ] Complete (university, degree, field, dates)
- [ ] University linked to LinkedIn page
- [ ] Relevant coursework listed (not irrelevant general courses)
- [ ] Extracurricular activities if student

### Section 6: Certifications
- [ ] Only professional/exam-based certifications listed
- [ ] No watch-only attendance certificates
- [ ] Credential IDs included if applicable

### Section 7: Projects
- [ ] At least 1 project (for students: required)
- [ ] Each project has: description, skills, result, link
- [ ] Keywords match target domain

### Section 8: Skills
- [ ] Top 10 skills ordered by JD relevance
- [ ] At least 5 endorsed skills
- [ ] Technical skills dominate top 10 (for IT roles)

### Section 9: Recommendations
- [ ] At least 1 recommendation
- [ ] Recommendation mentions specific skills/quality
- [ ] Recommender is relevant (supervisor, professor, colleague)

### Section 10: Activity
- [ ] Custom URL set
- [ ] No controversial activity visible
- [ ] At least some professional posts or comments visible
- [ ] Language consistency throughout entire profile

---

## Coherence Analysis Framework

### What Coherence Means

> Every section of a LinkedIn profile must tell a **consistent story** pointing toward the user's objective.

Coherence checks for:
1. **Title ↔ Domain alignment** — Does "Computer Science Student" match "AI Engineering" goal?
2. **Skills ↔ Headline alignment** — Do listed skills match headline keywords?
3. **Experience ↔ Objective alignment** — Do past roles support the target position?
4. **About ↔ Everything else** — Does the About section summary match what's shown?
5. **Language consistency** — Is everything in one language?

### Coherence Score Calculation

```
Coherence = (Aligned elements / Total elements) × 100

Aligned elements: sections that point toward the same stated objective
Total elements: all filled profile sections
```

### Example Coherence Issues

| Issue | Severity |
|-------|---------|
| Headline says "Computer Science Student" but wants AI PFE | High — Must fix immediately |
| About mentions Python but no Python in skills | Medium — Add to skills |
| Experience shows only web projects but targeting AI role | High — Add ML projects or reframe |
| Some sections in French, others in English | High — Pick one language |
| Certifications don't relate to target domain | Low — Can add relevant ones |
| No recommendation but 5 years experience | High — Get at least one |

---

## Evaluation Report Structure

```json
{
  "profile_id": "user_session_id",
  "objective": {
    "position_type": "PFE | Internship | Part-time | Summer | Full-time",
    "domain": "AI | Data | Web | Network | Cybersecurity | DevOps | ...",
    "level": "Licence 1-3 | Master 1-2 | Doctorat | Graduate"
  },
  "overall_score": 0-100,
  "score_band": "Excellent | Strong | Average | Weak | Very Weak",
  "sections": {
    "photo": { "score": 0-100, "verdict": "good|needs_work|critical", "issues": [], "compliments": [], "action": "" },
    "cover": { "score": 0-100, "verdict": "...", "issues": [], "compliments": [], "action": "" },
    "headline": { "score": 0-100, "current": "", "suggestion": "", "issues": [], "action": "" },
    "about": { "score": 0-100, "issues": [], "compliments": [], "action": "" },
    "experience": { "score": 0-100, "issues": [], "compliments": [], "action": "" },
    "education": { "score": 0-100, "issues": [], "action": "" },
    "certifications": { "score": 0-100, "issues": [], "action": "" },
    "projects": { "score": 0-100, "issues": [], "action": "" },
    "skills": { "score": 0-100, "issues": [], "action": "" },
    "recommendations": { "score": 0-100, "count": 0, "action": "" },
    "activity": { "score": 0-100, "issues": [], "action": "" }
  },
  "coherence": {
    "score": 0-100,
    "issues": []
  },
  "top_3_priorities": ["action 1", "action 2", "action 3"],
  "summary": "Overall narrative summary of the profile evaluation"
}
```

---

## Scoring Weights by Section

| Section | Weight in Overall Score |
|---------|------------------------|
| Headline | 20% |
| About/Summary | 15% |
| Experience | 15% |
| Skills + Endorsements | 12% |
| Recommendations | 10% |
| Projects | 10% |
| Photo | 8% |
| Education | 5% |
| Cover/Banner | 5% |
| Certifications | 3% |
| Activity | 3% |
| **Coherence Modifier** | ±10% (applied to final score) |

---

## Domain-Specific Evaluation Adjustments

### For AI / Machine Learning PFE:
- Boost weight of: Python, ML frameworks in skills; Projects with ML results
- Penalize more: Generic "CS Student" headline; No GitHub; No ML projects
- Suggested headline template: `AI Engineering Student | Machine Learning | Python | TensorFlow | Seeking PFE 2025`

### For Data Engineering PFE:
- Boost weight of: SQL, ETL, Spark in skills; Data pipeline projects
- Penalize more: No data-related projects; No SQL skills

### For Network / IT Internship:
- Boost weight of: CCNA, Cisco, TCP/IP certifications and skills
- Penalize more: No networking tools mentioned; No lab projects

### For Cybersecurity:
- Boost weight of: Security certifications (not just courses); CTF participation
- Penalize more: No GitHub/security portfolio; No practical project

### For Full-Stack Web Dev:
- Boost weight of: GitHub with public repos; Deployed project links
- Penalize more: No live demos; Skills without proof in projects
