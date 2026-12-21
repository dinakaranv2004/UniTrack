import asyncio
from typing import List, Optional
import httpx
from ..config import settings
from .base import MediaProvider, ExternalCandidate

MB_SEARCH_URL = "https://musicbrainz.org/ws/2/recording/"


class MusicBrainzProvider(MediaProvider):
    name = "musicbrainz"

    async def search(self, query: str, media_type: Optional[str] = None) -> List[ExternalCandidate]:
        kind = (media_type or "").lower()
        if kind and kind not in {"song", "music", "audio", "track"}:
            return []

        headers = {
            "User-Agent": settings.musicbrainz_user_agent,
            "Accept": "application/json",
        }
        params = {"query": query, "fmt": "json", "limit": 10}

        async with httpx.AsyncClient(timeout=15.0, headers=headers) as client:
            resp = None
            for attempt in range(3):
                resp = await client.get(MB_SEARCH_URL, params=params)
                if resp.status_code != 503 or attempt == 2:
                    break
                retry_after = resp.headers.get("Retry-After")
                wait = float(retry_after) if retry_after and retry_after.isdigit() else 1.5 * (attempt + 1)
                await asyncio.sleep(min(wait, 5.0))
            resp.raise_for_status()
            recordings = resp.json().get("recordings", [])

        results: List[ExternalCandidate] = []
        for rec in recordings:
            title = rec.get("title") or query
            credits = rec.get("artist-credit") or []
            artist_names = ", ".join(
                c.get("name") for c in credits if isinstance(c, dict) and c.get("name")
            )
            display_title = f"{title} — {artist_names}" if artist_names else title

            length_ms = rec.get("length")
            duration_sec = round(length_ms / 1000) if isinstance(length_ms, (int, float)) else None

            results.append(
                ExternalCandidate(
                    provider=self.name,
                    external_id=str(rec["id"]),
                    title=display_title,
                    media_type="Song",
                    language=None,
                    total_units=duration_sec,
                    unit_label="sec",
                    cover_url=None,
                )
            )
        return results