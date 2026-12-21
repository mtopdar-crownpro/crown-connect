"""Editorial desk for news, events and learning videos. The three kinds share one workflow, so
their routes are built from one definition."""

import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import or_, select

from app.api.deps import DB, audit, require_roles
from app.models.content import CorrectionStatus, EditorialStatus
from app.models.identity import AuditLog, PlatformRole, User
from app.schemas.content import HistoryEntry, Page, ReviewIn, UnpublishIn
from app.services import editorial as svc
from app.services.paging import paginate

router = APIRouter(prefix="/admin", tags=["editorial"])
KINDS_BY_PATH = {k.path: k for k in svc.KINDS}

# Backend permission for every route here; admins always pass (see require_roles).
STAFF = Depends(require_roles(PlatformRole.editor, PlatformRole.moderator))


def _routes(kind: svc.Kind) -> APIRouter:
    r = APIRouter(prefix=f"/{kind.path}")
    model, out = kind.model, kind.out

    def record(db: DB, request: Request, user: User, item, action: str, detail: dict):
        audit(db, request, user, f"{kind.entity}.{action}", kind.entity, item.id, detail)
        db.commit()
        return item

    @r.get("", response_model=Page[out])
    def list_items(db: DB, user: User = STAFF, status: EditorialStatus | None = None,
                   awaiting_review: bool = False, cursor: str | None = None,
                   limit: int = Query(default=20, ge=1, le=100)):
        q = select(model)
        if status:
            q = q.where(model.status == status)
        if awaiting_review:
            q = q.where(or_(model.status == EditorialStatus.in_review,
                            model.correction_status == CorrectionStatus.in_review))
        rows, following = paginate(db, q, model, model.created_at, lambda i: i.created_at,
                                   cursor=cursor, limit=limit)
        return {"items": rows, "next_cursor": following}

    @r.post("", response_model=out, status_code=201)
    def create_item(body: kind.schema, db: DB, request: Request, user: User = STAFF):
        item = svc.create(db, kind, body, user)
        return record(db, request, user, item, "create", {"title": item.title})

    @r.get("/{item_id}", response_model=out)
    def get_item(item_id: uuid.UUID, db: DB, user: User = STAFF):
        return svc.get(db, kind, item_id)

    @r.patch("/{item_id}", response_model=out)
    def edit_item(item_id: uuid.UUID, body: kind.update_schema, db: DB, request: Request,
                  user: User = STAFF):
        """Edits a draft directly. Edits to a published item wait as a correction for review."""
        changes = body.model_dump(exclude_unset=True, mode="json")
        item = svc.load(db, kind, item_id, changes.pop("version"))
        return record(db, request, user, item, "edit", svc.edit(db, kind, item, changes, user))

    @r.post("/{item_id}/submit", response_model=out)
    def submit_item(item_id: uuid.UUID, db: DB, request: Request, user: User = STAFF):
        item = svc.load(db, kind, item_id)
        return record(db, request, user, item, "submit", svc.submit(kind, item, user))

    @r.post("/{item_id}/review", response_model=out)
    def review_item(item_id: uuid.UUID, body: ReviewIn, db: DB, request: Request,
                    user: User = STAFF):
        item = svc.load(db, kind, item_id, body.version)
        detail = svc.review(db, kind, item, body, user)
        return record(db, request, user, item, body.decision, detail)

    @r.post("/{item_id}/unpublish", response_model=out)
    def unpublish_item(item_id: uuid.UUID, body: UnpublishIn, db: DB, request: Request,
                       user: User = STAFF):
        """Takes the item offline at once. Publishing it again needs a new review."""
        item = svc.load(db, kind, item_id)
        return record(db, request, user, item, "unpublish",
                      svc.unpublish(db, kind, item, body.reason))

    @r.get("/{item_id}/history", response_model=list[HistoryEntry])
    def item_history(item_id: uuid.UUID, db: DB, user: User = STAFF):
        svc.get(db, kind, item_id)
        rows = db.execute(
            select(AuditLog, User.full_name).outerjoin(User, User.id == AuditLog.actor_id)
            .where(AuditLog.entity == kind.entity, AuditLog.entity_id == str(item_id))
            .order_by(AuditLog.at))
        return [HistoryEntry(action=a.action, at=a.at, actor_id=a.actor_id, actor_name=name,
                             detail=a.detail) for a, name in rows]

    return r


for _kind in svc.KINDS:
    router.include_router(_routes(_kind))
