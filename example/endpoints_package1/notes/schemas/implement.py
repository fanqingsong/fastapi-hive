from pydantic import BaseModel, ConfigDict


class NoteIn(BaseModel):
    text: str
    completed: bool


class Note(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str
    completed: bool
