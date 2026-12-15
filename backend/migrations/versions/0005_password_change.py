"""Czas zmiany hasła do weryfikacji wcześniej wydanych tokenów demonstracyjnych."""

from alembic import op

revision = "0005_password_change"
down_revision = "0004_registration"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE users ADD COLUMN password_changed_at timestamptz")


def downgrade():
    op.execute("ALTER TABLE users DROP COLUMN password_changed_at")
