"""enforce student parent user otp constraints

Revision ID: b25f9398f705
Revises: a3262044fdc2
Create Date: 2026-12-15 21:17:31.819767

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b25f9398f705'
down_revision: Union[str, Sequence[str], None] = 'a3262044fdc2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('parentblueprint', sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False))
    op.create_unique_constraint('uq_parent_school_phone', 'parentblueprint', ['school_id', 'phone'])
    op.execute('ALTER TABLE parentblueprint DROP CONSTRAINT IF EXISTS parentblueprint_school_id_fkey')
    op.create_foreign_key(
        'parentblueprint_school_id_fkey', 'parentblueprint', 'school', ['school_id'], ['id'], ondelete='RESTRICT'
    )

    op.execute('ALTER TABLE phoneotp DROP CONSTRAINT IF EXISTS phoneotp_user_id_fkey')
    op.create_foreign_key(
        'phoneotp_user_id_fkey', 'phoneotp', 'user', ['user_id'], ['id'], ondelete='RESTRICT'
    )

    op.add_column('studentblueprint', sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False))
    op.execute('ALTER TABLE studentblueprint DROP CONSTRAINT IF EXISTS studentblueprint_school_id_fkey')
    op.execute('ALTER TABLE studentblueprint DROP CONSTRAINT IF EXISTS studentblueprint_parent_id_fkey')
    op.create_foreign_key(
        'studentblueprint_school_id_fkey', 'studentblueprint', 'school', ['school_id'], ['id'], ondelete='RESTRICT'
    )
    op.create_foreign_key(
        'studentblueprint_parent_id_fkey', 'studentblueprint', 'parentblueprint', ['parent_id'], ['id'], ondelete='RESTRICT'
    )
    op.create_check_constraint(
        'ck_student_tuition_fee_positive', 'studentblueprint', 'tuition_fee > 0'
    )
    op.create_check_constraint(
        'ck_student_transport_fee_non_negative', 'studentblueprint', 'transport_fee >= 0'
    )

    op.execute('ALTER TABLE "user" DROP CONSTRAINT IF EXISTS user_school_id_fkey')
    op.execute('ALTER TABLE "user" DROP CONSTRAINT IF EXISTS user_parent_id_fkey')
    op.create_foreign_key(
        'user_school_id_fkey', 'user', 'school', ['school_id'], ['id'], ondelete='RESTRICT'
    )
    op.create_foreign_key(
        'user_parent_id_fkey', 'user', 'parentblueprint', ['parent_id'], ['id'], ondelete='RESTRICT'
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('user_parent_id_fkey', 'user', type_='foreignkey')
    op.drop_constraint('user_school_id_fkey', 'user', type_='foreignkey')
    op.create_foreign_key('user_parent_id_fkey', 'user', 'parentblueprint', ['parent_id'], ['id'])
    op.create_foreign_key('user_school_id_fkey', 'user', 'school', ['school_id'], ['id'])

    op.drop_constraint('ck_student_transport_fee_non_negative', 'studentblueprint', type_='check')
    op.drop_constraint('ck_student_tuition_fee_positive', 'studentblueprint', type_='check')
    op.drop_constraint('studentblueprint_parent_id_fkey', 'studentblueprint', type_='foreignkey')
    op.drop_constraint('studentblueprint_school_id_fkey', 'studentblueprint', type_='foreignkey')
    op.create_foreign_key('studentblueprint_parent_id_fkey', 'studentblueprint', 'parentblueprint', ['parent_id'], ['id'])
    op.create_foreign_key('studentblueprint_school_id_fkey', 'studentblueprint', 'school', ['school_id'], ['id'])
    op.drop_column('studentblueprint', 'is_active')

    op.drop_constraint('phoneotp_user_id_fkey', 'phoneotp', type_='foreignkey')
    op.create_foreign_key('phoneotp_user_id_fkey', 'phoneotp', 'user', ['user_id'], ['id'])

    op.drop_constraint('parentblueprint_school_id_fkey', 'parentblueprint', type_='foreignkey')
    op.create_foreign_key('parentblueprint_school_id_fkey', 'parentblueprint', 'school', ['school_id'], ['id'])
    op.drop_constraint('uq_parent_school_phone', 'parentblueprint', type_='unique')
    op.drop_column('parentblueprint', 'is_active')
