"""initial schema (all ORM tables + pg_trgm extension)

Revision ID: 20260207_001
Revises:
Create Date: 2026-02-07

Bootstrap uses SQLAlchemy metadata create_all for the first revision so the ORM
remains the single structural source of truth; later revisions should use
explicit op.* operations.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "20260207_001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    # ORM is source of truth for v1 schema
    from historic_simulator.db.models import Base

    Base.metadata.create_all(bind=bind)
    op.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))


def downgrade() -> None:
    bind = op.get_bind()
    op.execute(text("DROP EXTENSION IF EXISTS pg_trgm"))
    from historic_simulator.db.models import Base

    Base.metadata.drop_all(bind=bind)
