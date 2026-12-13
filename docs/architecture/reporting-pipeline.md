# Reporting Pipeline Architecture

`generate_report` integrates `generate_reliable_market_brief` into the LangGraph workflow (`src/talent_scout/agent/nodes/report_generator.py`) and exposes JSON and Markdown exports through `get_market_research_result` (`src/talent_scout/services/research.py`).

See [reporting-pipeline.mmd](file:///c:/Users/abhis/Desktop/Talent_Market_Scout/docs/diagrams/reporting-pipeline.mmd).
