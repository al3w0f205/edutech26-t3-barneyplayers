"""Guardian notification email.

Revision ID: 0002_guardian_email
Revises: 0001_initial
"""

from alembic import op
from app.models.tables import ApiUsage

revision = "0002_guardian_email"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE guardian ADD COLUMN IF NOT EXISTS email varchar(250)")
    ApiUsage.__table__.create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    ApiUsage.__table__.drop(bind=op.get_bind(), checkfirst=True)
    op.execute("ALTER TABLE guardian DROP COLUMN IF EXISTS email")
