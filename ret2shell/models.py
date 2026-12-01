from pydantic import BaseModel, Field


class History(BaseModel):
    score: float
    changed_at: int
    challenge_id: int | None = None
    blood_state: int | None = None


class Team(BaseModel):
    id: int
    name: str
    score: float
    tag: str | None = None
    history: list[History] = Field(default_factory=list)

    @property
    def label(self):
        # ret2shell renders team ids as zero-padded lowercase hex, e.g. #00000a.
        return f"{self.name} #{self.id:06x}"


class Tag(BaseModel):
    name: str
    primary: bool = False


class Challenge(BaseModel):
    id: int
    name: str
    score: float
    updated_at: int = 0
    tag: list[Tag] = Field(default_factory=list)

    @property
    def category(self):
        return (
            "/".join(t.name for t in self.tag if t.primary)
            or "/".join(t.name for t in self.tag)
            or "未分类"
        )

    @property
    def label(self):
        """Name plus every tag, e.g. "Profile (Tag1/Tag2)"."""
        tags = [t.name for t in self.tag]
        return f"{self.name} ({'/'.join(tags)})" if tags else self.name


class Notification(BaseModel):
    id: int
    title: str
    content: str
    published_at: int
