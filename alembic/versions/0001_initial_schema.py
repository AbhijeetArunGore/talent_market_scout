"""Initial durable persistence schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "research_runs",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("thread_id", sa.String(length=128), nullable=False),
        sa.Column("request_payload", sa.JSON(), nullable=False),
        sa.Column("approved_research_plan", sa.JSON(), nullable=True),
        sa.Column("approval_request", sa.JSON(), nullable=True),
        sa.Column("approval_status", sa.String(length=32), nullable=True),
        sa.Column("lifecycle_status", sa.String(length=32), nullable=False),
        sa.Column("current_stage", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_category", sa.String(length=64), nullable=True),
        sa.Column("safe_failure_message", sa.Text(), nullable=True),
        sa.Column("execution_attempt", sa.Integer(), nullable=False),
        sa.Column("correlation_id", sa.String(length=128), nullable=True),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("thread_id"),
    )
    op.create_index("ix_research_runs_thread_id", "research_runs", ["thread_id"], unique=True)
    op.create_index(
        "ix_research_runs_lifecycle_status", "research_runs", ["lifecycle_status"], unique=False
    )
    op.create_index("ix_research_runs_created_at", "research_runs", ["created_at"], unique=False)

    op.create_table(
        "market_reports",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("report_id", sa.String(length=64), nullable=False),
        sa.Column("thread_id", sa.String(length=128), nullable=False),
        sa.Column("schema_version", sa.String(length=32), nullable=False),
        sa.Column("report_status", sa.String(length=32), nullable=False),
        sa.Column("market_brief_json", sa.JSON(), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("methodology_version", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["thread_id"], ["research_runs.thread_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("report_id", name="uq_market_reports_report_id"),
        sa.UniqueConstraint("thread_id", name="uq_market_reports_thread_id"),
    )
    op.create_index("ix_market_reports_report_id", "market_reports", ["report_id"], unique=False)
    op.create_index(
        "ix_market_reports_report_status", "market_reports", ["report_status"], unique=False
    )
    op.create_index("ix_market_reports_thread_id", "market_reports", ["thread_id"], unique=False)

    op.create_table(
        "execution_records",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("thread_id", sa.String(length=128), nullable=False),
        sa.Column("execution_status", sa.String(length=32), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("worker_id", sa.String(length=128), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_payload", sa.JSON(), nullable=False),
        sa.Column("failure_category", sa.String(length=64), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["thread_id"], ["research_runs.thread_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_execution_claim_lookup",
        "execution_records",
        ["execution_status", "next_retry_at", "lease_expires_at"],
        unique=False,
    )
    op.create_index(
        "ix_execution_records_execution_status",
        "execution_records",
        ["execution_status"],
        unique=False,
    )
    op.create_index(
        "ix_execution_records_lease_expires_at",
        "execution_records",
        ["lease_expires_at"],
        unique=False,
    )
    op.create_index(
        "ix_execution_records_next_retry_at", "execution_records", ["next_retry_at"], unique=False
    )
    op.create_index(
        "ix_execution_records_thread_id", "execution_records", ["thread_id"], unique=False
    )

    op.create_table(
        "audit_events",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("thread_id", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("actor", sa.String(length=32), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("correlation_id", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["thread_id"], ["research_runs.thread_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_events_created_at", "audit_events", ["created_at"], unique=False)
    op.create_index("ix_audit_events_event_type", "audit_events", ["event_type"], unique=False)
    op.create_index("ix_audit_events_thread_id", "audit_events", ["thread_id"], unique=False)


def downgrade() -> None:
    op.drop_table("audit_events")
    op.drop_table("execution_records")
    op.drop_table("market_reports")
    op.drop_table("research_runs")
