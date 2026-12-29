"""Workspace-independent contracts and review transitions for educational shorts."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

BUCKET = "foundry-content"
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Text = Annotated[str, StringConstraints(min_length=1, max_length=200)]
Phase = Literal["I", "II"]
Action = Literal["manifest", "graphic", "script", "audio", "video", "save", "cancel"]
LAYOUTS = {"Understand": "Diagram", "Solve": "Panels", "Memorize": "Table"}


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Style(Contract):
    brand: Text
    audience: Text = "General learners"
    tone: Text = "Direct and conversational"
    art: Text = "Minimal, high contrast, technical illustration"
    guide: str = Field(default="", max_length=4000)
    ink: Color = "#182A43"
    paper: Color = "#FFFFFF"
    accent: Color = "#116D73"
    font: Literal["Arial", "Georgia", "monospace"] = "Arial"


class Brief(Contract):
    phase: Phase
    title: Text
    excerpt: str | None = Field(default=None, min_length=1, max_length=16000)
    wiki_id: UUID | None = None
    mode: Literal["Understand", "Solve", "Memorize"]
    layout: Literal["Auto", "Diagram", "Panels", "Table"]
    seconds: Literal[30, 60, 90]
    icon: Text | None = None
    illustrate: bool = False

    @model_validator(mode="after")
    def check_source(self):
        if bool(self.excerpt) == bool(self.wiki_id):
            raise ValueError("Choose exactly one source.")
        if self.layout == "Auto":
            self.layout = LAYOUTS[self.mode]
        if self.illustrate and self.icon:
            raise ValueError("Choose an icon or a generated image.")
        return self


class Point(Contract):
    label: str = Field(min_length=1, max_length=28)
    detail: str = Field(min_length=1, max_length=90)
    evidence: str = Field(min_length=1, max_length=500)


class Manifest(Contract):
    headline: str = Field(min_length=1, max_length=56)
    points: list[Point] = Field(min_length=2, max_length=4)
    takeaway: str = Field(min_length=1, max_length=110)

    def grounded(self, source):
        if any(point.evidence not in source for point in self.points):
            raise ValueError("Each evidence field must quote the source exactly.")
        return self.model_dump()


class Review(Contract):
    revision: int = Field(ge=0)
    action: Action
    manifest: Manifest | None = None
    script: str | None = Field(default=None, min_length=1, max_length=2400)


def prepare(project, review):
    """Only commit edits and invalidate downstream files when a stage succeeds."""
    action = review.action
    files = project["files"]
    if action == "manifest":
        return {"files": {}, "script": None}
    if action == "graphic" and project["manifest"] and review.manifest:
        data = review.manifest.grounded(project["config"]["excerpt"])
        return {"manifest": data, "files": {}, "script": None}
    if action == "script" and "png" in files:
        return {"files": {"png": files["png"]}}
    if action == "audio" and project["script"] and review.script:
        return {"script": review.script, "files": {"png": files["png"]}}
    if action == "video" and "mp3" in files:
        return {"files": {k: files[k] for k in ("png", "mp3")}}
    if action == "save" and "mp4" in files and "artifact" not in files:
        return {"files": dict(files)}
    raise ValueError("Complete the preceding review first.")
