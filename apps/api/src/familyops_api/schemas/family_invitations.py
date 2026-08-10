import uuid
from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
)

from familyops_api.models.family_invitation import (
    FamilyInvitationStatus,
)
from familyops_api.models.family_membership import FamilyRole


class FamilyInvitationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    role: FamilyRole

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()

        return value

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: FamilyRole) -> FamilyRole:
        if value == FamilyRole.OWNER:
            raise ValueError("Convites podem usar apenas ADMIN ou MEMBER.")

        return value


class FamilyInvitationAcceptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=32, max_length=512)


class FamilyInvitationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    role: FamilyRole
    status: FamilyInvitationStatus
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class FamilyInvitationCreatedResponse(FamilyInvitationResponse):
    token: str
