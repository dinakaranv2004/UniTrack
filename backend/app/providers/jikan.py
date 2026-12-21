from typing import List, Optional
import httpx
from .base import MediaProvider, ExternalCandidate

JIKAN_BASE = "https://api.jikan.moe/v4"


class JikanProvider(MediaProvider):
    name = "jikan"

    async def search(self, query: str, media_type: Optional[str] = None) -> List[ExternalCandidate]:
        kind = (media_type or "").lower()
        if kind and kind not in {"anime", "manga", "manhwa"}:
            return []
        endpoint = "manga" if (media_type or "").lower() in {"manga", "manhwa"} else "anime"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(f"{JIKAN_BASE}/{endpoint}", params={"q": query, "limit": 10})
            resp.raise_for_status()
            data = resp.json().get("data", [])

        results: List[ExternalCandidate] = []
        for row in data:
            is_manga = endpoint == "manga"
            results.append(
                ExternalCandidate(
                    provider=self.name,
                    external_id=str(row["mal_id"]),
                    title=row.get("title_english") or row.get("title") or query,
                    media_type="Manga" if is_manga else "Anime",
                    language="Japanese",
                    total_units=row.get("chapters") if is_manga else row.get("episodes"),
                    unit_label="ch" if is_manga else "ep",
                    cover_url=((row.get("images") or {}).get("jpg") or {}).get("image_url"),
                )
            )
        return results