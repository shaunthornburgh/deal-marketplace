import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, StringConstraints

from app.models import Role

NormalizedEmail = Annotated[EmailStr, AfterValidator(lambda v: v.strip().lower())]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    role: Role

    model_config = {"from_attributes": True}


class MagicLinkRequest(BaseModel):
    email: NormalizedEmail


class VerifyRequest(BaseModel):
    token: str


class InviteCreate(BaseModel):
    email: NormalizedEmail
    role: Literal["partner", "investor"]


class InviterOut(BaseModel):
    id: uuid.UUID
    name: str

    model_config = {"from_attributes": True}


class InviteOut(BaseModel):
    id: uuid.UUID
    email: str
    role: Role
    status: Literal["pending", "accepted", "expired"]
    created_at: datetime
    expires_at: datetime
    invited_by: InviterOut


class InvitePreview(BaseModel):
    email: str
    role: Role
    invited_by_name: str


class AcceptInvite(BaseModel):
    name: Name
