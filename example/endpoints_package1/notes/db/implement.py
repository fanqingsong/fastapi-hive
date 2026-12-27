
from sqlalchemy import Boolean, Column, Integer, String

from example.foundation.db import Base


class Note(Base):
    __tablename__ = "note"

    id = Column(Integer, primary_key=True)
    text = Column(String)
    completed = Column(Boolean)



