# Deterministic Markdown Rendering

`render_market_brief_markdown` (`src/talent_scout/reporting/renderer.py`) renders a `MarketBrief` into 13 fixed sections with zero LLM or network calls:

1. Title & Generation Metadata
2. Research Scope
3. Executive Summary
4. Market Overview
5. Skills Demand
6. Skill Combinations
7. Compensation
8. Experience and Geography
9. Employers
10. Evidence-Backed Insights
11. Confidence Assessment
12. Limitations and Methodology
13. Source Appendix

Untrusted strings (job titles, employer names, locations) are escaped via `escape_markdown`, and URLs are restricted to `http://` or `https://`.
