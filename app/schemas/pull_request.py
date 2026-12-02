
from pydantic import BaseModel


class PullRequestInfo(BaseModel):
    number: int
    title: str
    author: str
    state: str
    base_branch: str
    head_branch: str


class ChangedFile(BaseModel):
    filename: str
    status: str
    additions: int
    deletions: int
    changes: int
    patch: str | None = None
