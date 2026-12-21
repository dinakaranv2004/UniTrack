from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from .config import settings

raw_url = (settings.database_url or "").strip()
if "://" in raw_url:
    scheme, rest = raw_url.split("://", 1)
    if scheme in {"postgres", "postgresql", "postgresql+psycopg", "postgresql+psycopg3"}:
        db_url = f"postgresql+psycopg2://{rest}"
    else:
        db_url = raw_url
else:
    db_url = raw_url

connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}
engine_options = {"pool_pre_ping": True, "pool_recycle": 3600}
if not db_url.startswith("sqlite"):
    engine_options.update(pool_size=5, max_overflow=5)

engine = create_engine(
    db_url,
    connect_args=connect_args,
    **engine_options,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()