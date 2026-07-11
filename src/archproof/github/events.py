from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _PayloadModel(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class RepositoryPayload(_PayloadModel):
    id: int = Field(gt=0)
    full_name: str = Field(pattern=r"^[^/\s]+/[^/\s]+$")


class InstallationPayload(_PayloadModel):
    id: int = Field(gt=0)


class HeadPayload(_PayloadModel):
    sha: str = Field(min_length=7)


class PullRequestPayload(_PayloadModel):
    number: int = Field(gt=0)
    title: str = ""
    draft: bool = False
    head: HeadPayload


class PullRequestWebhook(_PayloadModel):
    action: str
    number: int = Field(gt=0)
    repository: RepositoryPayload
    installation: InstallationPayload
    pull_request: PullRequestPayload

    @model_validator(mode="after")
    def validate_pull_request_number(self) -> PullRequestWebhook:
        if self.number != self.pull_request.number:
            raise ValueError("top-level and nested pull request numbers must match")
        return self
