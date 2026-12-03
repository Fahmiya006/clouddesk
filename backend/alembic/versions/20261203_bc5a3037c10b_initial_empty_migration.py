"""initial empty migration

Revision ID: bc5a3037c10b
Revises: 
Create Date: 2026-12-03 17:50:36.872452
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = 'bc5a3037c10b'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
