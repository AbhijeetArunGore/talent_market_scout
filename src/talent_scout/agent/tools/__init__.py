"""LangChain tool definitions for the Talent Market Scout agent."""

from talent_scout.agent.tools.job_search import JobSearchToolInput, create_job_search_tool

__all__ = ["JobSearchToolInput", "create_job_search_tool"]
