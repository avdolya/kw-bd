"""Protect accepted supply documents from edits."""

from alembic import op

revision = "f8d10ac12903"
down_revision = "f8d10ac12902"


def upgrade():
    op.execute("""
        CREATE FUNCTION protect_received_supply() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.status = 'received' AND NEW IS DISTINCT FROM OLD THEN
                RAISE EXCEPTION USING ERRCODE = '23514',
                    MESSAGE = 'Принятую накладную нельзя изменить';
            END IF;
            RETURN NEW;
        END;
        $$;
        CREATE TRIGGER guard_received_supply BEFORE UPDATE ON supplies
        FOR EACH ROW EXECUTE FUNCTION protect_received_supply();
    """)


def downgrade():
    op.execute("DROP TRIGGER guard_received_supply ON supplies")
    op.execute("DROP FUNCTION protect_received_supply()")
