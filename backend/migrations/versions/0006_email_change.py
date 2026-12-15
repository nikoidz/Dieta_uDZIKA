"""Czas zmiany loginu oraz adres do powiadomienia po potwierdzeniu."""

from alembic import op

revision = "0006_email_change"
down_revision = "0005_password_change"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE users ADD COLUMN email_changed_at timestamptz")
    op.execute("ALTER TABLE email_change_tokens ADD COLUMN previous_email text")


def downgrade():
    op.execute("ALTER TABLE email_change_tokens DROP COLUMN previous_email")
    op.execute("ALTER TABLE users DROP COLUMN email_changed_at")
