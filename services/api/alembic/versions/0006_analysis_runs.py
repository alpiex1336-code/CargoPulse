"""Add isolated, tenant-scoped analysis jobs with immutable inputs/results."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    payload = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
    op.create_table(
        "analysis_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("scenario_hash", sa.String(64), nullable=False),
        sa.Column("policy_hash", sa.String(64), nullable=False),
        sa.Column("requested_by", sa.String(200), nullable=False),
        sa.Column("request", payload, nullable=False),
        sa.Column("input_snapshot", payload, nullable=True),
        sa.Column("result", payload, nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("lease_owner", sa.String(100), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.String(100), nullable=True),
    )
    op.create_index("ix_analysis_runs_tenant_id", "analysis_runs", ["tenant_id"])
    op.create_index("ix_analysis_runs_status", "analysis_runs", ["status"])
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("""
        ALTER TABLE analysis_runs ENABLE ROW LEVEL SECURITY;
        ALTER TABLE analysis_runs FORCE ROW LEVEL SECURITY;
        CREATE POLICY tenant_isolation ON analysis_runs
          USING (tenant_id = current_setting('app.current_tenant', true))
          WITH CHECK (tenant_id = current_setting('app.current_tenant', true));
        CREATE FUNCTION public.cargopulse_analysis_immutable() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$ BEGIN
          IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'immutable analysis record'; END IF;
          IF NEW.request IS DISTINCT FROM OLD.request
             OR NEW.input_snapshot IS DISTINCT FROM OLD.input_snapshot
             OR NEW.request_hash <> OLD.request_hash OR NEW.scenario_hash <> OLD.scenario_hash
             OR NEW.policy_hash <> OLD.policy_hash OR NEW.tenant_id <> OLD.tenant_id
             OR NEW.kind <> OLD.kind OR NEW.id <> OLD.id
             OR NEW.requested_by <> OLD.requested_by OR NEW.created_at <> OLD.created_at
             OR OLD.status IN ('COMPLETED', 'CANCELLED', 'FAILED')
          THEN RAISE EXCEPTION 'immutable analysis evidence'; END IF;
          RETURN NEW;
        END $$;
        CREATE TRIGGER analysis_runs_immutable BEFORE UPDATE OR DELETE ON analysis_runs
          FOR EACH ROW EXECUTE FUNCTION public.cargopulse_analysis_immutable();
    """)


def downgrade():
    raise RuntimeError("Analysis evidence downgrade is unsafe; restore into a separate database")
