"""Index customer history, paid dates and dates of received supplies."""

from pathlib import Path

from alembic import op

revision = "f8d10ac12902"
down_revision = "f8d10ac12901"


def upgrade():
    op.execute((Path(__file__).resolve().parents[2] / "sql/performance_indexes.sql").read_text())


def downgrade():
    for name in ("ix_supplies_received_date", "ix_payments_paid_at", "ix_orders_customer_history"):
        op.drop_index(name)
