"""Posting recency and temporal snapshot analysis (UTC-normalized)."""

from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime

from talent_scout.analysis.schemas import RecencyBucket, RecencyReport
from talent_scout.providers.jobs.schemas import JobPosting


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def analyze_recency(
    postings: Sequence[JobPosting],
    *,
    reference_time: datetime | None = None,
) -> RecencyReport:
    """Compute posting age buckets relative to an explicit UTC reference timestamp."""
    ref_utc = _to_utc(reference_time) if reference_time is not None else datetime.now(UTC)
    total = len(postings)
    snapshot_note = (
        "Age buckets reflect the publication timestamps of currently retrieved postings "
        "relative to reference_timestamp. A single snapshot cannot establish hiring "
        "growth or decline trends."
    )

    bucket_ids: dict[str, list[str]] = {
        "last_7_days": [],
        "8_to_30_days": [],
        "31_to_90_days": [],
        "older_than_90_days": [],
        "missing_created_at": [],
    }
    created_timestamps: list[datetime] = []
    creation_dates: Counter[str] = Counter()
    retrieval_dates: Counter[str] = Counter()

    last_7 = 0
    last_30 = 0
    last_90 = 0

    for posting in postings:
        ret_utc = _to_utc(posting.retrieved_at)
        retrieval_dates[ret_utc.date().isoformat()] += 1

        if posting.created_at is None:
            bucket_ids["missing_created_at"].append(posting.id)
            continue

        created_utc = _to_utc(posting.created_at)
        created_timestamps.append(created_utc)
        creation_dates[created_utc.date().isoformat()] += 1

        age_days = max(0.0, (ref_utc - created_utc).total_seconds() / 86400.0)
        if age_days <= 7.0:
            bucket_ids["last_7_days"].append(posting.id)
            last_7 += 1
            last_30 += 1
            last_90 += 1
        elif age_days <= 30.0:
            bucket_ids["8_to_30_days"].append(posting.id)
            last_30 += 1
            last_90 += 1
        elif age_days <= 90.0:
            bucket_ids["31_to_90_days"].append(posting.id)
            last_90 += 1
        else:
            bucket_ids["older_than_90_days"].append(posting.id)

    buckets = [
        RecencyBucket(
            label=label,
            count=len(ids),
            pct=round((len(ids) / total) * 100.0, 2) if total > 0 else 0.0,
            supporting_job_ids=sorted(ids),
        )
        for label, ids in bucket_ids.items()
    ]

    missing_count = len(bucket_ids["missing_created_at"])
    present_count = total - missing_count

    return RecencyReport(
        reference_timestamp=ref_utc,
        oldest_created_at=min(created_timestamps) if created_timestamps else None,
        newest_created_at=max(created_timestamps) if created_timestamps else None,
        created_at_coverage_pct=(round((present_count / total) * 100.0, 2) if total > 0 else 0.0),
        missing_created_at_count=missing_count,
        last_7_days_count=last_7,
        last_30_days_count=last_30,
        last_90_days_count=last_90,
        buckets=buckets,
        creation_date_distribution=dict(sorted(creation_dates.items())),
        retrieval_date_distribution=dict(sorted(retrieval_dates.items())),
        snapshot_limitation_note=snapshot_note,
    )
