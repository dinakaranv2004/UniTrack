from abc import ABC, abstractmethod
from typing import List, Optional
from pydantic import BaseModel, Field


class ExternalRef(BaseModel):
    provider: str
    external_id: str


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
    external_refs: List[ExternalRef] = Field(default_factory=list)


class MediaProvider(ABC):
    name: str

    @abstractmethod
    async def search(self, query: str, media_type: Optional[str] = None) -> List[ExternalCandidate]:
        ...