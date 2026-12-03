"""Base class for response schemas that are built from database objects."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

# A display name: trimmed, 1-100 characters, and no control characters such as line
# breaks (names end up in email subjects and log lines, where those cause trouble).
SafeName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]


class ORMModel(BaseModel):
    # from_attributes lets Pydantic read SQLAlchemy objects (user.email, ...)
    model_config = ConfigDict(from_attributes=True)
