import importlib.util
from pathlib import Path
import unittest
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from core.models.db_helper import db_helper


class SupplyMigrationTests(unittest.TestCase):
    def test_add_document_numbers_preserves_existing_supplies_and_lines(self):
        engine = create_engine(db_helper.engine.url, poolclass=NullPool)
        try:
            with engine.connect() as connection:
                transaction = connection.begin()
                try:
                    schema = f"migration_test_{uuid4().hex}"
                    connection.execute(text(f'CREATE SCHEMA "{schema}"'))
                    connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                    connection.execute(text(
                        "CREATE TABLE supplies (id integer PRIMARY KEY, supplier_id integer NOT NULL, "
                        "status varchar(20) NOT NULL, note text)"
                    ))
                    connection.execute(text(
                        "CREATE TABLE supply_items (id integer PRIMARY KEY, supply_id integer REFERENCES supplies(id), quantity integer)"
                    ))
                    connection.execute(text(
                        "INSERT INTO supplies VALUES (1, 10, 'draft', 'старый документ'), (2, 10, 'received', 'история')"
                    ))
                    connection.execute(text("INSERT INTO supply_items VALUES (1, 1, 5), (2, 2, 7)"))
                    path = Path(__file__).resolve().parents[1] / "alembic/versions/b49c6fe8cb47_add_supplier_document_numbers_.py"
                    spec = importlib.util.spec_from_file_location("document_migration", path)
                    migration = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(migration)
                    with Operations.context(MigrationContext.configure(connection)):
                        migration.upgrade()
                    self.assertEqual(connection.execute(text(
                        "SELECT id, supplier_id, status, note, document_number FROM supplies ORDER BY id"
                    )).all(), [
                        (1, 10, "draft", "старый документ", "LEGACY-1"),
                        (2, 10, "received", "история", "LEGACY-2"),
                    ])
                    self.assertEqual(connection.execute(text("SELECT * FROM supply_items ORDER BY id")).all(), [
                        (1, 1, 5), (2, 2, 7),
                    ])
                finally:
                    transaction.rollback()
        finally:
            engine.dispose()
