"""HD render jobs (Blender / Cycles) (M44)

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-01 16:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0012'
down_revision: Union[str, Sequence[str], None] = '0011'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('render_jobs',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('project_id', sa.String(), nullable=False),
        sa.Column('room_id', sa.String(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=True),
        sa.Column('view', sa.String(), nullable=False),
        sa.Column('quality', sa.String(), nullable=False),
        sa.Column('hour', sa.Float(), nullable=False),
        sa.Column('lights', sa.Boolean(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('progress', sa.String(), nullable=True),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('document_id', sa.String(), nullable=True),
        sa.Column('requested_by', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id']),
        sa.ForeignKeyConstraint(['room_id'], ['rooms.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_render_jobs_room_id', 'render_jobs', ['room_id'])
    op.create_index('ix_render_jobs_status', 'render_jobs', ['status'])


def downgrade() -> None:
    op.drop_index('ix_render_jobs_status', 'render_jobs'); op.drop_index('ix_render_jobs_room_id', 'render_jobs')
    op.drop_table('render_jobs')
