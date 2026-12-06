"""
extract_from_bigquery.py
------------------------
Clean, DUCC-compliant, READ-ONLY BigQuery extractor designed to run EXCLUSIVELY
inside the NIH All of Us Researcher Workbench JupyterLab VM.

Key safeguards:
  - Reads CDR dynamically from os.environ["WORKSPACE_CDR"] (never hardcodes IDs).
  - Pure READ-ONLY SQL (uses CTE inlining — requires ZERO bigquery.datasets.create
    or write permissions in the workspace GCP project!).
  - Supports --verify-only, --dry-run (cost estimator), and --execute.
  - Writes compressed Parquet files strictly inside the AoU VM `data_raw/`.
"""

import argparse
import os
from pathlib import Path
from google.cloud import bigquery

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"
OUT_DIR = Path("data_raw")  # Relative to AoU JupyterLab working directory (NEVER download locally!)


def get_env_config():
    cdr = os.environ.get("WORKSPACE_CDR")
    if not cdr:
        raise EnvironmentError(
            "WORKSPACE_CDR environment variable not found. "
            "This script must be executed inside the NIH All of Us Researcher Workbench."
        )
    project = os.environ.get("GOOGLE_PROJECT") or bigquery.Client().project
    return cdr, project


def load_sql(filename: str, cdr: str) -> str:
    return (SQL_DIR / filename).read_text(encoding="utf-8").replace("{CDR}", cdr)


def inline_cohort_cte(sql_cohort: str, sql_downstream: str) -> str:
    """Merge 01_cohort_and_landmarks.sql as the leading CTE for pure read-only execution."""
    sql_body = sql_downstream.replace("`{WORK_DATASET}.cohort_landmarks`", "cohort_landmarks")
    lines = [l for l in sql_body.splitlines() if not l.lstrip().startswith("--")]
    clean_body = "\n".join(lines).lstrip()
    if clean_body.upper().startswith("WITH "):
        clean_body = ",\n" + clean_body[5:]
    return f"WITH cohort_landmarks AS (\n{sql_cohort.rstrip().rstrip(';')}\n)\n{clean_body}"


def estimate_query_cost(client: bigquery.Client, sql: str, label: str) -> float:
    job_config = bigquery.QueryJobConfig(dry_run=True, use_query_cache=False)
    job = client.query(sql, job_config=job_config)
    gb = job.total_bytes_processed / (1024 ** 3)
    est_usd = (job.total_bytes_processed / (1024 ** 4)) * 6.25
    print(f"[DRY-RUN] {label:<35} | {gb:7.2f} GB scanned | est. ${est_usd:.4f}")
    return est_usd


def run_verify(client: bigquery.Client, cdr: str):
    sql_full = load_sql("00_verify_concepts.sql", cdr)
    statements = [
        s.strip()
        for s in sql_full.split(";")
        if s.strip() and not all(l.strip().startswith("--") or not l.strip() for l in s.splitlines())
    ]
    for idx, stmt in enumerate(statements, 1):
        print(f"\n=== Concept Verification Check {idx}/{len(statements)} ===")
        df = client.query(stmt).to_dataframe()
        print(df.to_string(index=False))


def run_extraction(client: bigquery.Client, cdr: str, dry_run: bool, include_fitbit: bool = False):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sql_cohort = load_sql("01_cohort_and_landmarks.sql", cdr)

    jobs = [
        ("01_cohort_and_landmarks.sql", sql_cohort, "cohort_landmarks.parquet"),
    ]
    downstream_specs = [
        ("02_endpoints_separated.sql", "endpoints_separated.parquet"),
        ("03_longitudinal_measurements.sql", "measurements_pre_landmark.parquet"),
        ("04_drug_exposure_classes.sql", "drugs_pre_landmark.parquet"),
        ("05_comorbidities_and_surveys.sql", "comorbidities_and_surveys.parquet"),
    ]
    if include_fitbit:
        downstream_specs.append(("06_fitbit_autonomic.sql", "fitbit_pre_landmark.parquet"))

    for sql_file, pq_name in downstream_specs:
        raw_sql = load_sql(sql_file, cdr)
        jobs.append((sql_file, inline_cohort_cte(sql_cohort, raw_sql), pq_name))

    total_cost = 0.0
    for sql_file, sql_exec, pq_name in jobs:
        total_cost += estimate_query_cost(client, sql_exec, sql_file)
        if not dry_run:
            print(f"  -> Executing {sql_file} -> {OUT_DIR / pq_name} ...")
            df = client.query(sql_exec).to_dataframe()
            df.to_parquet(OUT_DIR / pq_name, index=False)
            print(f"     Saved {pq_name} ({len(df):,} rows)")

    print(f"\nEstimated total BigQuery scan cost: ${total_cost:.4f}")


def main():
    parser = argparse.ArgumentParser(description="Leak-free Read-Only All of Us OMOP BigQuery Extractor")
    parser.add_argument("--verify-only", action="store_true", help="Run 00_verify_concepts.sql only")
    parser.add_argument("--dry-run", action="store_true", help="Estimate BigQuery scan costs without executing")
    parser.add_argument("--execute", action="store_true", help="Execute extraction and save Parquets inside AoU VM")
    parser.add_argument("--include-fitbit", action="store_true", help="Also extract 06_fitbit_autonomic.sql")
    args = parser.parse_args()

    cdr, project = get_env_config()
    client = bigquery.Client(project=project)

    if args.verify_only:
        run_verify(client, cdr)
    elif args.dry_run:
        run_extraction(client, cdr, dry_run=True, include_fitbit=args.include_fitbit)
    elif args.execute:
        run_extraction(client, cdr, dry_run=False, include_fitbit=args.include_fitbit)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
