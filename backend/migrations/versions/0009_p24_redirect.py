"""Zachowaj adres sandboxa do wznowienia próby płatności."""

from alembic import op

revision = "0009_p24_redirect"
down_revision = "0008_geocoding_precision"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE payments ADD COLUMN redirect_url text")


def downgrade():
    op.execute("ALTER TABLE payments DROP COLUMN redirect_url")
