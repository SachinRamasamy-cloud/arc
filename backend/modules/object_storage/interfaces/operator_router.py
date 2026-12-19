"""MFA-protected reconciliation input; do not bill from sampled analytics."""
from fastapi import APIRouter, Request, Depends
from sqlalchemy import select
from foundation.database.dependencies import db_session
from foundation.errors.public import PublicError
from modules.authorization.public import staff
from modules.object_storage.public import StorageBucket
from modules.object_storage.application.billing import review_day
from modules.object_storage.interfaces.schemas import ReviewedDay
from modules.object_storage.application.service import bucket_view

router = APIRouter(prefix="/api/operator/v1/object-storage", tags=["staff only"])

@router.get("/buckets")
def buckets(request: Request, db=Depends(db_session)):
    staff(request, db)
    return {"items": [bucket_view(db, row) for row in db.scalars(select(StorageBucket)
                        .order_by(StorageBucket.created_at.desc()).limit(100))]}

@router.post("/buckets/{bid}/reviewed-usage")
def reviewed_usage(bid: str, body: ReviewedDay, request: Request, db=Depends(db_session)):
    user = staff(request, db)
    bucket = db.get(StorageBucket, bid)
    if not bucket:
        raise PublicError("NOT_FOUND")
    return review_day(db, request.app.state.settings, bucket, body, user.id)
