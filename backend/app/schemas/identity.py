import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.identity import OrgRole, PlatformRole


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    language: str = Field(default="en", pattern="^(en|hi|bn)$")
    marketing_consent: bool = False


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None
    language: str
    platform_role: PlatformRole
    marketing_consent: bool
    preferences: dict


class PreferencesIn(BaseModel):
    language: str | None = Field(default=None, pattern="^(en|hi|bn)$")
    marketing_consent: bool | None = None
    favourite_market_ids: list[uuid.UUID] | None = None
    default_unit: str | None = Field(default=None, pattern="^(g|10g|kg|troy_oz)$")
    quiet_hours: dict | None = None


class OrganisationIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    city: str | None = None
    state: str | None = None
    country: str = Field(default="IN", min_length=2, max_length=2)
    erp_product: str | None = Field(default=None, pattern="^(crownlite|crownpro|crownbiz|crown24k)$")


class OrganisationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    city: str | None
    state: str | None
    country: str
    erp_product: str | None
    is_verified: bool


class MembershipOut(BaseModel):
    organisation: OrganisationOut
    role: OrgRole
