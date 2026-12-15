"""Planistyczna masa jadalnej części jaja w katalogu kuchni."""

from alembic import op

revision = "0011_kitchen_units"
down_revision = "0010_group_changes"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""UPDATE ingredients SET classifications=classifications || jsonb_build_object('grams_per_piece', 50)
               WHERE id='55e15e5b-2268-5c12-a138-e77e8237d38b' AND NOT (classifications ? 'grams_per_piece')""")


def downgrade():
    op.execute("""UPDATE ingredients SET classifications=classifications-'grams_per_piece'
               WHERE id='55e15e5b-2268-5c12-a138-e77e8237d38b' AND classifications->>'grams_per_piece'='50'""")
