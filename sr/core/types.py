"""Tipos de dados (← src/core/types.ts, sem os campos específicos do ARM)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Optional

Transform = Literal["none", "log1p", "sqrt", "rank", "dual"]
DesignMode = Literal["DIC", "DBC_FIXED"]


@dataclass
class Plot:
    id: str
    row: Optional[float] = None
    col: Optional[float] = None
    block: Optional[str] = None
    trt: Optional[str] = None
    cov: dict = field(default_factory=dict)


@dataclass
class Dataset:
    plots: list
    covariate_names: list
    warnings: list = field(default_factory=list)


@dataclass
class CovariateSpec:
    name: str
    weight: float = 1.0
    transform: Transform = "none"


@dataclass
class CheckMinConfig:
    """Testemunha com infestação mínima (desativada por padrão)."""

    enabled: bool = False
    trt: str = "1"
    variable: str = ""
    min: float = 0.0


@dataclass
class RunConfig:
    mode: DesignMode = "DIC"
    covariates: list = field(default_factory=list)
    n_treatments: Optional[int] = None
    seed: int = 12345
    method: Literal["rerandomization", "optimized"] = "optimized"
    acceptance: float = 0.01
    criterion: Literal["weighted", "mahalanobis"] = "weighted"
    dispersion_weight: float = 0.25
    fix_first_block: bool = True
    n_reference: int = 10000
    n_candidates: int = 100
    pool_fraction: float = 0.2
    adjacency_weight: float = 0.0
    check_min: CheckMinConfig = field(default_factory=CheckMinConfig)


@dataclass
class CovariateMetrics:
    name: str
    weight: float
    trt_means: list
    F: float
    p: float
    r2_trt: float
    range: float
    cv_means: float
    max_smd: float
    transform: str
    levene_f: float
    levene_p: float
    sd_ratio: float
    r2_blocks: Optional[float] = None
    er: Optional[float] = None
    moran_resid: Optional[float] = None


@dataclass
class AllocationMetrics:
    J: float
    per_cov: list
    j_cov: float
    rel_error: float
    score: float
    same_neighbor_pairs: Optional[int] = None
    total_neighbor_pairs: Optional[int] = None
    percentile: Optional[float] = None


@dataclass
class ImprovementRow:
    key: str
    label: str
    better_is: str  # 'lower' | 'higher' | 'lowerAbs'
    original: Optional[float]
    typical: Optional[float]
    proposed: float
    improvement_pct: Optional[float]
    unit: str  # 'pct' | 'pp'
    covariate: Optional[str] = None


@dataclass
class CheckMinResult:
    trt: str
    variable: str
    min: float
    eligible: int
    n: int
    mean_check: float
    mean_others: float
    diff_sd: float
    fixed_conflict: Optional[str]


@dataclass
class Allocation:
    trt: list  # rótulos por parcela
    block: list  # rótulos de bloco por parcela (None no DIC)


@dataclass
class RunResult:
    mode: str
    treatments: list
    block_labels: list
    proposed: Allocation
    typical: Allocation
    original: Optional[Allocation]
    metrics: dict  # {'original': AllocationMetrics|None, 'typical': ..., 'proposed': ...}
    improvements: list
    reference: dict  # {'proposed': [J...], 'original': [J...]|None}
    recommendation: str
    warnings: list
    config: RunConfig
    fixed_plots: Optional[list]
    check_min: Optional[CheckMinResult]
    pool_size: int
    threshold: Optional[float]
    elapsed_ms: float


@dataclass
class Scenario:
    key: str
    label: str
    mode: str
    fix_first_block: bool
    result: Optional[RunResult]
    error: Optional[str]


@dataclass
class ScenarioSet:
    scenarios: list
    recommended: Optional[str]
    rationale: str
