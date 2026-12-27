from fastapi import FastAPI
from fastapi_hive.ioc_framework.foundation_container import FoundationMeta
from fastapi_sqlalchemy import DBSessionMiddleware
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base

from example.foundation.config import DATABASE_URL

Base = declarative_base()
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)


def add_db_middleware(app: FastAPI, foundation: FoundationMeta):
    app.add_middleware(DBSessionMiddleware, db_url=DATABASE_URL)


def create_all_tables(app: FastAPI):
    Base.metadata.create_all(engine)
