import jwt
from fastapi import APIRouter, Request
from sqlalchemy import func, select

from app.api.deps import DB, CurrentUser, audit
from app.core.errors import ApiError
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.models.identity import Membership, Organisation, OrgRole, User
from app.schemas.identity import (
    LoginIn,
    MembershipOut,
    OrganisationIn,
    OrganisationOut,
    PreferencesIn,
    RefreshIn,
    RegisterIn,
    TokenOut,
    UserOut,
)

router = APIRouter(tags=["identity"])


def _tokens(user: User) -> TokenOut:
    return TokenOut(access_token=create_token(user.id), refresh_token=create_token(user.id, "refresh"))


@router.post("/auth/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, db: DB, request: Request):
    email = body.email.lower()
    if db.scalar(select(User).where(func.lower(User.email) == email)):
        raise ApiError(409, "ACCOUNT_EXISTS", "An account with this email already exists")
    user = User(
        email=email,
        password_hash=hash_password(body.password),
        full_name=body.full_name,
        phone=body.phone,
        language=body.language,
        marketing_consent=body.marketing_consent,
        preferences={},
    )
    db.add(user)
    db.flush()
    audit(db, request, user, "user.register", "user", user.id)
    db.commit()
    return _tokens(user)


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: DB):
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash) or not user.is_active:
        raise ApiError(401, "INVALID_CREDENTIALS", "Email or password is incorrect")
    return _tokens(user)


@router.post("/auth/refresh", response_model=TokenOut)
def refresh(body: RefreshIn, db: DB):
    try:
        uid = decode_token(body.refresh_token, "refresh")
    except jwt.PyJWTError as exc:
        raise ApiError(401, "UNAUTHENTICATED", "Invalid refresh token") from exc
    user = db.get(User, uid)
    if not user or not user.is_active:
        raise ApiError(401, "UNAUTHENTICATED", "Account not active")
    return _tokens(user)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user


@router.put("/me/preferences", response_model=UserOut)
def update_preferences(body: PreferencesIn, user: CurrentUser, db: DB):
    prefs = dict(user.preferences or {})
    data = body.model_dump(exclude_unset=True, mode="json")
    if "language" in data:
        user.language = data.pop("language")
    if "marketing_consent" in data:
        user.marketing_consent = data.pop("marketing_consent")
    prefs.update(data)
    user.preferences = prefs
    db.commit()
    return user


@router.get("/me/organisations", response_model=list[MembershipOut])
def my_organisations(user: CurrentUser, db: DB):
    rows = db.scalars(select(Membership).where(Membership.user_id == user.id)).all()
    return [MembershipOut(organisation=m.organisation, role=m.role) for m in rows]


@router.post("/organisations", response_model=OrganisationOut, status_code=201)
def create_organisation(body: OrganisationIn, user: CurrentUser, db: DB, request: Request):
    org = Organisation(**body.model_dump())
    db.add(org)
    db.flush()
    db.add(Membership(user_id=user.id, organisation_id=org.id, role=OrgRole.owner))
    audit(db, request, user, "organisation.create", "organisation", org.id)
    db.commit()
    return org
