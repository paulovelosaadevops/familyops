import uuid
from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
)

from familyops_api.models.family_membership import FamilyRole


class FamilyCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        if isinstance(value, str):
            normalized_name = " ".join(value.split())

            if len(normalized_name) < 2:
                raise ValueError("O nome da família deve possuir pelo menos 2 caracteres.")

            return normalized_name

        return value


class FamilyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    current_user_role: FamilyRole
    created_at: datetime
    updated_at: datetime


class FamilyMemberResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    email: EmailStr
    role: FamilyRole
    joined_at: datetime
