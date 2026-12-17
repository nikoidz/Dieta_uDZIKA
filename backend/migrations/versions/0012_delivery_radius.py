"""Zmiana promienia centrów dostaw na 20 km."""

from alembic import op

revision = "0012_delivery_radius"
down_revision = "0011_kitchen_units"
branch_labels = None
depends_on = None


def set_radius(radius):
    op.drop_constraint(
        "delivery_regions_radius_km_check", "delivery_regions", type_="check"
    )
    op.execute(f"UPDATE delivery_regions SET radius_km = {radius}")
    op.create_check_constraint(
        "delivery_regions_radius_km_check", "delivery_regions", f"radius_km = {radius}"
    )
    op.execute(
        f"COMMENT ON TABLE delivery_regions IS 'Punkty referencyjne osiemnastu miast z promieniem {radius} km.'"
    )


def upgrade():
    set_radius(20)


def downgrade():
    set_radius(50)
