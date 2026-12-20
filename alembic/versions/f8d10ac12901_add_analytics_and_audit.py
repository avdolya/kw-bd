"""Add analytical views, audit and order transitions."""

from pathlib import Path

from alembic import op

revision = "f8d10ac12901"
down_revision = "f8d10ac12900"

SQL = Path(__file__).resolve().parents[2] / "sql"


def upgrade():
    for name in ("analytics", "audit"):
        op.execute((SQL / f"{name}.sql").read_text())


def downgrade():
    op.execute("DROP TRIGGER guard_order_status ON orders")
    op.execute("DROP FUNCTION enforce_order_transition()")
    op.execute("DROP TRIGGER audit_supplies ON supplies")
    op.execute("DROP TRIGGER audit_orders ON orders")
    op.execute("DROP FUNCTION audit_document()")
    op.execute("DROP TABLE audit_log")
    op.execute("DROP FUNCTION refresh_daily_sales()")
    op.execute("DROP MATERIALIZED VIEW mv_daily_sales")
    op.execute("DROP VIEW v_order_summary")
    op.execute("DROP VIEW v_available_stock")
