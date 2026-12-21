import asyncio
from typing import Any, Dict, List, Optional
import httpx
from ..config import settings
from ..services.cache import cache
from .base import MediaProvider, ExternalCandidate

TMDB_BASE = "https://api.themoviedb.org/3"
TMDB_IMG = "https://image.tmdb.org/t/p/w500"
TMDB_TIMEOUT = httpx.Timeout(connect=25.0, read=20.0, write=15.0, pool=15.0)

LANG_MAP = {
    "en": "English",
    "ja": "Japanese",
    "ko": "Korean",
    "ta": "Tamil",
    "hi": "Hindi",
    "te": "Telugu",
    "ml": "Malayalam",
    "kn": "Kannada",
    "zh": "Chinese",
    "fr": "French",
    "es": "Spanish",
    "de": "German",
}


class TMDBProvider(MediaProvider):
    name = "tmdb"

    def _auth_params(self) -> Dict[str, str]:
        return {"api_key": settings.tmdb_api_key or ""}

    async def _get_json(self, url: str, params: Dict[str, Any]) -> Dict[str, Any]:
        cache_key = f"tmdb:{url}:{sorted(params.items())}"
        cached = cache.get(cache_key)
        if cached is not None:
            return cached
        last_exc: Optional[Exception] = None
        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT, trust_env=True) as client:
            for attempt in range(3):
                try:
                    resp = await client.get(url, params=params)
                    resp.raise_for_status()
                    data = resp.json()
                    cache.set(cache_key, data)
                    return data
                except (httpx.ConnectTimeout, httpx.ConnectError) as exc:
                    last_exc = exc
                    if attempt == 2:
                        raise
                    await asyncio.sleep(0.8 * (attempt + 1))
        raise last_exc or RuntimeError("TMDB request failed")

    def _candidate_from_row(
        self,
        row: Dict[str, Any],
        media_type_hint: Optional[str] = None,
        *,
        include_year: bool = False,
    ) -> Optional[ExternalCandidate]:
        media_kind = (row.get("media_type") or media_type_hint or "").lower()
        if media_kind in {"series", "tv"}:
            media_kind = "tv"
        if media_kind not in {"movie", "tv"}:
            return None

        is_movie = media_kind == "movie"
        title = row.get("title") if is_movie else row.get("name")
        if not title:
            return None

        release_date = (row.get("release_date") if is_movie else row.get("first_air_date")) or None
        display_title = title
        if include_year and release_date and len(release_date) >= 4:
            display_title = f"{title} ({release_date[:4]})"

        genres = set(row.get("genre_ids") or [])
        genres.update(
            genre["id"]
            for genre in row.get("genres") or []
            if isinstance(genre, dict) and genre.get("id") is not None
        )
        mapped_type = (
            "Movie"
            if is_movie
            else ("Cartoon" if 16 in genres else "Series")
        )
        language_code = (row.get("original_language") or "").lower()
        poster = row.get("poster_path")
        backdrop = row.get("backdrop_path")

        return ExternalCandidate(
            provider=self.name,
            external_id=str(row["id"]),
            title=display_title,
            media_type=mapped_type,
            language=LANG_MAP.get(language_code, language_code or None),
            unit_label="min" if is_movie else "ep",
            cover_url=f"{TMDB_IMG}{poster}" if poster else None,
            backdrop_url=f"https://image.tmdb.org/t/p/w780{backdrop}" if backdrop else None,
            rating=row.get("vote_average"),
            release_date=release_date,
        )

    @staticmethod
    def _matches_category(candidate: ExternalCandidate, media_type: str) -> bool:
        category = media_type.lower()
        if category in {"all", ""}:
            return True
        if category in {"series", "tv"}:
            return candidate.media_type == "Series"
        return candidate.media_type.lower() == category

    async def search(self, query: str, media_type: Optional[str] = None) -> List[ExternalCandidate]:
        if not settings.tmdb_api_key:
            return []

        kind = (media_type or "").lower()
        if kind in {"anime", "manga", "manhwa", "comic", "song", "music"}:
            return []

        if kind == "movie":
            path = "/search/movie"
        elif kind in {"tv", "series", "cartoon"}:
            path = "/search/tv"
        else:
            path = "/search/multi"

        params = {**self._auth_params(), "query": query, "page": 1}
        payload = await self._get_json(f"{TMDB_BASE}{path}", params=params)
        rows = payload.get("results", [])

        results: List[ExternalCandidate] = []
        for row in rows:
            candidate = self._candidate_from_row(
                row,
                "movie"
                if path.endswith("/movie")
                else "tv"
                if path.endswith("/tv")
                else None,
                include_year=True,
            )
            if candidate is not None:
                results.append(candidate)
        return results

    async def _feed_candidates(
        self,
        path: str,
        page: int,
        requested_type: str,
        type_hint: Optional[str] = None,
        extra_params: Optional[Dict[str, Any]] = None,
    ) -> List[ExternalCandidate]:
        payload = await self._get_json(
            f"{TMDB_BASE}{path}",
            {**self._auth_params(), "page": page, **(extra_params or {})},
        )
        candidates = []
        for row in payload.get("results", []):
            candidate = self._candidate_from_row(row, type_hint)
            if candidate and self._matches_category(candidate, requested_type):
                candidates.append(candidate)
        return candidates

    async def get_trending(
        self, media_type: str = "movie", page: int = 1
    ) -> List[ExternalCandidate]:
        if not settings.tmdb_api_key:
            return []

        category = media_type.lower()
        if category == "cartoon":
            return await self._feed_candidates(
                "/discover/tv",
                page,
                category,
                "tv",
                extra_params={"with_genres": "16", "sort_by": "popularity.desc"},
            )
        endpoint_type = "movie" if category == "movie" else "tv" if category in {"tv", "series"} else "all"
        return await self._feed_candidates(
            f"/trending/{endpoint_type}/week",
            page,
            category,
            "movie" if endpoint_type == "movie" else None,
        )

    async def get_airing(
        self, media_type: str = "movie", page: int = 1
    ) -> List[ExternalCandidate]:
        if not settings.tmdb_api_key:
            return []

        category = media_type.lower()
        if category == "movie":
            return await self._feed_candidates(
                "/movie/now_playing", page, category, "movie"
            )
        if category == "cartoon":
            return await self._feed_candidates(
                "/discover/tv",
                page,
                category,
                "tv",
                extra_params={"with_genres": "16", "sort_by": "first_air_date.desc"},
            )
        if category in {"tv", "series"}:
            return await self._feed_candidates("/tv/on_the_air", page, category)
        if category == "all":
            movies, shows = await asyncio.gather(
                self._feed_candidates("/movie/now_playing", page, "all", "movie"),
                self._feed_candidates("/tv/on_the_air", page, "all"),
            )
            return movies + shows
        return []

    async def get_upcoming(
        self, media_type: str = "all", page: int = 1
    ) -> List[ExternalCandidate]:
        if not settings.tmdb_api_key:
            return []

        category = media_type.lower()
        if category == "movie":
            return await self._feed_candidates(
                "/movie/upcoming", page, category, "movie"
            )
        if category in {"tv", "series", "cartoon"}:
            return await self._feed_candidates("/tv/on_the_air", page, category)
        if category == "all":
            movies, shows = await asyncio.gather(
                self._feed_candidates("/movie/upcoming", page, "all", "movie"),
                self._feed_candidates("/tv/on_the_air", page, "all"),
            )
            unique = {}
            for candidate in movies + shows:
                unique[(candidate.provider, candidate.external_id)] = candidate
            return list(unique.values())
        return []

    async def get_movie_details(self, tmdb_id: str) -> Dict[str, Any]:
        if not settings.tmdb_api_key:
            raise ValueError("TMDB_API_KEY is not configured in .env")

        params = {
            **self._auth_params(),
            "append_to_response": "translations,external_ids",
        }
        data = await self._get_json(f"{TMDB_BASE}/movie/{tmdb_id}", params=params)

        orig_lang_code = (data.get("original_language") or "").lower()
        translations = (data.get("translations") or {}).get("translations") or []
        available_languages = sorted({
            t.get("english_name") or t.get("name")
            for t in translations
            if t.get("english_name") or t.get("name")
        })

        poster = data.get("poster_path")
        backdrop = data.get("backdrop_path")
        ext_ids = data.get("external_ids") or {}
        imdb_id = ext_ids.get("imdb_id") or data.get("imdb_id")
        external_refs = [{"provider": "tmdb", "external_id": str(data["id"])}]
        if imdb_id:
            external_refs.append({"provider": "imdb", "external_id": imdb_id})

        return {
            "provider": "tmdb",
            "external_id": str(data["id"]),
            "imdb_id": imdb_id,
            "title": data.get("title"),
            "original_title": data.get("original_title"),
            "media_type": "Movie",
            "language": LANG_MAP.get(orig_lang_code, orig_lang_code or "Unknown"),
            "available_languages": available_languages,
            "total_units": data.get("runtime") or None,
            "unit_label": "min",
            "release_date": data.get("release_date"),
            "overview": data.get("overview"),
            "tmdb_rating": data.get("vote_average"),
            "cover_url": f"{TMDB_IMG}{poster}" if poster else None,
            "backdrop_url": f"https://image.tmdb.org/t/p/w780{backdrop}" if backdrop else None,
            "external_refs": external_refs,
        }

    async def get_tv_details(self, tmdb_id: str) -> Dict[str, Any]:
        if not settings.tmdb_api_key:
            raise ValueError("TMDB_API_KEY is not configured in .env")

        params = {
            **self._auth_params(),
            "append_to_response": "translations,external_ids",
        }
        data = await self._get_json(f"{TMDB_BASE}/tv/{tmdb_id}", params=params)

        orig_lang_code = (data.get("original_language") or "").lower()
        translations = (data.get("translations") or {}).get("translations") or []
        available_languages = sorted({
            t.get("english_name") or t.get("name")
            for t in translations
            if t.get("english_name") or t.get("name")
        })

        genres = {g.get("id") for g in (data.get("genres") or []) if isinstance(g, dict)}
        mapped_type = "Cartoon" if 16 in genres else "Series"

        seasons = [
            {
                "season_number": s.get("season_number"),
                "name": s.get("name"),
                "episode_count": s.get("episode_count"),
                "air_date": s.get("air_date"),
            }
            for s in (data.get("seasons") or [])
            if isinstance(s, dict)
        ]

        poster = data.get("poster_path")
        backdrop = data.get("backdrop_path")
        ext_ids = data.get("external_ids") or {}
        imdb_id = ext_ids.get("imdb_id")
        tvdb_id = ext_ids.get("tvdb_id")

        external_refs = [{"provider": "tmdb", "external_id": str(data["id"])}]
        if imdb_id:
            external_refs.append({"provider": "imdb", "external_id": imdb_id})
        if tvdb_id:
            external_refs.append({"provider": "tvdb", "external_id": str(tvdb_id)})

        return {
            "provider": "tmdb",
            "external_id": str(data["id"]),
            "imdb_id": imdb_id,
            "tvdb_id": tvdb_id,
            "title": data.get("name"),
            "original_title": data.get("original_name"),
            "media_type": mapped_type,
            "status": data.get("status"),
            "language": LANG_MAP.get(orig_lang_code, orig_lang_code or "Unknown"),
            "available_languages": available_languages,
            "number_of_seasons": data.get("number_of_seasons"),
            "total_units": data.get("number_of_episodes") or None,
            "unit_label": "ep",
            "seasons": seasons,
            "first_air_date": data.get("first_air_date"),
            "overview": data.get("overview"),
            "tmdb_rating": data.get("vote_average"),
            "cover_url": f"{TMDB_IMG}{poster}" if poster else None,
            "backdrop_url": f"https://image.tmdb.org/t/p/w780{backdrop}" if backdrop else None,
            "external_refs": external_refs,
        }