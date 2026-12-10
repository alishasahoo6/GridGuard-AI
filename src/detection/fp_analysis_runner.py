"""False-Positive analysis executor and report generator for GridGuard AI."""

import json
import logging
from pathlib import Path
import sys

# Ensure project root in sys.path
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import pandas as pd

from config.settings import PROCESSED_DATA_DIR, REPORTS_DIR
from src.detection.evaluation import analyze_false_positives, generate_false_positive_report

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def run_false_positive_investigation(threshold: float = 0.50) -> dict:
    """Execute false positive forensic audit on test cohort and export markdown/json reports."""
    rankings_path = PROCESSED_DATA_DIR / "consumer_anomaly_rankings.csv"
    features_a_path = PROCESSED_DATA_DIR / "features_dataset_a.csv"

    if not rankings_path.exists() or not features_a_path.exists():
        raise FileNotFoundError(f"Missing required processed datasets: {rankings_path} or {features_a_path}")

    logger.info("Loading consumer rankings and feature profiles...")
    df_rankings = pd.read_csv(rankings_path, dtype={"consumer_id": str})
    df_features = pd.read_csv(features_a_path, dtype={"consumer_id": str})

    # Prepare inputs aligned by consumer_id
    df_features = df_features.set_index("consumer_id")
    df_rankings = df_rankings.set_index("consumer_id")

    common_ids = df_rankings.index.intersection(df_features.index)
    logger.info("Analyzing %d test-cohort consumers with ground-truth candidate labels...", len(common_ids))

    y_true = df_rankings.loc[common_ids, "candidate_label"]
    scores = df_rankings.loc[common_ids, "anomaly_score"]
    features_subset = df_features.loc[common_ids]

    # Run FP analysis
    fp_results = analyze_false_positives(
        y_true=y_true,
        scores=scores,
        features_df=features_subset,
        threshold=threshold,
    )

    # Export markdown and json
    out_md = REPORTS_DIR / "false_positive_analysis_report.md"
    out_json = PROCESSED_DATA_DIR / "false_positive_analysis.json"

    generate_false_positive_report(
        fp_analysis=fp_results,
        output_md_path=str(out_md),
        output_json_path=str(out_json),
    )

    logger.info("Generated False-Positive Analysis Report at %s", out_md)
    logger.info("Saved structured JSON metrics at %s", out_json)

    return fp_results


if __name__ == "__main__":
    run_false_positive_investigation()

