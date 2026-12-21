from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import relationship
from .database import Base


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    display_name = Column(String(100), nullable=False)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    entries = relationship("UserMediaEntry", back_populates="user", cascade="all, delete-orphan")


class UserMediaEntry(Base):
    __tablename__ = "user_media_entries"
    __table_args__ = (UniqueConstraint("user_id", "media_item_id", name="uq_user_media"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    media_item_id = Column(Integer, ForeignKey("media_items.id", ondelete="CASCADE"), nullable=False, index=True)
    custom_title = Column(String(255), nullable=True)
    custom_language = Column(String(100), nullable=True)
    status = Column(String(40), default="Plan to Consume", nullable=False)
    progress = Column(Integer, default=0, nullable=False)
    total_units = Column(Integer, nullable=True)
    unit_label = Column(String(20), default="ep", nullable=False)
    rating = Column(Float, nullable=True)
    notes = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user = relationship("User", back_populates="entries")
    media_item = relationship("MediaItem", back_populates="entries")

class MediaItem(Base):
    __tablename__ = "media_items"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), index=True, nullable=False)
    media_type = Column(String(50), index=True, nullable=False)
    language = Column(String(50), index=True, nullable=False)
    cover_url = Column(String(1000), nullable=True)
    status = Column(String(50), index=True, default="Plan to Consume")
    progress = Column(Integer, default=0)
    total_units = Column(Integer, nullable=True)
    unit_label = Column(String(20), default="ep")
    rating = Column(Float, nullable=True)
    notes = Column(Text, nullable=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    external_refs = relationship(
        "MediaExternalRef", back_populates="media_item", cascade="all, delete-orphan"
    )
    entries = relationship("UserMediaEntry", back_populates="media_item", cascade="all, delete-orphan")



class MediaExternalRef(Base):
    __tablename__ = "media_external_refs"
    __table_args__ = (UniqueConstraint("provider", "external_id", name="uq_provider_ext_id"),)

    id = Column(Integer, primary_key=True, index=True)
    media_item_id = Column(Integer, ForeignKey("media_items.id", ondelete="CASCADE"), nullable=False)
    provider = Column(String(40), nullable=False)
    external_id = Column(String(100), nullable=False)

    media_item = relationship("MediaItem", back_populates="external_refs")