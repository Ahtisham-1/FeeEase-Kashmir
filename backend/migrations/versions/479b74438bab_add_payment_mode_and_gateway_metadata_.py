"""add payment mode and gateway metadata columns

Revision ID: 479b74438bab
Revises: 633f21faf8b0
Create Date: 2026-12-12 23:24:22.398218

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '479b74438bab'
down_revision: Union[str, Sequence[str], None] = '633f21faf8b0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "payment",
        sa.Column(
            "payment_mode",
            sa.String(length=32),
            server_default="simulated",
            nullable=False,
        ),
    )
    op.alter_column("payment", "payment_mode", server_default=None)
    op.add_column(
        "payment", sa.Column("gateway_provider", sa.String(length=32), nullable=True)
    )
    op.add_column(
        "payment", sa.Column("gateway_order_id", sa.String(length=128), nullable=True)
    )
    op.add_column(
        "payment", sa.Column("gateway_payment_id", sa.String(length=128), nullable=True)
    )
    op.add_column(
        "payment", sa.Column("recorded_by_user_id", sa.Integer(), nullable=True)
    )
    op.create_unique_constraint(
        "uq_payment_gateway_provider_payment_id",
        "payment",
        ["gateway_provider", "gateway_payment_id"],
    )
    op.create_foreign_key(
        "payment_recorded_by_user_id_fkey",
        "payment",
        "user",
        ["recorded_by_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "payment_recorded_by_user_id_fkey", "payment", type_="foreignkey"
    )
    op.drop_constraint(
        "uq_payment_gateway_provider_payment_id", "payment", type_="unique"
    )
    op.drop_column("payment", "recorded_by_user_id")
    op.drop_column("payment", "gateway_payment_id")
    op.drop_column("payment", "gateway_order_id")
    op.drop_column("payment", "gateway_provider")
    op.drop_column("payment", "payment_mode")
