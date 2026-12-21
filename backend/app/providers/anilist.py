import asyncio
import logging
from typing import Any, Dict, List, Optional
import httpx
from ..services.cache import cache
from .base import MediaProvider, ExternalCandidate

ANILIST_URL = "https://graphql.anilist.co"
COUNTRY_TO_LANG = {"JP": "Japanese", "KR": "Korean", "CN": "Chinese", "EN": "English"}
logger = logging.getLogger(__name__)

QUERY = """
query ($search: String, $type: MediaType) {
  Page(page: 1, perPage: 10) {
    media(search: $search, type: $type) {
      id
      type
      format
      countryOfOrigin
      episodes
      chapters
      title { romaji english native }
      coverImage { large }
    }
  }
}
"""

class AniListProvider(MediaProvider):
    name = "anilist"

    async def _query(self, query: str, variables: Dict[str, Any]) -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=15.0, trust_env=True) as client:
            for attempt in range(3):
                response = None
                try:
                    response = await client.post(
                        ANILIST_URL,
                        json={"query": query, "variables": variables},
                    )
                    if response.status_code == 429:
                        logger.warning("AniList rate limit reached (attempt %s/3)", attempt + 1)
                    response.raise_for_status()
                    payload = response.json()
                    if payload.get("errors"):
                        messages = "; ".join(
                            error.get("message", "GraphQL error")
                            for error in payload["errors"]
                            if isinstance(error, dict)
                        )
                        logger.warning("AniList GraphQL errors: %s", messages or "unspecified error")
                        raise RuntimeError(messages or "AniList returned a GraphQL error")
                    return payload
                except httpx.HTTPStatusError as exc:
                    retryable = exc.response.status_code == 429 or exc.response.status_code >= 500
                    logger.warning(
                        "AniList HTTP request failed with status %s (attempt %s/3)",
                        exc.response.status_code,
                        attempt + 1,
                    )
                    if not retryable or attempt == 2:
                        raise
                    retry_after = exc.response.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after and retry_after.isdigit() else 0.5 * (attempt + 1)
                    await asyncio.sleep(min(delay, 5.0))
                except (httpx.TimeoutException, httpx.RequestError) as exc:
                    logger.warning("AniList request failed (attempt %s/3): %s", attempt + 1, exc)
                    if attempt == 2:
                        raise
                    retry_after = response.headers.get("Retry-After") if response is not None else None
                    delay = float(retry_after) if retry_after and retry_after.isdigit() else 0.5 * (attempt + 1)
                    await asyncio.sleep(min(delay, 5.0))
        raise RuntimeError("AniList request failed")

    @staticmethod
    def _candidate(media: Dict[str, Any], category: str) -> ExternalCandidate:
        titles = media.get("title") or {}
        title = titles.get("english") or titles.get("romaji") or "Untitled"
        image = media.get("coverImage") or {}
        date = media.get("startDate") or {}
        year, month, day = date.get("year"), date.get("month"), date.get("day")
        release_date = None
        if year:
            release_date = f"{year:04d}"
            if month:
                release_date += f"-{month:02d}"
                if day:
                    release_date += f"-{day:02d}"

        is_anime = category == "anime"
        is_manhwa = category == "manhwa"
        score = media.get("averageScore")
        return ExternalCandidate(
            provider="anilist",
            external_id=str(media["id"]),
            title=title,
            media_type={"anime": "Anime", "manga": "Manga", "manhwa": "Manhwa"}[category],
            language="Korean" if is_manhwa else "Japanese",
            total_units=media.get("episodes") if is_anime else media.get("chapters"),
            unit_label="ep" if is_anime else "ch",
            cover_url=image.get("extraLarge") or image.get("large"),
            rating=score / 10 if score is not None else None,
            release_date=release_date,
        )

    @staticmethod
    def _feed_query(
        country: Optional[str],
        status: Optional[str],
        status_in: Optional[List[str]] = None,
    ) -> str:
        declarations = ["$page: Int!", "$perPage: Int!", "$type: MediaType!", "$sort: [MediaSort]"]
        filters = ["type: $type", "sort: $sort"]
        if country:
            declarations.append("$countryOfOrigin: CountryCode")
            filters.append("countryOfOrigin: $countryOfOrigin")
        if status:
            declarations.append("$status: MediaStatus")
            filters.append("status: $status")
        if status_in:
            declarations.append("$status_in: [MediaStatus]")
            filters.append("status_in: $status_in")
        return f"""
query ({", ".join(declarations)}) {{
  Page(page: $page, perPage: $perPage) {{
    media({", ".join(filters)}) {{
      id
      title {{ romaji english }}
      coverImage {{ extraLarge large }}
      averageScore
      episodes
      chapters
      startDate {{ year month day }}
      format
    }}
  }}
}}
"""

    async def _fetch_feed(
        self,
        category: str,
        page: int,
        limit: int,
        country: Optional[str],
        status: Optional[str],
        status_in: Optional[List[str]],
        sort: List[str],
    ) -> List[ExternalCandidate]:
        variables: Dict[str, Any] = {
            "page": page,
            "perPage": limit,
            "type": "ANIME" if category == "anime" else "MANGA",
            "sort": sort,
        }
        if country:
            variables["countryOfOrigin"] = country
        if status:
            variables["status"] = status
        if status_in:
            variables["status_in"] = status_in
        payload = await self._query(self._feed_query(country, status, status_in), variables)
        media = payload["data"]["Page"]["media"]
        return [self._candidate(item, category) for item in media]

    async def get_feed(
        self,
        media_type: str,
        kind: str = "trending",
        page: int = 1,
        limit: int = 20,
    ) -> List[ExternalCandidate]:
        category = media_type.strip().lower()
        feed_kind = kind.strip().lower()
        if category not in {"anime", "manga", "manhwa"}:
            raise ValueError(f"Unsupported AniList media type: {media_type}")
        if feed_kind not in {"trending", "airing", "upcoming"}:
            raise ValueError(f"Unsupported AniList feed kind: {kind}")

        status = {"airing": "RELEASING", "upcoming": "NOT_YET_RELEASED"}.get(feed_kind)
        sorts = {
            "trending": ["TRENDING_DESC", "POPULARITY_DESC"],
            "airing": ["TRENDING_DESC"],
            "upcoming": ["POPULARITY_DESC"],
        }
        cache_key = f"anilist-feed:{category}:{feed_kind}:{page}:{limit}"
        cached = cache.get(cache_key)
        if cached is not None:
            return [ExternalCandidate.model_validate(item) for item in cached]

        country = None if category == "anime" else ("KR" if category == "manhwa" else "JP")
        results = await self._fetch_feed(
            category, page, limit, country, status, None, sorts[feed_kind]
        )
        if category == "anime" and feed_kind == "airing" and not results:
            try:
                results = await self._fetch_feed(
                    category,
                    page,
                    limit,
                    country,
                    None,
                    ["RELEASING", "NOT_YET_RELEASED"],
                    ["TRENDING_DESC"],
                )
            except (httpx.HTTPError, RuntimeError, KeyError) as exc:
                logger.warning("AniList airing fallback failed: %s", exc)
            if not results:
                results = await self._fetch_feed(
                    category, page, limit, country, None, None, ["TRENDING_DESC"]
                )
        cache.set(cache_key, [item.model_dump(mode="json") for item in results])
        return results

    async def search(self, query: str, media_type: Optional[str] = None) -> List[ExternalCandidate]:
        kind = (media_type or "").lower()
        if kind and kind not in {"anime", "manga", "manhwa"}:
            return []

        gql_type = "MANGA" if kind in {"manga", "manhwa"} else "ANIME"
        variables = {"search": query, "type": gql_type}
        items = (await self._query(QUERY, variables))["data"]["Page"]["media"]
        if kind in {"manga", "manhwa"}:
            country = "KR" if kind == "manhwa" else "JP"
            items = [item for item in items if item.get("countryOfOrigin") == country]

        results: List[ExternalCandidate] = []
        for m in items:
            titles = m.get("title") or {}
            title = titles.get("english") or titles.get("romaji") or titles.get("native") or query
            is_manga = m.get("type") == "MANGA"
            fmt = (m.get("format") or "").upper()
            mapped_type = (
                "Manhwa"
                if (is_manga and m.get("countryOfOrigin") == "KR")
                else ("Manga" if is_manga else "Anime")
            )
            results.append(
                ExternalCandidate(
                    provider=self.name,
                    external_id=str(m["id"]),
                    title=title,
                    media_type=mapped_type,
                    language=COUNTRY_TO_LANG.get(m.get("countryOfOrigin") or ""),
                    total_units=m.get("chapters") if is_manga else m.get("episodes"),
                    unit_label="ch" if is_manga or fmt == "MANGA" else "ep",
                    cover_url=(m.get("coverImage") or {}).get("large"),
                )
            )
        return results