"""Zachowaj precyzję geokodera przy ponownej weryfikacji granicy zasięgu."""

from alembic import op

revision = "0008_geocoding_precision"
down_revision = "0007_history_redaction"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""ALTER TABLE geocoding_cache ALTER COLUMN latitude TYPE double precision,
        ALTER COLUMN longitude TYPE double precision""")


def downgrade():
    op.execute("""ALTER TABLE geocoding_cache ALTER COLUMN latitude TYPE numeric(9,6),
        ALTER COLUMN longitude TYPE numeric(9,6)""")
