"""enforce fee and payment db constraints

Revision ID: cd8c3dde61e1
Revises: b37b718779f5
Create Date: 2026-12-12 21:16:53.433378

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'cd8c3dde61e1'
down_revision: Union[str, Sequence[str], None] = 'b37b718779f5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column(
        "feeobligation",
        "student_id",
        existing_type=sa.INTEGER(),
        nullable=False,
    )
    op.execute(
        "ALTER TABLE feeobligation DROP CONSTRAINT IF EXISTS feeobligation_school_id_fkey"
    )
    op.execute(
        "ALTER TABLE feeobligation DROP CONSTRAINT IF EXISTS fk_feeobligation_school_id_school"
    )
    op.drop_constraint(
        "feeobligation_student_id_fkey", "feeobligation", type_="foreignkey"
    )
    op.create_foreign_key(
        "feeobligation_school_id_fkey",
        "feeobligation",
        "school",
        ["school_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "feeobligation_student_id_fkey",
        "feeobligation",
        "studentblueprint",
        ["student_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_feeobligation_fee_amount_positive",
        "feeobligation",
        "fee_amount > 0",
    )

    op.add_column(
        "payment",
        sa.Column(
            "paid_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.alter_column("payment", "paid_at", server_default=None)
    op.alter_column(
        "payment",
        "fee_id",
        existing_type=sa.INTEGER(),
        nullable=False,
    )
    op.alter_column(
        "payment",
        "student_id",
        existing_type=sa.INTEGER(),
        nullable=False,
    )
    op.execute("ALTER TABLE payment DROP CONSTRAINT IF EXISTS payment_school_id_fkey")
    op.execute(
        "ALTER TABLE payment DROP CONSTRAINT IF EXISTS fk_payment_school_id_school"
    )
    op.drop_constraint("payment_student_id_fkey", "payment", type_="foreignkey")
    op.drop_constraint("payment_fee_id_fkey", "payment", type_="foreignkey")
    op.create_foreign_key(
        "payment_fee_id_fkey",
        "payment",
        "feeobligation",
        ["fee_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "payment_school_id_fkey",
        "payment",
        "school",
        ["school_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "payment_student_id_fkey",
        "payment",
        "studentblueprint",
        ["student_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_payment_amount_positive",
        "payment",
        "amount > 0",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("ck_payment_amount_positive", "payment", type_="check")
    op.drop_constraint("payment_student_id_fkey", "payment", type_="foreignkey")
    op.drop_constraint("payment_school_id_fkey", "payment", type_="foreignkey")
    op.drop_constraint("payment_fee_id_fkey", "payment", type_="foreignkey")
    op.create_foreign_key(
        "payment_fee_id_fkey", "payment", "feeobligation", ["fee_id"], ["id"]
    )
    op.create_foreign_key(
        "payment_student_id_fkey",
        "payment",
        "studentblueprint",
        ["student_id"],
        ["id"],
    )
    op.create_foreign_key(
        "payment_school_id_fkey", "payment", "school", ["school_id"], ["id"]
    )
    op.alter_column(
        "payment",
        "student_id",
        existing_type=sa.INTEGER(),
        nullable=True,
    )
    op.alter_column(
        "payment",
        "fee_id",
        existing_type=sa.INTEGER(),
        nullable=True,
    )
    op.drop_column("payment", "paid_at")

    op.drop_constraint(
        "ck_feeobligation_fee_amount_positive", "feeobligation", type_="check"
    )
    op.drop_constraint(
        "feeobligation_student_id_fkey", "feeobligation", type_="foreignkey"
    )
    op.drop_constraint(
        "feeobligation_school_id_fkey", "feeobligation", type_="foreignkey"
    )
    op.create_foreign_key(
        "feeobligation_student_id_fkey",
        "feeobligation",
        "studentblueprint",
        ["student_id"],
        ["id"],
    )
    op.create_foreign_key(
        "feeobligation_school_id_fkey",
        "feeobligation",
        "school",
        ["school_id"],
        ["id"],
    )
    op.alter_column(
        "feeobligation",
        "student_id",
        existing_type=sa.INTEGER(),
        nullable=True,
    )
