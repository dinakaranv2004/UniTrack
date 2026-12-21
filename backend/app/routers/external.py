import asyncio
import logging
import re
from typing import Dict, List, Optional, Tuple
import httpx
from fastapi import APIRouter, HTTPException, Query
from ..providers.anilist import AniListProvider
from ..providers.base import ExternalCandidate, ExternalRef
from ..providers.itunes import ITunesProvider
from ..providers.jikan import JikanProvider
from ..providers.musicbrainz import MusicBrainzProvider
from ..providers.tmdb import TMDBProvider
from ..services.cache import cache

router = APIRouter(prefix="/api/external", tags=["external"])
logger = logging.getLogger(__name__)

PROVIDER_PRIORITY: Dict[str, int] = {
    "tmdb": 0,
    "anilist": 1,
    "jikan": 2,
    "itunes": 3,
    "musicbrainz": 4,
}

anilist_provider = AniListProvider()
tmdb_provider = TMDBProvider()
itunes_provider = ITunesProvider()
musicbrainz_provider = MusicBrainzProvider()

PROVIDERS = [
    anilist_provider,
    JikanProvider(),
    tmdb_provider,
    itunes_provider,
    musicbrainz_provider,
]

_PAREN_NOISE_RE = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_ARTIST_SEP_RE = re.compile(r"\s+(?:-|—|–)\s+.*$")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")
SEARCH_MEDIA_TYPES = {
    "movie",
    "series",
    "anime",
    "cartoon",
    "manga",
    "manhwa",
    "comic",
    "song",
}
ANILIST_FEED_TYPES = {"anime", "manga", "manhwa"}
NON_TMDB_FEED_TYPES = ANILIST_FEED_TYPES | {"comic", "song"}


def _normalize_title(title: str) -> str:
    cleaned = _ARTIST_SEP_RE.sub("", title.lower())
    cleaned = _PAREN_NOISE_RE.sub(" ", cleaned)
    cleaned = _NON_ALNUM_RE.sub(" ", cleaned)
    return " ".join(cleaned.split())


def _dedup_key(item: ExternalCandidate) -> Tuple[str, str, Optional[int]]:
    norm = _normalize_title(item.title)
    # Bucket durations within ~3s so re-masters/encodings still merge
    bucket = round(item.total_units / 3) if (item.media_type == "Song" and item.total_units) else None
    return (item.media_type.lower(), norm, bucket)


def _completeness_score(item: ExternalCandidate) -> int:
    score = len(item.title)
    if item.cover_url:
        score += 500
    if item.language:
        score += 100
    if item.total_units:
        score += 50
    return score


def _merge_candidates(candidates: List[ExternalCandidate], query: str) -> List[ExternalCandidate]:
    grouped: Dict[Tuple[str, str, Optional[int]], ExternalCandidate] = {}

    for cand in candidates:
        ref = ExternalRef(provider=cand.provider, external_id=cand.external_id)
        key = _dedup_key(cand)

        if key not in grouped:
            copy = cand.model_copy(deep=True)
            copy.providers = [cand.provider]
            copy.external_refs = [ref]
            grouped[key] = copy
            continue

        existing = grouped[key]
        if cand.provider not in existing.providers:
            existing.providers.append(cand.provider)
        if not any(r.provider == ref.provider and r.external_id == ref.external_id for r in existing.external_refs):
            existing.external_refs.append(ref)

        # Upgrade primary display fields if the incoming candidate is richer
        if _completeness_score(cand) > _completeness_score(existing):
            existing.provider = cand.provider
            existing.external_id = cand.external_id
            existing.title = cand.title
            existing.cover_url = cand.cover_url or existing.cover_url
            existing.language = cand.language or existing.language
            existing.total_units = cand.total_units or existing.total_units

    q_norm = _normalize_title(query)

    def sort_key(item: ExternalCandidate):
        norm = _normalize_title(item.title)
        exact = 0 if norm == q_norm else (1 if q_norm and q_norm in norm else 2)
        prio = min(PROVIDER_PRIORITY.get(p, 99) for p in (item.providers or [item.provider]))
        missing_cover = 0 if item.cover_url else 1
        return (exact, missing_cover, prio, -len(item.providers), item.title.lower())

    return sorted(grouped.values(), key=sort_key)


@router.get("/search")
async def search_external(q: str, media_type: Optional[str] = None):
    category = (media_type or "").strip().lower()
    if category and category not in SEARCH_MEDIA_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported media_type. Choose one of: {', '.join(sorted(SEARCH_MEDIA_TYPES))}",
        )
    cache_key = f"external-search:{q.strip().lower()}:{category}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached
    outcomes = await asyncio.gather(
        *(p.search(q, category or None) for p in PROVIDERS),
        return_exceptions=True,
    )
    merged: List[ExternalCandidate] = []
    errors = []
    for provider, outcome in zip(PROVIDERS, outcomes):
        if isinstance(outcome, list):
            merged.extend(outcome)
        else:
            detail = str(outcome).strip() or repr(outcome)
            errors.append({
                "provider": provider.name,
                "error_type": type(outcome).__name__,
                "error": detail,
            })

    if category:
        merged = [candidate for candidate in merged if candidate.media_type.lower() == category]

    deduped = _merge_candidates(merged, q)
    result = {
        "query": q,
        "raw_count": len(merged),
        "results": deduped,
        "errors": errors,
    }
    if not errors:
        cache.set(
            cache_key,
            {
                **result,
                "results": [candidate.model_dump(mode="json") for candidate in deduped],
            },
        )
    return result


def _feed_type(media_type: str) -> str:
    category = media_type.strip().lower()
    allowed = {"all", "movie", "series", "cartoon"} | NON_TMDB_FEED_TYPES
    if category not in allowed:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported media_type. Choose one of: {', '.join(sorted(allowed))}",
        )
    return category


def _feed_kind(kind: str) -> str:
    feed_kind = kind.strip().lower()
    if feed_kind not in {"trending", "airing", "upcoming"}:
        raise HTTPException(status_code=422, detail="kind must be trending, airing, or upcoming")
    return feed_kind


async def _anilist_feed(
    media_type: str, kind: str, page: int, limit: int
) -> List[ExternalCandidate]:
    get_feed = getattr(anilist_provider, "get_feed", None)
    if get_feed is None:
        raise HTTPException(status_code=503, detail="AniList category feeds are not available")
    try:
        return await get_feed(media_type, kind=kind, page=page, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail="Timed out connecting to AniList") from exc
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="Unable to connect to AniList") from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail="AniList category feed failed") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail="AniList category feed failed") from exc


async def _song_feed(kind: str) -> List[ExternalCandidate]:
    query = {
        "trending": "popular songs",
        "airing": "new songs",
        "upcoming": "new music",
    }[kind]
    for provider in (itunes_provider, musicbrainz_provider):
        try:
            results = await provider.search(query, "song")
            if results:
                return results
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("%s song feed failed: %s", provider.name, exc)
    return []


async def _jikan_anime_feed(
    kind: str, page: int, limit: int
) -> List[ExternalCandidate]:
    cache_key = f"jikan-anime-feed:{kind}:{page}:{limit}"
    cached = cache.get(cache_key)
    if cached is not None:
        return [ExternalCandidate.model_validate(item) for item in cached]

    endpoint = "seasons/now" if kind == "airing" else "top/anime"
    try:
        async with httpx.AsyncClient(timeout=15.0, trust_env=True) as client:
            response = await client.get(
                f"https://api.jikan.moe/v4/{endpoint}",
                params={"page": page, "limit": min(limit, 25)},
            )
            response.raise_for_status()
            rows = response.json().get("data", [])
    except httpx.TimeoutException as exc:
        logger.warning("Jikan anime fallback timed out: %s", exc)
        raise HTTPException(status_code=504, detail="Jikan anime fallback timed out") from exc
    except httpx.HTTPStatusError as exc:
        logger.warning("Jikan anime fallback returned status %s", exc.response.status_code)
        raise HTTPException(status_code=502, detail="Jikan anime fallback failed") from exc
    except httpx.RequestError as exc:
        logger.warning("Jikan anime fallback request failed: %s", exc)
        raise HTTPException(status_code=502, detail="Unable to connect to Jikan") from exc

    results = []
    for row in rows:
        images = row.get("images") or {}
        cover = (images.get("webp") or {}).get("large_image_url") or (images.get("jpg") or {}).get("image_url")
        aired = (row.get("aired") or {}).get("from")
        score = row.get("score")
        results.append(
            ExternalCandidate(
                provider="jikan",
                external_id=str(row["mal_id"]),
                title=row.get("title_english") or row.get("title") or "Untitled",
                media_type="Anime",
                language="Japanese",
                total_units=row.get("episodes"),
                unit_label="ep",
                cover_url=cover,
                rating=score,
                release_date=aired[:10] if isinstance(aired, str) else None,
            )
        )
    cache.set(cache_key, [item.model_dump(mode="json") for item in results])
    return results[:limit]


async def _category_feed(
    media_type: str, kind: str, page: int, limit: int
) -> List[ExternalCandidate]:
    category = _feed_type(media_type)
    feed_kind = _feed_kind(kind)
    if category in ANILIST_FEED_TYPES:
        if category == "anime":
            anilist_error = None
            try:
                results = await _anilist_feed(category, feed_kind, page, limit)
                if results:
                    return results[:limit]
            except HTTPException as exc:
                anilist_error = exc
                logger.warning("AniList %s feed unavailable; trying Jikan: %s", feed_kind, exc.detail)
            try:
                return (await _jikan_anime_feed(feed_kind, page, limit))[:limit]
            except HTTPException as jikan_error:
                if anilist_error:
                    raise HTTPException(
                        status_code=jikan_error.status_code,
                        detail="AniList and Jikan anime feeds are unavailable",
                    ) from jikan_error
                raise
        return (await _anilist_feed(category, feed_kind, page, limit))[:limit]
    if category == "song":
        if page > 1:
            return []
        return (await _song_feed(feed_kind))[:limit]
    if category == "comic":
        return []

    method = {
        "trending": tmdb_provider.get_trending,
        "airing": tmdb_provider.get_airing,
        "upcoming": tmdb_provider.get_upcoming,
    }[feed_kind]
    try:
        return (await method(category, page))[:limit]
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail="Timed out connecting to TMDB") from exc
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="Unable to connect to TMDB") from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail="TMDB category feed failed",
        ) from exc


@router.get("/movies/feed")
async def movie_feed(
    kind: str = Query(default="trending"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=50),
):
    return await _category_feed("movie", kind, page, limit)


@router.get("/series/feed")
async def series_feed(
    kind: str = Query(default="trending"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=50),
):
    return await _category_feed("series", kind, page, limit)


@router.get("/cartoons/feed")
async def cartoon_feed(
    kind: str = Query(default="trending"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=50),
):
    return await _category_feed("cartoon", kind, page, limit)


@router.get("/anime/feed")
async def anime_feed(
    kind: str = Query(default="trending"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=50),
):
    return await _category_feed("anime", kind, page, limit)


@router.get("/manga/feed")
async def manga_feed(
    kind: str = Query(default="trending"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=50),
):
    return await _category_feed("manga", kind, page, limit)


@router.get("/manhwa/feed")
async def manhwa_feed(
    kind: str = Query(default="trending"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=50),
):
    return await _category_feed("manhwa", kind, page, limit)


@router.get("/songs/feed")
async def song_feed(
    kind: str = Query(default="trending"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=50),
):
    return await _category_feed("song", kind, page, limit)


@router.get("/trending")
async def get_trending(
    media_type: str = Query(default="all"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=50),
):
    category = _feed_type(media_type)
    return await _category_feed(category, "trending", page, limit)


@router.get("/airing")
async def get_airing(
    media_type: str = Query(default="all"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=12, ge=1, le=50),
):
    category = _feed_type(media_type)
    return await _category_feed(category, "airing", page, limit)


@router.get("/upcoming")
async def get_upcoming(
    media_type: str = Query(default="all"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=15, ge=1, le=50),
):
    category = _feed_type(media_type)
    if category != "all":
        return await _category_feed(category, "upcoming", page, limit)

    async def fetch_upstream(label: str, awaitable):
        try:
            return await awaitable
        except Exception as exc:
            logger.warning("%s upcoming feed failed: %s", label, exc)
            return []

    movie_items, series_items, anime_items = await asyncio.gather(
        fetch_upstream("TMDB movie", tmdb_provider.get_upcoming("movie", page)),
        fetch_upstream("TMDB series", tmdb_provider.get_upcoming("series", page)),
        fetch_upstream("AniList anime", _anilist_feed("anime", "upcoming", page, limit)),
    )
    combined = []
    seen = set()
    for item in movie_items + series_items + anime_items:
        key = (item.provider, item.external_id)
        if key not in seen:
            seen.add(key)
            combined.append(item)
    return combined[:limit]


@router.get("/movie/{tmdb_id}")
async def get_movie_details(tmdb_id: str):
    try:
        return await tmdb_provider.get_movie_details(tmdb_id)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=exc.response.status_code, detail="TMDB movie lookup failed")
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Timed out connecting to TMDB")


@router.get("/tv/{tmdb_id}")
async def get_tv_details(tmdb_id: str):
    try:
        return await tmdb_provider.get_tv_details(tmdb_id)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=exc.response.status_code, detail="TMDB TV lookup failed")
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Timed out connecting to TMDB")