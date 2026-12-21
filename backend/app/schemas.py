from typing import Literal, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------- jobs
class JobBase(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    company: str = ""
    location: str = ""
    employment_type: str = "Full-time"
    seniority: str = ""
    description: str = Field(..., min_length=20)
    responsibilities: list[str] = []
    must_have_skills: list[str] = []
    nice_to_have_skills: list[str] = []
    min_years_experience: float = Field(0, ge=0, le=50)
    education_level: Literal["none", "highschool", "diploma", "bachelor", "master", "phd"] = "none"
    domain_keywords: list[str] = []


class JobCreate(JobBase):
    pass


class JobUpdate(BaseModel):
    title: Optional[str] = None
    company: Optional[str] = None
    location: Optional[str] = None
    employment_type: Optional[str] = None
    seniority: Optional[str] = None
    description: Optional[str] = None
    responsibilities: Optional[list[str]] = None
    must_have_skills: Optional[list[str]] = None
    nice_to_have_skills: Optional[list[str]] = None
    min_years_experience: Optional[float] = None
    education_level: Optional[str] = None
    domain_keywords: Optional[list[str]] = None
    status: Optional[Literal["open", "closed", "draft"]] = None


class JobAnalyzeRequest(BaseModel):
    description: str = Field(..., min_length=40, description="Raw job description text")
    title: str = ""


# ---------------------------------------------------------------- candidates
class CandidateTextCreate(BaseModel):
    text: str = Field(..., min_length=40)
    filename: str = "pasted-profile.txt"
    blind: bool = False


# ---------------------------------------------------------------- screening
class Weights(BaseModel):
    skills: float = Field(0.40, ge=0)
    experience: float = Field(0.20, ge=0)
    semantic: float = Field(0.15, ge=0)
    education: float = Field(0.10, ge=0)
    quality: float = Field(0.15, ge=0)

    def normalised(self) -> "Weights":
        total = self.skills + self.experience + self.semantic + self.education + self.quality
        if total <= 0:
            return Weights()
        return Weights(
            skills=self.skills / total,
            experience=self.experience / total,
            semantic=self.semantic / total,
            education=self.education / total,
            quality=self.quality / total,
        )


class ScreeningRunRequest(BaseModel):
    job_id: str
    candidate_ids: Optional[list[str]] = None  # None => all candidates
    force: bool = False  # re-screen candidates that already have a result
    blind: bool = False  # strip name / contact details before the LLM sees the profile


class RerankRequest(BaseModel):
    weights: Weights = Weights()
    min_score: float = 0
    required_skills: list[str] = []  # candidate must have ALL of these (post-filter)
    status: Optional[str] = None
    limit: int = 200


class CompareRequest(BaseModel):
    job_id: str
    candidate_ids: list[str] = Field(..., min_length=2, max_length=4)
    weights: Optional[Weights] = None
    blind: bool = False


# ---------------------------------------------------------------- shortlist
DecisionStatus = Literal["pending", "shortlisted", "interview", "on_hold", "rejected"]


class DecisionRequest(BaseModel):
    status: DecisionStatus
    note: str = ""
    reviewer: str = "Recruiter"


class NoteRequest(BaseModel):
    note: str = Field(..., min_length=1)
    reviewer: str = "Recruiter"


# ---------------------------------------------------------------- copilot
class CopilotRequest(BaseModel):
    question: str = Field(..., min_length=2)
    job_id: Optional[str] = None
    history: list[dict] = []
    blind: bool = False
