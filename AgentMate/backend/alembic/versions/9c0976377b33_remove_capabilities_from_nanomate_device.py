"""remove_capabilities_from_nanomate_device

Revision ID: 9c0976377b33
Revises: cb82d29c4d03
Create Date: 2026-04-15 15:05:11.389574

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9c0976377b33'
down_revision: Union[str, Sequence[str], None] = 'cb82d29c4d03'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('users') as batch_op:
        batch_op.alter_column('email',
                   existing_type=sa.VARCHAR(length=255),
                   nullable=True)

def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('users') as batch_op:
        batch_op.alter_column('email',
                   existing_type=sa.VARCHAR(length=255),
                   nullable=False)
