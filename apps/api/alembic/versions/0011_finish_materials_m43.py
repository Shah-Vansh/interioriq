"""material library: laminate / veneer / fabric / stone / paint swatches with a photo (M43)

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-01 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0011'
down_revision: Union[str, Sequence[str], None] = '0010'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('finish_materials',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('code', sa.String(), nullable=True),
        sa.Column('brand', sa.String(), nullable=True),
        sa.Column('kind', sa.String(), nullable=False),
        sa.Column('finish', sa.String(), nullable=False),
        sa.Column('colour', sa.String(), nullable=False),
        sa.Column('photo', sa.String(), nullable=True),
        sa.Column('tile_mm', sa.Float(), nullable=False),
        sa.Column('archived', sa.Boolean(), nullable=False),
        sa.Column('created_by', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'))


def downgrade() -> None:
    op.drop_table('finish_materials')
