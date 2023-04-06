"""Create resource leases and their expiry index."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "shared_locks",
        sa.Column("namespace", sa.Text(), nullable=False),
        sa.Column("resource", sa.Text(), nullable=False),
        sa.Column("token", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("namespace", "resource"),
    )
    op.create_index("shared_locks_expiry_idx", "shared_locks", ["expires_at"])


def downgrade() -> None:
    op.drop_index("shared_locks_expiry_idx", table_name="shared_locks")
    op.drop_table("shared_locks")
