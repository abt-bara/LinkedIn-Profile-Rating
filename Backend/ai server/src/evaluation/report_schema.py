"""
Report Schema — Pydantic models for structured evaluation output
"""
from pydantic import BaseModel, Field
from typing import Optional, Literal


class SectionEvaluation(BaseModel):
    score: int = Field(ge=0, le=100)
    verdict: Literal["good", "needs_work", "critical"]
    issues: list[str] = []
    compliments: list[str] = []
    action: str = ""


class HeadlineEvaluation(SectionEvaluation):
    current: str = ""
    suggestion: str = ""  # Rewritten headline example


class RecommendationsEvaluation(SectionEvaluation):
    count: int = 0


class CoherenceEvaluation(BaseModel):
    score: int = Field(ge=0, le=100)
    issues: list[str] = []
    verdict: Literal["coherent", "partially_coherent", "incoherent"]


class ImageEvaluation(BaseModel):
    image_type: Literal["profile_photo", "cover_banner", "unknown"]
    score: int = Field(ge=0, le=100)
    verdict: Literal["professional", "acceptable", "needs_improvement", "unprofessional"]
    issues: list[str] = []
    compliments: list[str] = []
    action: str = ""


class ProfileObjective(BaseModel):
    position_type: Literal["PFE", "Internship", "Part-time", "Summer", "Full-time"]
    domain: str  # "AI", "Data", "Web", "Network", "Cybersecurity", "DevOps", etc.
    level: str   # "Licence 1", "Licence 2", "Licence 3", "Master 1", "Master 2", "Doctorat", "Graduate"
    timeline: Optional[str] = None  # e.g., "2025", "June 2025"


class EvaluationReport(BaseModel):
    overall_score: int = Field(ge=0, le=100)
    score_band: Literal["Excellent", "Strong", "Average", "Weak", "Very Weak"]
    summary: str
    
    sections: dict = {}  # Flexible for now — will contain section evaluations
    
    coherence: CoherenceEvaluation
    top_3_priorities: list[str] = Field(min_length=1, max_length=3)
    domain_specific_feedback: str = ""
    positive_highlights: list[str] = []
    
    # Optional image evaluations (if screenshots provided)
    photo_evaluation: Optional[ImageEvaluation] = None
    cover_evaluation: Optional[ImageEvaluation] = None
    
    # Metadata
    objective: Optional[ProfileObjective] = None
    profile_name: str = ""
