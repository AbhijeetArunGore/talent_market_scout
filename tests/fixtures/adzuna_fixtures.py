"""Deterministic synthetic Adzuna-shaped fixtures for offline testing ONLY.

These records are synthetic test fixtures and must never be treated as real market data.
"""

from typing import Any

SYNTHETIC_ADZUNA_PAGE_1: list[dict[str, Any]] = [
    {
        "id": "adz-1001",
        "title": "<strong>Senior Python Developer</strong>",
        "description": "<p>Build FastAPI &amp; PostgreSQL services in Bangalore.</p>",
        "created": "2026-12-10T09:30:00Z",
        "redirect_url": "https://www.adzuna.in/jobs/details/1001",
        "salary_min": 1800000,
        "salary_max": 2600000,
        "salary_is_predicted": "0",
        "company": {"display_name": "Acme Cloud India"},
        "location": {
            "display_name": "Bangalore, Karnataka",
            "area": ["India", "Karnataka", "Bangalore"],
        },
        "category": {"tag": "it-jobs", "label": "IT Jobs"},
        "contract_time": "full_time",
        "contract_type": "permanent",
        "latitude": 12.9716,
        "longitude": 77.5946,
    },
    {
        "id": "adz-1002",
        "title": "Python Backend Engineer",
        "description": "Async microservices with Python and Docker.",
        "created": "2026-12-11T14:15:00+05:30",
        "redirect_url": "not-a-valid-url",
        "salary_min": 1500000,
        "salary_max": 1200000,  # Intentionally swapped to test normalization
        "salary_is_predicted": "1",
        "company": {},
        "location": {"display_name": "Bengaluru"},
    },
]

SYNTHETIC_ADZUNA_PAGE_2: list[dict[str, Any]] = [
    {
        "id": "adz-1001",  # Duplicate across pages
        "title": "Senior Python Developer",
        "description": "Duplicate posting across pagination boundary.",
        "created": "2026-12-10T09:30:00Z",
        "redirect_url": "https://www.adzuna.in/jobs/details/1001",
    },
    {
        "id": "adz-1003",
        "title": "Staff Python Platform Engineer",
        "description": None,
        "created": None,
        "redirect_url": "https://www.adzuna.in/jobs/details/1003",
        "company": {"display_name": "Beta Systems"},
        "location": {"display_name": "Hyderabad, Telangana"},
    },
]
