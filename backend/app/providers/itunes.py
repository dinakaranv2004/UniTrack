from typing import List, Optional
import httpx
from .base import MediaProvider, ExternalCandidate

ITUNES_SEARCH_URL = "https://itunes.apple.com/search"


class ITunesProvider(MediaProvider):
    name = "itunes"

    async def search(self, query: str, media_type: Optional[str] = None) -> List[ExternalCandidate]:
        kind = (media_type or "").lower()
        if kind and kind not in {"song", "music", "audio", "track"}:
            return []

        params = {
            "term": query,
            "media": "music",
            "entity": "song",
            "limit": 10,
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(ITUNES_SEARCH_URL, params=params)
            resp.raise_for_status()
            tracks = resp.json().get("results", [])

        results: List[ExternalCandidate] = []
        for t in tracks:
            title = t.get("trackName") or query
            artist = t.get("artistName")
            display_title = f"{title} - {artist}" if artist else title

            length_ms = t.get("trackTimeMillis")
            duration_sec = round(length_ms / 1000) if isinstance(length_ms, (int, float)) else None

            results.append(
                ExternalCandidate(
                    provider=self.name,
                    external_id=str(t.get("trackId")),
                    title=display_title,
                    media_type="Song",
                    language=None,
                    total_units=duration_sec,
                    unit_label="sec",
                    cover_url=t.get("artworkUrl100"),
                )
            )
        return results