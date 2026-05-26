"""Merge migration branches

Revision ID: 206eb20fcbce
Revises: d00000000000, e4094f3d024b
Create Date: 2026-04-18 16:24:05.659185

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '206eb20fcbce'
down_revision: Union[str, Sequence[str], None] = ('d00000000000', 'e4094f3d024b')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
