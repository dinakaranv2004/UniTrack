import asyncio

from .database import SessionLocal
from .models import MediaItem
from .providers.tmdb import TMDBProvider


async def backfill_covers() -> int:
    provider = TMDBProvider()
    db = SessionLocal()
    updated = 0
    try:
        items = db.query(MediaItem).filter(MediaItem.cover_url.is_(None)).all()
        for item in items:
            tmdb_ref = next(
                (ref for ref in item.external_refs if ref.provider.lower() == "tmdb"),
                None,
            )
            if tmdb_ref is None:
                continue

            if item.media_type.lower() == "movie":
                details = await provider.get_movie_details(tmdb_ref.external_id)
            else:
                details = await provider.get_tv_details(tmdb_ref.external_id)

            cover_url = (
                details.get("cover_url")
                or details.get("poster_url")
                or details.get("backdrop_url")
            )
            if not cover_url:
                continue

            item.cover_url = cover_url
            db.commit()
            updated += 1
            print(f"Updated cover: {item.title}")
        return updated
    finally:
        db.close()


def main() -> None:
    updated = asyncio.run(backfill_covers())
    if updated == 0:
        print("No TMDB covers needed updating.")


if __name__ == "__main__":
    main()
