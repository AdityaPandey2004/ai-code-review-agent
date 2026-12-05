from enum import StrEnum
from pydantic import BaseModel, Field, model_validator


MIN_CONFIDENCE = 0.80


class ReviewCategory(StrEnum):
    BUG = "bug"
    SECURITY = "security"
    PERFORMANCE = "performance"
    MAINTAINABILITY = "maintainability"
    STYLE = "style"
    TESTABILITY = "testability"


class ReviewSeverity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ReviewFinding(BaseModel):
    category: ReviewCategory
    severity: ReviewSeverity
    title: str = Field(min_length=3, max_length=120)
    description: str = Field(min_length=10)
    suggested_fix: str = Field(min_length=5)
    confidence: float = Field(ge=0.0, le=1.0, default=0.7)
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_line_range(self):
        if self.end_line < self.start_line:
            raise ValueError("end_line must be greater than or equal to start_line")
        return self


class ReviewResult(BaseModel):
    findings: list[ReviewFinding] = Field(default_factory=list)
    summary: str = Field(min_length=10)
    overall_risk: ReviewSeverity = ReviewSeverity.LOW