import os

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker, declarative_base
from dotenv import load_dotenv


# Load environment variables from .env (for local development)
load_dotenv()


# Read the database URL from the environment.
# On Render, this is set in the Environment tab.
# Locally, this comes from the .env file.
DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    database_parts = {
        "host": os.getenv("DB_HOST"),
        "port": os.getenv("DB_PORT"),
        "database": os.getenv("DB_NAME"),
        "username": os.getenv("DB_USER"),
        "password": os.getenv("DB_PASSWORD"),
    }
    missing_parts = [
        key for key, value in database_parts.items()
        if not value
    ]
    if missing_parts:
        raise ValueError(
            "Set DATABASE_URL or all of DB_HOST, DB_PORT, DB_NAME, "
            "DB_USER, and DB_PASSWORD in .env."
        )

    DATABASE_URL = URL.create(
        "postgresql+psycopg2",
        username=database_parts["username"],
        password=database_parts["password"],
        host=database_parts["host"],
        port=int(database_parts["port"]),
        database=database_parts["database"],
    ).render_as_string(hide_password=False)

# Render provides URLs starting with postgres:// or postgresql://
# SQLAlchemy 2.x defaults to the psycopg (v3) driver for those,
# but this project uses psycopg2. Force the driver explicitly.
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://",
        "postgresql+psycopg2://",
        1
    )
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://",
        "postgresql+psycopg2://",
        1
    )


# Create database engine
engine = create_engine(DATABASE_URL, echo=True)


# Create database sessions
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)


# Base class for database models
Base = declarative_base()
