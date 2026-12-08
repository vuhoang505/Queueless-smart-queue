"""Initial QueueLess schema.

Revision ID: 20261114_0001
Revises:
"""
from alembic import op

from app.models import Base

revision = "20261114_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Models carry all PK/FK/unique/check/index declarations. This bootstrap migration is
    # intentionally tied to v0.1; subsequent changes use explicit Alembic operations.
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=False)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind, checkfirst=True)

