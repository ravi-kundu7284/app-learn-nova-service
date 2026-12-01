from typing import Literal

from pydantic import BaseModel, Field


class TutorRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=160)
    question: str = Field(min_length=3, max_length=4000)


class ContentGenerationRequest(BaseModel):
    content_type: Literal["lesson", "quiz", "practice_set", "study_plan"]
    topic: str = Field(min_length=2, max_length=160)
    difficulty: Literal["beginner", "intermediate", "advanced"] = "beginner"
    number_of_questions: int = Field(default=5, ge=1, le=10)


class AIResponse(BaseModel):
    content: str
    provider_model: str
    review_required: bool = False
    disclaimer: str
