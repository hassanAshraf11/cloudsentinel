"""Extend the role catalog with an owner role above admin.

Revision ID: 0005_roles
Revises: 0004_identity
"""
from alembic import op

revision = "0005_roles"
down_revision = "0004_identity"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check")
    op.execute("ALTER TABLE users ADD CONSTRAINT users_role_check "
               "CHECK (role IN ('owner','admin','analyst','viewer'))")


def downgrade():
    op.execute("UPDATE users SET role='admin' WHERE role='owner'")
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check")
    op.execute("ALTER TABLE users ADD CONSTRAINT users_role_check "
               "CHECK (role IN ('admin','analyst','viewer'))")
