"""Shared fixtures for the governed AI extraction tests (contract v1).

The description is synthetic and free of personal data; the extraction is the
reference output used to test schema, evidence, normalization and evaluation.
"""
import copy

DESCRIPTION = (
    "Senior Data Engineer. We are looking for a Senior Data Engineer with 3-5 "
    "years of experience. Python is required. SQL and Spark are a plus. "
    "Bachelor's degree in Computer Science or a related field. English C1. "
    "Permanent full-time contract. We build machine learning models and use AI "
    "tools daily. Salary 40k-55k EUR per year. Benefits: health insurance and "
    "pension plan. AWS Certified Data Engineer is a plus."
)


def valid_extraction():
    return copy.deepcopy(
        {
            "seniority": {
                "v": "Senior",
                "c": "high",
                "e": "Senior Data Engineer",
                "r": None,
            },
            "years": {
                "min": 3,
                "max": 5,
                "c": "high",
                "e": "3-5 years of experience",
                "r": None,
            },
            "education": {
                "level": "bachelor",
                "field": "Computer Science",
                "c": "high",
                "e": "Bachelor's degree in Computer Science",
                "r": None,
            },
            "certifications": [
                {
                    "name": "AWS Certified Data Engineer",
                    "c": "medium",
                    "e": "AWS Certified Data Engineer is a plus",
                }
            ],
            "languages": [
                {"name": "English", "level": "C1", "c": "high", "e": "English C1"}
            ],
            "skills": [
                {"name": "Python", "must": True, "c": "high", "e": "Python is required"},
                {
                    "name": "SQL",
                    "must": False,
                    "c": "medium",
                    "e": "SQL and Spark are a plus",
                },
                {
                    "name": "Spark",
                    "must": False,
                    "c": "medium",
                    "e": "SQL and Spark are a plus",
                },
            ],
            "benefits": [
                {"name": "health_insurance", "c": "high", "e": "health insurance"},
                {"name": "pension", "c": "high", "e": "pension plan"},
            ],
            "contract": {
                "type": "permanent",
                "schedule": "full_time",
                "c": "high",
                "e": "Permanent full-time contract",
                "r": None,
            },
            "ai_usage": {
                "uses": True,
                "type": "build",
                "c": "high",
                "e": "We build machine learning models",
                "r": None,
            },
            "salary_mentioned": {
                "mentioned": True,
                "raw": "40k-55k EUR",
                "min": 40000,
                "max": 55000,
                "currency": "EUR",
                "period": "YEAR",
                "c": "high",
                "e": "Salary 40k-55k EUR per year",
                "r": None,
            },
        }
    )


def abstained_extraction():
    return copy.deepcopy(
        {
            "seniority": {"v": "Unknown", "c": "high", "e": None, "r": "not stated"},
            "years": {"min": None, "max": None, "c": "high", "e": None, "r": "not stated"},
            "education": {
                "level": "unknown",
                "field": None,
                "c": "medium",
                "e": None,
                "r": "no degree required",
            },
            "certifications": [],
            "languages": [],
            "skills": [],
            "benefits": [],
            "contract": {
                "type": "unknown",
                "schedule": "unknown",
                "c": "low",
                "e": None,
                "r": "not stated",
            },
            "ai_usage": {
                "uses": None,
                "type": "unknown",
                "c": "low",
                "e": None,
                "r": "not stated",
            },
            "salary_mentioned": {
                "mentioned": False,
                "raw": None,
                "min": None,
                "max": None,
                "currency": None,
                "period": "unknown",
                "c": "high",
                "e": None,
                "r": "no salary mentioned",
            },
        }
    )


def gold_record(sample_id, expected, split="test", description=DESCRIPTION):
    record = {"sample_id": sample_id, "split": split, "expected": expected}
    if description is not None:
        record["description"] = description
    return record


def prediction_record(sample_id, extraction, usage=None):
    record = {"sample_id": sample_id, "extraction": extraction}
    if usage is not None:
        record["usage"] = usage
    return record
