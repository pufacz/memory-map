from datetime import date as CalendarDate

from pydantic import ConfigDict
from sqlmodel import Field, SQLModel


class MemoryInput(SQLModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=120)
    date: CalendarDate
    notes: str = Field(default="", max_length=4000)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class Memory(MemoryInput, table=True):
    id: int | None = Field(default=None, primary_key=True)
    photo_key: str | None = None
    photo_type: str | None = None


class MemoryView(MemoryInput):
    id: int
    has_photo: bool

    @classmethod
    def of(cls, row: Memory):
        return cls.model_validate(
            row.model_dump(include=set(MemoryInput.model_fields))
            | {"id": row.id, "has_photo": bool(row.photo_key)}
        )
