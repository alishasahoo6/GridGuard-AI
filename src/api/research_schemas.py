"""Public contracts for the frozen Phase 7 research archive."""
from typing import Literal

from pydantic import BaseModel, Field


FinalTrack = Literal[
    "confirmation_365", "confirmation_1035", "historical_365", "historical_1035", "external_365"
]
Track = Literal["development_365", "development_1035", FinalTrack]
Scenario = Literal["clean", "recent7", "recent30", "recent60", "recent90", "early90"]
Model = Literal["rocket", "clean", "robust"]
Scope = Literal["12", "02", "01"]
Days = Literal[365, 1035]


class ResearchError(BaseModel):
    detail: str


class ResearchResponse(BaseModel):
    schema_version: Literal["7.9.v1"] = "7.9.v1"
    research_only: Literal[True] = True
    deployment_ready: Literal[False] = False
    automatic_enforcement: Literal[False] = False
    label_type: Literal["retrospective_proxy"] = "retrospective_proxy"
    disclosure: str = (
        "Offline research only. FLAG and CHK_STATE are undated retrospective proxies. "
        "A score, flag or rank is NOT confirmed theft and cannot authorize enforcement."
    )
    protocol_id: str
    artifacts: dict[str, str] = Field(description="Verified inputs for this response, by relative path and SHA-256.")


class Panel(BaseModel):
    track: Track
    history_days: Days
    stage: Literal["development", "final"]
    source: Literal["SGCC", "External B"]
    proxy: Literal["FLAG", "CHK_STATE"]
    scenarios: list[Scenario]


class Coverage(BaseModel):
    source_rows: int
    valid_ids: int
    year_eligible: int
    history_eligible: int
    linked_excluded: int
    retained: int
    fraction: float = Field(description="Retained fraction of original source rows.")
    development_links: int | None
    confirmation_historical_links: int | None
    components: int
    roster_sha256: str


class PanelSummary(Panel):
    scored: int
    positives: int
    prevalence: float
    decision: Literal["development only", "criteria unmet", "descriptive only"]
    coverage: Coverage | None


class Overview(ResearchResponse):
    phase_7_8_accepted: Literal[True] = True
    optimization_cycle: Literal["closed"] = "closed"
    panels: list[PanelSummary]
    limitations: list[str]


class FrozenFit(BaseModel):
    model: Model
    role: Literal["reference", "comparator"]
    phase: Literal["7.3A", "7.3B"]
    history_days: Days
    training_folds: Scope
    training_rows: int
    high_load_p90: float
    threshold: float
    calibration: Literal["identity"] = "identity"
    rocket_weight: float
    tree_sha256: str
    cnn_arm: Literal["clean", "stats", "augmented"] | None
    cnn_weight: float
    cnn_sha256: str | None
    cnn_epochs: int | None


class Models(ResearchResponse):
    models: dict[Model, str]
    fits: list[FrozenFit]
    decision_rule: str = "score >= the stored threshold for the assigned training folds"
    python: str
    packages: dict[str, str]
    summary_features: list[str]
    tree_params: dict[str, int | float]
    verified_input_count: int
    evaluation_sha256: dict[str, str] = Field(
        description="Expected artifact hashes from the Phase 7.8 verification record."
    )


class PanelResponse(ResearchResponse):
    panel: Panel


class ScenarioResponse(PanelResponse):
    scenario: Scenario = Field(description="clean means intact. All other scenarios simulate missing readings.")


class Confusion(BaseModel):
    n: int
    positives: int
    true_positives: int
    false_positives: int
    false_negatives: int
    true_negatives: int
    precision: float | None
    recall: float | None
    f1: float | None
    false_positive_rate: float | None


class Performance(Confusion):
    ap: float = Field(description="Average precision against proxy labels.")
    roc: float = Field(description="ROC-AUC against proxy labels.")
    p50: float
    p100: float
    p500: float
    fp20: int
    fp35: int
    fp50: int


class Metric(Performance):
    model: Model
    alerts: int


class Interval(BaseModel):
    model: str
    reference: str = Field(description="absolute or the reference subtracted from this estimate.")
    metric: str
    estimate: float
    low: float
    high: float
    valid_draws: int


class Metrics(ScenarioResponse):
    items: list[Metric]
    intervals: list[Interval]
    uncertainty: str = "Paired 95% component bootstrap intervals conditional on the saved fits and cohort."


class Budget(BaseModel):
    model: Model
    inspections: int
    positives_found: int
    other_flags: int
    precision: float
    recall: float
    lift: float


class Budgets(ScenarioResponse):
    items: list[Budget]
    interpretation: str = "Illustrative ranked prefixes using known proxies. No inspection list or policy change."


class Gap(BaseModel):
    model: Model
    scenario: Scenario
    mean_removed: float
    unchanged: int | None
    mean_observed: float | None
    ap: float
    ap_change: float
    p100: float
    p500: float
    fp: int
    fp_change: int
    fn: int
    fp35: int
    alerts: int
    alert_change: int


class Robustness(PanelResponse):
    items: list[Gap]
    interpretation: str = "Simulated deletions from intact histories. Changes use the same model and frozen cutoffs."


class Subgroup(Confusion):
    model: Model
    subgroup: str
    negatives: int


class Subgroups(ScenarioResponse):
    items: list[Subgroup]
    interpretation: str = "Overlapping slices of the original terminal year. Errors refer to proxy flags."


class MatchedMetric(Performance):
    model: str
    original_test: str
    archived_n: int
    matched_n: int
    components: int
    matched_id_sha256: str
    cutoff: float | Literal["scope-specific"]


class MatchedInterval(Interval):
    original_test: str
    matched_n: int


class Comparisons(PanelResponse):
    items: list[MatchedMetric]
    intervals: list[MatchedInterval]
    interpretation: str = (
        "Intact histories on intersections with original archived tests. "
        "Historical intersections overlap. Never sum their counts."
    )


class Criterion(BaseModel):
    track: Literal["confirmation_365", "confirmation_1035"]
    criterion: str
    measure: str
    actual: float
    comparison: Literal[">", ">=", "<="]
    limit: float
    passed: bool
    panel_status: Literal["criteria unmet"]


class Feasibility(BaseModel):
    track: Literal["confirmation_1035"] = "confirmation_1035"
    criterion: Literal["long_targets/p500"] = "long_targets/p500"
    inspections: int
    proxy_positives: int
    required_positives: int
    ceiling: float
    target: float
    observed: float
    feasible: bool
    passed: bool
    explanation: str


class Acceptance(ResearchResponse):
    checks: list[Criterion]
    p500_feasibility: Feasibility
    limitations: list[str]


class SavedScore(BaseModel):
    fit: FrozenFit
    score: float = Field(ge=0, le=1, description="Archived proxy risk score.")
    saved_flag: bool = Field(description="Archived research threshold result only.")
    score_key: str


class Predictions(ScenarioResponse):
    consumer_id: str
    readings_removed: int
    items: list[SavedScore]
