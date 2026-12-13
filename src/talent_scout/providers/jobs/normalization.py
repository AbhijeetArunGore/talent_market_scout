"""Normalization and deterministic deduplication for job postings."""

import hashlib
import html
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from pydantic import HttpUrl, TypeAdapter, ValidationError

from talent_scout.providers.jobs.schemas import JobPosting

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_URL_ADAPTER = TypeAdapter(HttpUrl)

ADZUNA_COUNTRY_CURRENCIES: dict[str, str] = {
    "in": "INR",
    "gb": "GBP",
    "us": "USD",
    "ca": "CAD",
    "au": "AUD",
    "nz": "NZD",
    "sg": "SGD",
    "za": "ZAR",
    "de": "EUR",
    "fr": "EUR",
    "nl": "EUR",
    "it": "EUR",
    "es": "EUR",
    "at": "EUR",
    "be": "EUR",
    "pl": "PLN",
    "br": "BRL",
    "mx": "MXN",
    "ch": "CHF",
}


def clean_html_text(value: object) -> str | None:
    """Strip HTML tags, unescape entities, and normalize whitespace."""
    if not isinstance(value, str):
        return None
    unescaped = html.unescape(value)
    stripped = _HTML_TAG_RE.sub(" ", unescaped)
    collapsed = " ".join(stripped.split())
    return collapsed or None


def parse_optional_float(value: object) -> float | None:
    """Parse a positive/non-negative numeric value safely."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        num = float(value)
        return num if num >= 0.0 else None
    if isinstance(value, str):
        cleaned = value.strip().replace(",", "")
        if not cleaned:
            return None
        try:
            num = float(cleaned)
            return num if num >= 0.0 else None
        except ValueError:
            return None
    return None


def parse_predicted_flag(value: object) -> bool | None:
    """Normalize Adzuna salary_is_predicted ('0'/'1', 0/1, bool) into bool | None."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if value == 1:
            return True
        if value == 0:
            return False
        return None
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes"}:
            return True
        if lowered in {"0", "false", "no"}:
            return False
    return None


def parse_iso_datetime(value: object) -> datetime | None:
    """Parse an ISO-8601 timestamp into a timezone-aware UTC datetime."""
    if not isinstance(value, str) or not value.strip():
        return None
    candidate = value.strip()
    if candidate.endswith("Z"):
        candidate = f"{candidate[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def parse_optional_url(value: object) -> HttpUrl | None:
    """Validate an HTTP/HTTPS URL, returning None if invalid or missing."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return _URL_ADAPTER.validate_python(value.strip())
    except ValidationError:
        return None


def compute_posting_id(
    *,
    source: str,
    source_job_id: str | None,
    title: str,
    company: str | None,
    location: str | None,
    source_url: HttpUrl | None,
) -> str:
    """Compute a deterministic canonical ID from source + source_job_id or fallback fields."""
    if source_job_id:
        return f"{source}:{source_job_id}"
    fingerprint_parts = [
        source.lower(),
        title.lower(),
        (company or "").lower(),
        (location or "").lower(),
        str(source_url or ""),
    ]
    digest = hashlib.sha256("|".join(fingerprint_parts).encode("utf-8")).hexdigest()[:16]
    return f"{source}:hash:{digest}"


def normalize_adzuna_record(
    raw_record: dict[str, Any],
    *,
    country: str,
    retrieved_at: datetime,
    source: str = "adzuna",
) -> JobPosting:
    """Convert a raw Adzuna job JSON object into a validated canonical JobPosting."""
    title = clean_html_text(raw_record.get("title"))
    if not title:
        raise ValueError("Adzuna record is missing a valid job title.")

    raw_id = raw_record.get("id")
    source_job_id = str(raw_id).strip() if raw_id is not None and str(raw_id).strip() else None

    company_obj = raw_record.get("company")
    company = (
        clean_html_text(company_obj.get("display_name")) if isinstance(company_obj, dict) else None
    )

    location_obj = raw_record.get("location")
    location = (
        clean_html_text(location_obj.get("display_name"))
        if isinstance(location_obj, dict)
        else None
    )

    category_obj = raw_record.get("category")
    category = (
        clean_html_text(category_obj.get("label") or category_obj.get("tag"))
        if isinstance(category_obj, dict)
        else None
    )

    description = clean_html_text(raw_record.get("description"))
    salary_min = parse_optional_float(raw_record.get("salary_min"))
    salary_max = parse_optional_float(raw_record.get("salary_max"))
    if salary_min is not None and salary_max is not None and salary_max < salary_min:
        salary_min, salary_max = salary_max, salary_min

    has_salary = salary_min is not None or salary_max is not None
    normalized_country = country.strip().lower()
    salary_currency = ADZUNA_COUNTRY_CURRENCIES.get(normalized_country) if has_salary else None

    contract_parts = [
        clean_html_text(raw_record.get("contract_time")),
        clean_html_text(raw_record.get("contract_type")),
    ]
    employment_type = " / ".join(part for part in contract_parts if part) or None

    source_url = parse_optional_url(raw_record.get("redirect_url"))
    created_at = parse_iso_datetime(raw_record.get("created"))

    posting_id = compute_posting_id(
        source=source,
        source_job_id=source_job_id,
        title=title,
        company=company,
        location=location,
        source_url=source_url,
    )

    safe_metadata: dict[str, Any] = {}
    for key in ("latitude", "longitude", "adref", "salary_is_predicted"):
        if key in raw_record:
            safe_metadata[key] = raw_record[key]
    if isinstance(location_obj, dict) and "area" in location_obj:
        safe_metadata["location_area"] = location_obj["area"]
    if isinstance(category_obj, dict) and "tag" in category_obj:
        safe_metadata["category_tag"] = category_obj["tag"]

    return JobPosting(
        id=posting_id,
        source=source,
        source_job_id=source_job_id,
        title=title,
        company=company,
        location=location,
        country=normalized_country,
        description=description,
        salary_min=salary_min,
        salary_max=salary_max,
        salary_currency=salary_currency,
        salary_period="unknown",
        salary_is_predicted=parse_predicted_flag(raw_record.get("salary_is_predicted")),
        source_url=source_url,
        created_at=created_at,
        retrieved_at=retrieved_at,
        employment_type=employment_type,
        category=category,
        raw_metadata=safe_metadata,
    )


def deduplicate_postings(postings: Sequence[JobPosting]) -> list[JobPosting]:
    """Deterministically deduplicate postings by primary (source, source_job_id) or canonical id."""
    seen_keys: set[str] = set()
    unique: list[JobPosting] = []

    for posting in postings:
        dedup_key = (
            f"{posting.source}:{posting.source_job_id}" if posting.source_job_id else posting.id
        )
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)
        unique.append(posting)

    return unique
