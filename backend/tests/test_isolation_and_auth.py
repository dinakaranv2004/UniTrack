import asyncio
import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

fd, TEST_DB_PATH = tempfile.mkstemp(prefix="unitrack-test-", suffix=".db")
os.close(fd)
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.replace(os.sep, '/')}"
os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET_KEY"] = "unitrack-pytest-secret-key-at-least-32-chars"
os.environ["INVITE_CODE"] = ""
os.environ["INVITE_CODES"] = ""
os.environ["REGISTRATION_ENABLED"] = "true"
os.environ["MAX_USERS"] = "10"

from fastapi.testclient import TestClient

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import MediaItem
from app.providers.base import ExternalCandidate
from app.routers import external as external_router
from app.routers.media import tmdb_provider


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_database():
    yield
    engine.dispose()
    Path(TEST_DB_PATH).unlink(missing_ok=True)


@pytest.fixture(autouse=True)
def reset_database(monkeypatch):
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(settings, "registration_enabled", True)
    monkeypatch.setattr(settings, "max_users", 10)
    monkeypatch.setattr(settings, "invite_code", None)
    monkeypatch.setattr(settings, "invite_codes", None)


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def register(client: TestClient, email: str, invite_code: str | None = None) -> dict[str, str]:
    response = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "display_name": email.split("@", maxsplit=1)[0],
            "password": "valid-test-password",
            "invite_code": invite_code,
        },
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_media(client: TestClient, headers: dict[str, str]) -> dict:
    response = client.post(
        "/api/media",
        headers=headers,
        json={
            "title": "Shared catalog title",
            "media_type": "Movie",
            "language": "English",
            "cover_url": "https://image.example/poster.jpg",
            "external_refs": [{"provider": "test", "external_id": "shared-media"}],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_registration_checks_invites_registration_flag_and_max_users(client, monkeypatch):
    monkeypatch.setattr(settings, "invite_codes", "friend-a,friend-b")
    invalid = client.post(
        "/api/auth/register",
        json={
            "email": "invalid@example.com",
            "display_name": "Invalid",
            "password": "valid-test-password",
            "invite_code": "not-valid",
        },
    )
    assert invalid.status_code == 403

    monkeypatch.setattr(settings, "invite_codes", None)
    monkeypatch.setattr(settings, "registration_enabled", False)
    disabled = client.post(
        "/api/auth/register",
        json={
            "email": "disabled@example.com",
            "display_name": "Disabled",
            "password": "valid-test-password",
        },
    )
    assert disabled.status_code == 403

    monkeypatch.setattr(settings, "registration_enabled", True)
    monkeypatch.setattr(settings, "max_users", 1)
    assert register(client, "first@example.com")
    full = client.post(
        "/api/auth/register",
        json={
            "email": "second@example.com",
            "display_name": "Second",
            "password": "valid-test-password",
        },
    )
    assert full.status_code == 403


def test_user_cannot_mutate_another_users_entry(client):
    user_a = register(client, "owner@example.com")
    entry = create_media(client, user_a)
    user_b = register(client, "friend@example.com")
    entry_id = entry["id"]

    assert client.patch(
        f"/api/media/{entry_id}",
        headers=user_b,
        json={"status": "Completed"},
    ).status_code == 404
    assert client.post(
        f"/api/media/{entry_id}/progress",
        headers=user_b,
    ).status_code == 404
    assert client.delete(
        f"/api/media/{entry_id}",
        headers=user_b,
    ).status_code == 404


def test_custom_overrides_are_private_and_cover_is_shared(client):
    user_a = register(client, "owner@example.com")
    entry_a = create_media(client, user_a)
    user_b = register(client, "friend@example.com")
    entry_b = create_media(client, user_b)

    assert entry_a["media_item_id"] == entry_b["media_item_id"]
    assert entry_a["cover_url"] == "https://image.example/poster.jpg"

    updated = client.patch(
        f"/api/media/{entry_b['id']}",
        headers=user_b,
        json={"custom_title": "My title", "custom_language": "Japanese"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["title"] == "My title"
    assert updated.json()["language"] == "Japanese"

    owner_items = client.get("/api/media", headers=user_a)
    assert owner_items.status_code == 200
    assert owner_items.json()[0]["title"] == "Shared catalog title"
    assert owner_items.json()[0]["language"] == "English"
    assert owner_items.json()[0]["cover_url"] == "https://image.example/poster.jpg"

    db = SessionLocal()
    try:
        shared_item = db.query(MediaItem).filter(MediaItem.id == entry_a["media_item_id"]).one()
        assert shared_item.title == "Shared catalog title"
        assert shared_item.language == "English"
        assert shared_item.cover_url == "https://image.example/poster.jpg"
    finally:
        db.close()


def test_existing_tmdb_entry_backfills_missing_cover(client, monkeypatch):
    headers = register(client, "movie-owner@example.com")
    response = client.post(
        "/api/media",
        headers=headers,
        json={
            "title": "TMDB movie",
            "media_type": "Movie",
            "language": "English",
            "external_refs": [{"provider": "tmdb", "external_id": "123"}],
        },
    )
    assert response.status_code == 201, response.text

    calls = []

    async def get_movie_details(tmdb_id: str) -> dict:
        calls.append(tmdb_id)
        return {
            "cover_url": "https://image.tmdb.org/t/p/w500/poster.jpg",
            "external_refs": [{"provider": "tmdb", "external_id": tmdb_id}],
        }

    monkeypatch.setattr(tmdb_provider, "get_movie_details", get_movie_details)
    imported = client.post("/api/media/import/tmdb/123", headers=headers)

    assert imported.status_code == 200, imported.text
    assert imported.json()["cover_url"] == "https://image.tmdb.org/t/p/w500/poster.jpg"
    assert calls == ["123"]


def test_category_feed_routes_filter_and_paginate(client, monkeypatch):
    calls = []

    async def get_trending(media_type: str, page: int) -> list[ExternalCandidate]:
        calls.append(("trending", media_type, page))
        return [
            ExternalCandidate(
                provider="tmdb",
                external_id="movie-1",
                title="Trending Movie",
                media_type="Movie",
                cover_url="https://image.tmdb.org/t/p/w500/movie.jpg",
            ),
            ExternalCandidate(
                provider="tmdb",
                external_id="series-1",
                title="Trending Series",
                media_type="Series",
            ),
        ]

    async def get_airing(media_type: str, page: int) -> list[ExternalCandidate]:
        calls.append(("airing", media_type, page))
        return []

    async def get_upcoming(media_type: str, page: int) -> list[ExternalCandidate]:
        calls.append(("upcoming", media_type, page))
        return []

    async def get_anilist_feed(media_type: str, kind: str, page: int, limit: int):
        return []

    async def get_jikan_feed(kind: str, page: int, limit: int):
        return []

    monkeypatch.setattr(external_router.tmdb_provider, "get_trending", get_trending)
    monkeypatch.setattr(external_router.tmdb_provider, "get_airing", get_airing)
    monkeypatch.setattr(external_router.tmdb_provider, "get_upcoming", get_upcoming)
    monkeypatch.setattr(external_router.anilist_provider, "get_feed", get_anilist_feed, raising=False)
    monkeypatch.setattr(external_router, "_jikan_anime_feed", get_jikan_feed)

    trending = client.get("/api/external/trending?media_type=movie&page=2&limit=1")
    assert trending.status_code == 200
    assert [item["title"] for item in trending.json()] == ["Trending Movie"]
    assert calls == [("trending", "movie", 2)]

    assert client.get("/api/external/airing?media_type=series").json() == []
    assert client.get("/api/external/upcoming?media_type=all").json() == []
    assert client.get("/api/external/trending?media_type=anime").json() == []
    assert calls == [
        ("trending", "movie", 2),
        ("airing", "series", 1),
        ("upcoming", "movie", 1),
        ("upcoming", "series", 1),
    ]


def test_search_specific_type_filter(client, monkeypatch):
    class FixtureProvider:
        name = "fixture"

        async def search(self, query, media_type=None):
            return [
                ExternalCandidate(
                    provider=self.name,
                    external_id="anime-1",
                    title="Fixture Anime",
                    media_type="Anime",
                ),
                ExternalCandidate(
                    provider=self.name,
                    external_id="manga-1",
                    title="Fixture Manga",
                    media_type="Manga",
                ),
            ]

    monkeypatch.setattr(external_router, "PROVIDERS", [FixtureProvider()])
    anime = client.get("/api/external/search?q=filter-check-anime&media_type=anime")
    assert anime.status_code == 200
    assert [item["media_type"] for item in anime.json()["results"]] == ["Anime"]

    comic = client.get("/api/external/search?q=filter-check-comic&media_type=comic")
    assert comic.status_code == 200
    assert comic.json()["results"] == []


def test_dedicated_category_feeds_and_resilient_upcoming(client, monkeypatch):
    movie = ExternalCandidate(
        provider="tmdb",
        external_id="movie-feed-1",
        title="Movie Feed Item",
        media_type="Movie",
        cover_url="https://image.tmdb.org/t/p/w500/movie.jpg",
    )
    anime = ExternalCandidate(
        provider="anilist",
        external_id="anime-feed-1",
        title="Anime Feed Item",
        media_type="Anime",
        cover_url="https://s4.anilist.co/file/anilistcdn/media/anime/cover/large.jpg",
    )

    async def tmdb_trending(media_type: str, page: int) -> list[ExternalCandidate]:
        assert media_type == "movie"
        return [movie]

    async def anilist_feed(media_type: str, kind: str, page: int, limit: int):
        assert (media_type, kind) == ("anime", "trending")
        return [anime]

    async def upcoming(media_type: str, page: int):
        if media_type == "movie":
            return [movie]
        raise RuntimeError("upstream unavailable")

    monkeypatch.setattr(external_router.tmdb_provider, "get_trending", tmdb_trending)
    monkeypatch.setattr(external_router.tmdb_provider, "get_upcoming", upcoming)
    monkeypatch.setattr(external_router.anilist_provider, "get_feed", anilist_feed, raising=False)

    movie_response = client.get("/api/external/movies/feed?kind=trending&limit=5")
    anime_response = client.get("/api/external/anime/feed?kind=trending&limit=5")
    upcoming_response = client.get("/api/external/upcoming?limit=10")

    assert movie_response.status_code == 200
    assert movie_response.json()[0]["cover_url"] == movie.cover_url
    assert anime_response.status_code == 200
    assert anime_response.json()[0]["provider"] == "anilist"
    assert upcoming_response.status_code == 200
    assert [item["title"] for item in upcoming_response.json()] == ["Movie Feed Item"]


def test_anilist_feed_maps_category_and_caches_results(monkeypatch):
    calls = []
    cache_values = {}

    async def query(graphql: str, variables: dict):
        calls.append((graphql, variables))
        return {
            "data": {
                "Page": {
                    "media": [{
                        "id": 1234,
                        "title": {"english": "Sample Manhwa", "romaji": "Sample"},
                        "coverImage": {"large": "https://img.example/large.jpg", "extraLarge": "https://img.example/xl.jpg"},
                        "averageScore": 85,
                        "episodes": None,
                        "chapters": 42,
                        "startDate": {"year": 2024, "month": 2, "day": 3},
                        "format": "WEBTOON",
                    }],
                },
            },
        }

    monkeypatch.setattr(external_router.anilist_provider, "_query", query)
    monkeypatch.setattr(external_router.cache, "get", lambda key: cache_values.get(key))
    monkeypatch.setattr(external_router.cache, "set", lambda key, value: cache_values.__setitem__(key, value))

    first = asyncio.run(
        external_router.anilist_provider.get_feed("manhwa", "airing", page=7, limit=13)
    )
    second = asyncio.run(
        external_router.anilist_provider.get_feed("manhwa", "airing", page=7, limit=13)
    )

    assert first[0].media_type == "Manhwa"
    assert first[0].provider == "anilist"
    assert first[0].external_id == "1234"
    assert first[0].language == "Korean"
    assert first[0].unit_label == "ch"
    assert first[0].total_units == 42
    assert first[0].cover_url == "https://img.example/xl.jpg"
    assert first[0].release_date == "2024-02-03"
    assert first[0].rating == 8.5
    assert second == first
    assert len(calls) == 1
    assert calls[0][1] == {
        "page": 7,
        "perPage": 13,
        "type": "MANGA",
        "countryOfOrigin": "KR",
        "status": "RELEASING",
        "sort": ["TRENDING_DESC"],
    }


def test_anilist_airing_falls_back_when_releasing_is_empty(monkeypatch):
    calls = []

    async def query(graphql: str, variables: dict):
        calls.append((graphql, variables))
        items = [] if len(calls) == 1 else [{
            "id": 5678,
            "title": {"english": "Currently Airing"},
            "coverImage": {"extraLarge": "https://img.example/anime.jpg"},
            "averageScore": 90,
            "episodes": 12,
            "chapters": None,
            "startDate": {"year": 2025, "month": None, "day": None},
            "format": "TV",
        }]
        return {"data": {"Page": {"media": items}}}

    cache_values = {}
    monkeypatch.setattr(external_router.anilist_provider, "_query", query)
    monkeypatch.setattr(external_router.cache, "get", lambda key: cache_values.get(key))
    monkeypatch.setattr(external_router.cache, "set", lambda key, value: cache_values.__setitem__(key, value))

    results = asyncio.run(
        external_router.anilist_provider.get_feed("anime", "airing", page=2, limit=8)
    )

    assert len(results) == 1
    assert results[0].cover_url == "https://img.example/anime.jpg"
    assert results[0].unit_label == "ep"
    assert "countryOfOrigin" not in calls[0][1]
    assert calls[0][1]["status"] == "RELEASING"
    assert calls[1][1]["status_in"] == ["RELEASING", "NOT_YET_RELEASED"]


def test_anime_route_uses_jikan_when_anilist_has_no_results(client, monkeypatch):
    async def empty_anilist(media_type: str, kind: str, page: int, limit: int):
        return []

    async def jikan_feed(kind: str, page: int, limit: int):
        return [
            ExternalCandidate(
                provider="jikan",
                external_id="mal-1",
                title="Jikan Anime",
                media_type="Anime",
                cover_url="https://img.example/jikan.jpg",
            )
        ]

    monkeypatch.setattr(external_router.anilist_provider, "get_feed", empty_anilist, raising=False)
    monkeypatch.setattr(external_router, "_jikan_anime_feed", jikan_feed)

    response = client.get("/api/external/anime/feed?kind=trending&limit=5")

    assert response.status_code == 200
    assert response.json()[0]["provider"] == "jikan"
    assert response.json()[0]["cover_url"] == "https://img.example/jikan.jpg"
