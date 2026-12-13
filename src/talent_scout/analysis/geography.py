"""Geographic normalization and distribution analysis."""

from collections import Counter, defaultdict
from collections.abc import Sequence

from talent_scout.analysis.schemas import GeographyReport
from talent_scout.providers.jobs.schemas import JobPosting

CITY_ALIASES: dict[str, str] = {
    "bengaluru": "Bangalore",
    "bangalore": "Bangalore",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "new delhi": "Delhi",
    "delhi": "Delhi",
    "hyderabad": "Hyderabad",
    "pune": "Pune",
    "chennai": "Chennai",
    "madras": "Chennai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "noida": "Noida",
}


def normalize_city_name(raw_location: str) -> str:
    """Extract and carefully normalize the leading city token."""
    first_segment = raw_location.split(",")[0].strip()
    if not first_segment:
        return raw_location.strip()
    return CITY_ALIASES.get(first_segment.lower(), first_segment)


def analyze_geography(postings: Sequence[JobPosting]) -> GeographyReport:
    """Compute city, region, and country posting distributions with raw variants preserved."""
    total = len(postings)
    city_counts: Counter[str] = Counter()
    region_counts: Counter[str] = Counter()
    country_counts: Counter[str] = Counter()
    variants: dict[str, set[str]] = defaultdict(set)
    job_ids_by_city: dict[str, list[str]] = defaultdict(list)
    missing_location = 0

    for posting in postings:
        country_counts[posting.country.upper()] += 1
        if not posting.location:
            missing_location += 1
            continue

        city = normalize_city_name(posting.location)
        city_counts[city] += 1
        variants[city].add(posting.location)
        job_ids_by_city[city].append(posting.id)

        parts = [p.strip() for p in posting.location.split(",") if p.strip()]
        if len(parts) >= 2:
            region_counts[parts[1]] += 1

    return GeographyReport(
        denominator=total,
        city_counts=dict(city_counts.most_common()),
        region_counts=dict(region_counts.most_common()),
        country_counts=dict(country_counts.most_common()),
        normalized_city_variants={
            city: sorted(raw_set) for city, raw_set in sorted(variants.items())
        },
        missing_location_count=missing_location,
        supporting_job_ids_by_city={
            city: sorted(ids) for city, ids in sorted(job_ids_by_city.items())
        },
    )
