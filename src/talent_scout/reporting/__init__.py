"""Versioned MarketBrief reporting, bounded retries, and rendering package."""

from talent_scout.reporting.builder import (
    build_deterministic_fallback_summary,
    build_market_brief_facts,
    determine_report_status,
)
from talent_scout.reporting.generator import generate_reliable_market_brief
from talent_scout.reporting.renderer import (
    escape_markdown,
    export_market_brief_json,
    render_market_brief_markdown,
)
from talent_scout.reporting.schemas import (
    MARKET_BRIEF_SCHEMA_VERSION,
    MarketBrief,
    ReportStatus,
    export_market_brief_json_schema,
)

__all__ = [
    "MARKET_BRIEF_SCHEMA_VERSION",
    "MarketBrief",
    "ReportStatus",
    "build_deterministic_fallback_summary",
    "build_market_brief_facts",
    "determine_report_status",
    "escape_markdown",
    "export_market_brief_json",
    "export_market_brief_json_schema",
    "generate_reliable_market_brief",
    "render_market_brief_markdown",
]
