"""initial schema (base revision)

Revision ID: 670afa43d25c
Revises:
Create Date: 2099-08-31 00:00:00.000000

The original base migration was never committed (migrations/versions/ was
git-ignored), which left the revision graph unresolvable on a fresh clone.
The base tables are created by db.create_all() in create_app(), so this
revision is intentionally a no-op that restores a valid chain.
"""

revision = '670afa43d25c'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
