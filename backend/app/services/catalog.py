from typing import Iterable, Optional

from sqlalchemy.orm import Session

from ..models import MediaExternalRef, MediaItem
from ..schemas import ExternalRefOut


def find_media_by_external_ref(
    db: Session, provider: str, external_id: str
) -> Optional[MediaItem]:
    ref = (
        db.query(MediaExternalRef)
        .filter(
            MediaExternalRef.provider == provider,
            MediaExternalRef.external_id == str(external_id),
        )
        .first()
    )
    if ref is None:
        return None
    return db.query(MediaItem).filter(MediaItem.id == ref.media_item_id).first()


def attach_external_refs(
    db: Session, item: MediaItem, refs: Iterable[ExternalRefOut | dict]
) -> None:
    existing = {(ref.provider, ref.external_id) for ref in item.external_refs}
    for ref in refs:
        provider = ref.provider if isinstance(ref, ExternalRefOut) else ref.get("provider")
        external_id = (
            ref.external_id if isinstance(ref, ExternalRefOut) else ref.get("external_id")
        )
        if not provider or external_id is None:
            continue
        external_id = str(external_id)
        pair = (provider, external_id)
        if pair in existing:
            continue

        conflict = (
            db.query(MediaExternalRef)
            .filter(
                MediaExternalRef.provider == provider,
                MediaExternalRef.external_id == external_id,
            )
            .first()
        )
        if conflict is None:
            item.external_refs.append(
                MediaExternalRef(provider=provider, external_id=external_id)
            )
            existing.add(pair)


def upsert_catalog_item(
    db: Session,
    *,
    title: str,
    media_type: str,
    language: Optional[str],
    external_refs: Iterable[ExternalRefOut | dict[str, str]] = (),
    cover_url: Optional[str] = None,
) -> MediaItem:
    refs = list(external_refs)
    item: Optional[MediaItem] = None
    for ref in refs:
        provider = ref["provider"] if isinstance(ref, dict) else ref.provider
        ext_id = str(ref["external_id"] if isinstance(ref, dict) else ref.external_id)
        found = find_media_by_external_ref(db, provider, ext_id)
        if found is not None:
            item = found
            break

    if item is None:
        item = MediaItem(
            title=title,
            media_type=media_type,
            language=language or "Unknown",
            cover_url=cover_url,
        )
        db.add(item)
        db.flush()
    elif cover_url and not item.cover_url:
        item.cover_url = cover_url

    attach_external_refs(db, item, refs)
    return item