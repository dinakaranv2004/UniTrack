import argparse

from . import models
from .database import Base, SessionLocal, engine


def backfill_user_entries(user_id: int) -> int:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        user = db.query(models.User).filter(models.User.id == user_id).first()
        if user is None:
            raise ValueError(f"User {user_id} does not exist")

        items = db.query(models.MediaItem).order_by(models.MediaItem.id).all()
        existing_ids = {
            entry.media_item_id
            for entry in db.query(models.UserMediaEntry)
            .filter(models.UserMediaEntry.user_id == user_id)
            .all()
        }
        added = 0
        for item in items:
            if item.id in existing_ids:
                continue
            db.add(
                models.UserMediaEntry(
                    user_id=user_id,
                    media_item_id=item.id,
                    status=item.status or "Plan to Consume",
                    progress=item.progress or 0,
                    total_units=item.total_units,
                    unit_label=item.unit_label or "ep",
                    rating=item.rating,
                    notes=item.notes,
                )
            )
            added += 1
        db.commit()
        return added
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Copy existing catalog media into one user's tracking list."
    )
    parser.add_argument("--user-id", type=int, required=True)
    args = parser.parse_args()
    try:
        added = backfill_user_entries(args.user_id)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"Added {added} entries for user {args.user_id}.")


if __name__ == "__main__":
    main()
