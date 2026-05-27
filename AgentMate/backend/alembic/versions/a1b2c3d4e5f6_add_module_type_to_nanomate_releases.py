"""Add module_type to nanomate_releases

Revision ID: a1b2c3d4e5f6
Revises: 7884c0294b78
Create Date: 2026-05-27 11:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = 'b59c246994a0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add module_type column; existing rows default to 'nanomate' for backwards compatibility."""
    with op.batch_alter_table('nanomate_releases', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                'module_type',
                sa.String(length=50),
                nullable=False,
                server_default='nanomate'
            )
        )


def downgrade() -> None:
    """Remove module_type column."""
    with op.batch_alter_table('nanomate_releases', schema=None) as batch_op:
        batch_op.drop_column('module_type')
