"""Run three EXPLAIN ANALYZE comparisons in a rolled-back transaction."""

import argparse
from datetime import date
import json
from pathlib import Path
from statistics import median
from uuid import uuid4

from sqlalchemy import create_engine, text

from core.models.db_helper import db_helper
from scripts.seed import SQL, populate

INDEXES = ("ix_orders_customer_history", "ix_payments_paid_at", "ix_supplies_received_date")
REPORTS = ("customer_orders", "daily_sales", "supplier_receipts")


def explain(connection, report, parameters):
    query = (SQL / f"reports/{report}.sql").read_text()
    statement = text("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query)
    plans = [connection.scalar(statement, parameters)[0] for _ in range(6)]
    sample = sorted(plans[1:], key=lambda plan: plan["Execution Time"])[2]
    node = sample["Plan"]
    return {
        "median_ms": median(plan["Execution Time"] for plan in plans[1:]),
        "shared_hit_blocks": node.get("Shared Hit Blocks", 0),
        "shared_read_blocks": node.get("Shared Read Blocks", 0),
        "representative_plan": sample,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    engine = create_engine(db_helper.engine.url)
    prefix = f"bench-{uuid4().hex[:16]}"
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                populate(connection, prefix, 100000)
                for table in ("orders", "payments", "supplies", "order_items", "supply_items"):
                    connection.exec_driver_sql(f"ANALYZE {table}")
                customer = connection.scalar(text("SELECT id FROM users WHERE email=:email"),
                                             {"email": f"{prefix}-1@example.com"})
                parameters = dict(ref_id=customer, start_date=date(2026, 3, 5), end_date=date(2026, 3, 7),
                                  limit=20, offset=0)
                for index in INDEXES:
                    connection.exec_driver_sql(f"DROP INDEX IF EXISTS {index}")
                before = {name: explain(connection, name, parameters) for name in REPORTS}
                connection.exec_driver_sql((SQL / "performance_indexes.sql").read_text())
                after = {name: explain(connection, name, parameters) for name in REPORTS}
                result = {"postgresql": connection.scalar(text("SHOW server_version")),
                          "orders_generated": 100000, "supplies_generated": 20000,
                          "warmups": 1, "measured_runs": 5,
                          "reports": {name: {"before": before[name], "after": after[name]} for name in REPORTS}}
            finally:
                transaction.rollback()
    finally:
        engine.dispose()
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    for name, measurement in result["reports"].items():
        print(name, *(measurement[stage]["median_ms"] for stage in ("before", "after")))


if __name__ == "__main__":
    main()
