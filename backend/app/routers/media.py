from typing import List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import get_current_user
from ..database import get_db
from ..providers.tmdb import TMDBProvider
from ..services.catalog import find_media_by_external_ref, upsert_catalog_item

router = APIRouter(prefix="/api/media", tags=["media"])
tmdb_provider = TMDBProvider()


def _entry_response(entry: models.UserMediaEntry) -> dict:
    item = entry.media_item
    return {
        "id": entry.id,
        "media_item_id": item.id,
        "title": entry.custom_title or item.title,
        "language": entry.custom_language or item.language,
        "custom_title": entry.custom_title,
        "custom_language": entry.custom_language,
        "media_type": item.media_type,
        "cover_url": getattr(item, "cover_url", None),
        "status": entry.status,
        "progress": entry.progress,
        "total_units": entry.total_units,
        "unit_label": entry.unit_label,
        "rating": entry.rating,
        "notes": entry.notes,
        "updated_at": entry.updated_at,
        "external_refs": item.external_refs,
    }


def _get_user_entry(db: Session, entry_id: int, user_id: int) -> models.UserMediaEntry:
    entry = (
        db.query(models.UserMediaEntry)
        .filter(
            models.UserMediaEntry.id == entry_id,
            models.UserMediaEntry.user_id == user_id,
        )
        .first()
    )
    if entry is None:
        raise HTTPException(status_code=404, detail="Media entry not found")
    return entry


def _create_user_entry(
    db: Session,
    user_id: int,
    item: models.MediaItem,
    *,
    status: str,
    progress: int = 0,
    total_units: Optional[int] = None,
    unit_label: str = "ep",
    rating: Optional[float] = None,
    notes: Optional[str] = None,
) -> models.UserMediaEntry:
    entry = (
        db.query(models.UserMediaEntry)
        .filter(
            models.UserMediaEntry.user_id == user_id,
            models.UserMediaEntry.media_item_id == item.id,
        )
        .first()
    )
    if entry is not None:
        return entry

    entry = models.UserMediaEntry(
        user_id=user_id,
        media_item_id=item.id,
        status=status,
        progress=progress,
        total_units=total_units,
        unit_label=unit_label,
        rating=rating,
        notes=notes,
    )
    db.add(entry)
    db.flush()
    return entry


@router.post("", response_model=schemas.MediaResponse, status_code=201)
def create_media(
    payload: schemas.MediaCreate,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    item = upsert_catalog_item(
        db,
        title=payload.title,
        media_type=payload.media_type,
        language=payload.language,
        external_refs=payload.external_refs,
        cover_url=payload.cover_url,
    )
    entry = _create_user_entry(
        db,
        user.id,
        item,
        status=payload.status,
        progress=payload.progress,
        total_units=payload.total_units,
        unit_label=payload.unit_label,
        rating=payload.rating,
        notes=payload.notes,
    )
    db.commit()
    db.refresh(entry)
    return _entry_response(entry)


@router.get("", response_model=List[schemas.MediaResponse])
def list_media(
    media_type: Optional[str] = None,
    language: Optional[str] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    query = (
        db.query(models.UserMediaEntry)
        .join(models.MediaItem)
        .filter(models.UserMediaEntry.user_id == user.id)
    )
    if media_type:
        query = query.filter(models.MediaItem.media_type.ilike(media_type))
    if language:
        query = query.filter(
            func.coalesce(models.UserMediaEntry.custom_language, models.MediaItem.language).ilike(
                f"%{language}%"
            )
        )
    if status:
        query = query.filter(models.UserMediaEntry.status == status)
    if search:
        query = query.filter(
            or_(
                models.UserMediaEntry.custom_title.ilike(f"%{search}%"),
                models.MediaItem.title.ilike(f"%{search}%"),
            )
        )
    entries = query.order_by(models.UserMediaEntry.updated_at.desc()).all()
    return [_entry_response(entry) for entry in entries]


@router.post("/import/tmdb/{tmdb_id}", response_model=schemas.MediaResponse)
async def import_tmdb_movie(
    tmdb_id: str,
    status: str = Query(default="Plan to Consume"),
    language_override: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    return await _import_tmdb(
        tmdb_id,
        user,
        db,
        is_tv=False,
        status=status,
        language_override=language_override,
    )


@router.post("/import/tmdb/tv/{tmdb_id}", response_model=schemas.MediaResponse)
async def import_tmdb_tv(
    tmdb_id: str,
    status: str = Query(default="Plan to Consume"),
    season_number: Optional[int] = Query(default=None, ge=0),
    language_override: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    return await _import_tmdb(
        tmdb_id,
        user,
        db,
        is_tv=True,
        status=status,
        season_number=season_number,
        language_override=language_override,
    )


async def _get_tmdb_details(tmdb_id: str, is_tv: bool) -> dict:
    try:
        return (
            await tmdb_provider.get_tv_details(tmdb_id)
            if is_tv
            else await tmdb_provider.get_movie_details(tmdb_id)
        )
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail="Timed out connecting to TMDB") from exc
    except httpx.HTTPStatusError as exc:
        kind = "TV" if is_tv else "movie"
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=f"TMDB {kind} lookup failed",
        ) from exc


async def _import_tmdb(
    tmdb_id: str,
    user: models.User,
    db: Session,
    *,
    is_tv: bool,
    status: str,
    season_number: Optional[int] = None,
    language_override: Optional[str] = None,
) -> dict:
    existing = find_media_by_external_ref(db, "tmdb", tmdb_id)
    if existing is not None:
        existing_entry = (
            db.query(models.UserMediaEntry)
            .filter(
                models.UserMediaEntry.user_id == user.id,
                models.UserMediaEntry.media_item_id == existing.id,
            )
            .first()
        )
        if existing_entry is not None:
            if not existing.cover_url:
                details = await _get_tmdb_details(tmdb_id, is_tv)
                existing.cover_url = (
                    details.get("cover_url")
                    or details.get("poster_url")
                    or details.get("backdrop_url")
                )
                if existing.cover_url:
                    db.commit()
                    db.refresh(existing)
            return _entry_response(existing_entry)

    details = await _get_tmdb_details(tmdb_id, is_tv)

    title = details.get("title") or f"TMDB {'TV' if is_tv else 'Movie'} {tmdb_id}"
    total_units = details.get("total_units")
    unit_label = "ep" if is_tv else "min"
    if is_tv and season_number is not None:
        season = next(
            (
                row
                for row in (details.get("seasons") or [])
                if row.get("season_number") == season_number
            ),
            None,
        )
        if season and season.get("episode_count"):
            total_units = season["episode_count"]
            title = f"{title} - S{season_number:02d}"

    notes = []
    if is_tv:
        notes.append(f"Seasons: {details.get('number_of_seasons') or '?'}")
    elif details.get("release_date"):
        notes.append(f"Released: {details['release_date']}")
    languages = ", ".join((details.get("available_languages") or [])[:8])
    if languages:
        notes.append(f"Translations: {languages}")
    if details.get("overview"):
        notes.append(details["overview"])

    cover_url = (
        details.get("cover_url")
        or details.get("poster_url")
        or details.get("backdrop_url")
    )
    item = upsert_catalog_item(
        db,
        title=title,
        media_type=details.get("media_type") or ("Series" if is_tv else "Movie"),
        language=details.get("language") or "Unknown",
        external_refs=details.get("external_refs") or [],
        cover_url=cover_url,
    )
    entry = _create_user_entry(
        db,
        user.id,
        item,
        status=status,
        total_units=total_units,
        unit_label=unit_label,
        rating=details.get("tmdb_rating"),
        notes="\n".join(notes) or None,
    )
    if language_override:
        entry.custom_language = language_override.strip() or None
    db.commit()
    db.refresh(entry)
    return _entry_response(entry)


@router.patch("/{entry_id}", response_model=schemas.MediaResponse)
def update_media(
    entry_id: int,
    updates: schemas.MediaUpdate,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    entry = _get_user_entry(db, entry_id, user.id)
    values = updates.model_dump(exclude_unset=True)

    for key in ("custom_title", "custom_language"):
        if key in values and isinstance(values[key], str):
            values[key] = values[key].strip() or None

    for field, value in values.items():
        setattr(entry, field, value)

    db.commit()
    db.refresh(entry)
    return _entry_response(entry)


@router.post("/{entry_id}/progress", response_model=schemas.MediaResponse)
def increment_progress(
    entry_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    entry = _get_user_entry(db, entry_id, user.id)
    if entry.total_units is None or entry.progress < entry.total_units:
        entry.progress += 1
    if entry.total_units is not None and entry.progress >= entry.total_units:
        entry.status = "Completed"
    elif entry.progress > 0 and entry.status == "Plan to Consume":
        entry.status = "In Progress"
    db.commit()
    db.refresh(entry)
    return _entry_response(entry)


@router.delete("/{entry_id}")
def delete_media(
    entry_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    entry = _get_user_entry(db, entry_id, user.id)
    db.delete(entry)
    db.commit()
    return {"deleted": True, "id": entry_id}

