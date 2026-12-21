from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    display_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)
    invite_code: Optional[str] = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: int
    email: EmailStr
    display_name: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class ExternalRefOut(BaseModel):
    provider: str
    external_id: str
    model_config = ConfigDict(from_attributes=True)


class ExternalCandidate(BaseModel):
    provider: str
    external_id: str
    title: str
    media_type: str
    language: Optional[str] = None
    total_units: Optional[int] = None
    unit_label: str = "ep"
    cover_url: Optional[str] = None
    backdrop_url: Optional[str] = None
    rating: Optional[float] = None
    release_date: Optional[str] = None
    providers: List[str] = Field(default_factory=list)
    external_refs: List[ExternalRefOut] = Field(default_factory=list)


class MediaItemSummary(BaseModel):
    id: int
    title: str
    media_type: str
    language: Optional[str] = None
    cover_url: Optional[str] = None
    external_refs: List[ExternalRefOut] = Field(default_factory=list)
    model_config = ConfigDict(from_attributes=True)


class MediaCreate(BaseModel):
    title: str
    media_type: str
    language: Optional[str] = None
    status: str = "Plan to Consume"
    progress: int = Field(default=0, ge=0)
    total_units: Optional[int] = Field(default=None, ge=1)
    unit_label: str = "ep"
    rating: Optional[float] = Field(default=None, ge=0, le=10)
    notes: Optional[str] = None
    cover_url: Optional[str] = None
    external_refs: List[ExternalRefOut] = Field(default_factory=list)


class EntryCreate(BaseModel):
    media_item_id: int
    status: str = "Plan to Consume"
    progress: int = Field(default=0, ge=0)
    total_units: Optional[int] = Field(default=None, ge=1)
    unit_label: str = "ep"
    rating: Optional[float] = Field(default=None, ge=0, le=10)
    notes: Optional[str] = None


class MediaUpdate(BaseModel):
    custom_title: Optional[str] = None
    custom_language: Optional[str] = None
    status: Optional[str] = None
    progress: Optional[int] = Field(default=None, ge=0)
    total_units: Optional[int] = Field(default=None, ge=1)
    unit_label: Optional[str] = None
    rating: Optional[float] = Field(default=None, ge=0, le=10)
    notes: Optional[str] = None


class MediaResponse(BaseModel):
    id: int
    media_item_id: int
    title: str
    language: Optional[str] = None
    custom_title: Optional[str] = None
    custom_language: Optional[str] = None
    media_type: str
    cover_url: Optional[str] = None
    status: str
    progress: int
    total_units: Optional[int] = None
    unit_label: str
    rating: Optional[float] = None
    notes: Optional[str] = None
    updated_at: datetime
    external_refs: List[ExternalRefOut] = Field(default_factory=list)
    model_config = ConfigDict(from_attributes=True)


class UserEntryResponse(BaseModel):
    id: int
    user_id: int
    media_item_id: int
    status: str
    progress: int
    total_units: Optional[int] = None
    unit_label: str
    rating: Optional[float] = None
    notes: Optional[str] = None
    updated_at: datetime
    media_item: MediaItemSummary
    model_config = ConfigDict(from_attributes=True)