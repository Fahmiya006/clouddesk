"""Base class for response schemas that are built from database objects."""

from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    # from_attributes lets Pydantic read SQLAlchemy objects (user.email, ...)
    model_config = ConfigDict(from_attributes=True)
