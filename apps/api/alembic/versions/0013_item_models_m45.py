"""catalogue items: real 3D model (normalised GLB) + its turn (M45)

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-02 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0013'
down_revision: Union[str, Sequence[str], None] = '0012'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('furniture_items') as b:
        b.add_column(sa.Column('model_file', sa.String(), nullable=True))
        b.add_column(sa.Column('model_turn', sa.Integer(), nullable=True))
        b.add_column(sa.Column('model_dims', sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('furniture_items') as b:
        b.drop_column('model_dims'); b.drop_column('model_turn'); b.drop_column('model_file')
