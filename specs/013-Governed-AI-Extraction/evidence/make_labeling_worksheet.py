"""Build a local labeling worksheet from the gold-set local copy.

The worksheet contains the full job description, so it must stay outside the
repository. The versioned manifest (`t02-goldset.jsonl`) has no text or PII.

Usage:
    python specs/013-Governed-AI-Extraction/evidence/make_labeling_worksheet.py \
        --input %TEMP%/goldset_local.jsonl \
        --output %TEMP%/t02-labeling-worksheet.jsonl
"""
import argparse
import json


def split_prelabel(value):
    return [x.strip() for x in (value or "").split("|") if x.strip()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    count = 0
    with open(args.input, encoding="utf-8") as src, open(args.output, "w", encoding="utf-8") as dst:
        for line in src:
            if not line.strip():
                continue
            row = json.loads(line)
            out = {
                "sample_id": row["sample_id"],
                "split": row["split"],
                "source": row["source"],
                "job_id": row["job_id"],
                "title": row.get("title") or "",
                "company_name": row.get("company_name") or "",
                "description_clean": row.get("description_clean") or "",
                "prelabels": {
                    "skills": split_prelabel(row.get("li_skills")),
                    "benefits": split_prelabel(row.get("li_benefits")),
                    "experience_level": row.get("li_experience_level") or "",
                },
                "expected": None,
                "labeler": None,
                "labeled_at": None,
                "draft": False,
                "notes": "",
            }
            dst.write(json.dumps(out, ensure_ascii=False) + "\n")
            count += 1
    print(f"wrote {count} rows to {args.output}")


if __name__ == "__main__":
    main()
