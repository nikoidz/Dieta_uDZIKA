"""Data przyjęcia zasad aplikacji i współdzielone limity operacji konta."""

from alembic import op

revision = "0004_registration"
down_revision = "0003_funding"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE users ADD COLUMN demo_terms_accepted_at timestamptz")
    op.execute("""CREATE TABLE auth_rate_limits (
        bucket text PRIMARY KEY, expires_at timestamptz NOT NULL, hits integer NOT NULL CHECK(hits>0)
    )""")
    op.execute("CREATE INDEX auth_rate_limits_expiry ON auth_rate_limits(expires_at)")


def downgrade():
    op.execute("DROP TABLE auth_rate_limits")
    op.execute("ALTER TABLE users DROP COLUMN demo_terms_accepted_at")
