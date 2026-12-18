"""Métricas de uma alocação, tabela de melhoria e escore 0–1 (← src/core/metrics.ts)."""

from __future__ import annotations

import math

from .allocate import BalanceState
from .spatial import moran_i, same_neighbor_pairs
from .stats import anova, levene
from .types import AllocationMetrics, CovariateMetrics, ImprovementRow


def compute_metrics(trt, nT, block, nB, cm, grid, lam, cm_crit=None, cm_score=None) -> AllocationMetrics:
    cm_crit = cm_crit or cm
    cm_score = cm_score or cm_crit
    per_cov = []
    for k, name in enumerate(cm.names):
        y = cm.raw[k]
        a = anova(y, trt, nT, block, nB)
        means = a.trt_means
        s = 0.0
        for x in means:
            s += x
        m_mean = s / nT
        s2 = 0.0
        for x in means:
            s2 += (x - m_mean) * (x - m_mean)
        m_sd = math.sqrt(s2 / max(1, nT - 1))
        lo, hi = min(means), max(means)
        lf, lp, sdr = levene(y, trt, nT, block, nB)
        m = CovariateMetrics(
            name=name,
            weight=cm.weights[k],
            trt_means=means,
            F=a.F,
            p=a.p,
            r2_trt=a.ss_trt / a.ss_total,
            range=hi - lo,
            cv_means=(100 * m_sd) / abs(m_mean) if abs(m_mean) > 1e-12 else math.nan,
            max_smd=(hi - lo) / cm.sds[k],
            transform=cm.transforms[k] if cm.transforms else "none",
            levene_f=lf,
            levene_p=lp,
            sd_ratio=sdr,
        )
        if block is not None:
            m.r2_blocks = a.ss_block / a.ss_total
            m.er = a.er
        if grid is not None:
            m.moran_resid = moran_i(a.block_resid, grid.neighbors)
        per_cov.append(m)
    # Escore: sob sorteio simples E[SQ_trat/SQ_total] = (t−1)/(n−1); R = jCov / esse valor (1 = típico, 0 = perfeito).
    j_cov = BalanceState(cm_score, trt, nT, None, 0, 0).J()
    rel = j_cov / ((nT - 1) / (len(trt) - 1))
    out = AllocationMetrics(
        J=BalanceState(cm_crit, trt, nT, grid.neighbors if grid else None, lam, grid.n_pairs if grid else 0).J(),
        per_cov=per_cov,
        j_cov=j_cov,
        rel_error=rel,
        score=max(0.0, 1 - rel),
    )
    if grid is not None:
        out.same_neighbor_pairs = same_neighbor_pairs(trt, grid.neighbors)
        out.total_neighbor_pairs = grid.n_pairs
    return out


def _pct(base, prop, better):
    if base is None or not math.isfinite(base) or not math.isfinite(prop):
        return None
    if better == "lowerAbs":
        b = abs(base)
        return 100 * (b - abs(prop)) / b if b > 1e-12 else None
    if abs(base) < 1e-12:
        return None
    return 100 * (base - prop) / abs(base) if better == "lower" else 100 * (prop - base) / abs(base)


def _wavg(m: AllocationMetrics, f):
    s = 0.0
    w = 0.0
    for c in m.per_cov:
        v = f(c)
        if v is None or not math.isfinite(v):
            continue
        s += c.weight * v
        w += c.weight
    return s / w if w else None


def improvement_table(original, typical, proposed) -> list:
    rows: list[ImprovementRow] = []

    def add(key, label, better, get, covariate=None, no_pct=False, pp=False):
        p = get(proposed)
        if p is None:
            return
        o = get(original) if original else None
        t = get(typical)
        base = o if original else t
        if no_pct:
            imp = None
        elif pp:
            imp = None if base is None else 100 * (p - base)
        else:
            imp = _pct(base, p, better)
        rows.append(ImprovementRow(key, label, better, o, t, p, imp, "pp" if pp else "pct", covariate))

    add("score", "Escore de randomização (0–1; 1 = melhor)", "higher", lambda m: m.score, pp=True)
    add("relErr", "Erro relativo a um sorteio simples típico (R)", "lower", lambda m: m.rel_error)
    add("J", "Desbalanço combinado entre tratamentos (J)", "lower", lambda m: m.J)
    add("pct", "Percentil na distribuição de casualizações aleatórias", "lower", lambda m: m.percentile, no_pct=True)
    add("F", "F médio ponderado da covariável entre tratamentos", "lower", lambda m: _wavg(m, lambda c: c.F))
    add("smd", "Maior diferença padronizada entre tratamentos (DP)", "lower", lambda m: max(c.max_smd for c in m.per_cov))
    add("r2b", "Variação capturada pelos blocos (R², média ponderada)", "higher", lambda m: _wavg(m, lambda c: c.r2_blocks), pp=True)
    add("er", "Eficiência relativa DBC vs DIC (média ponderada)", "higher", lambda m: _wavg(m, lambda c: c.er))
    blocked = any(c.r2_blocks is not None for c in proposed.per_cov)
    if blocked:
        add(
            "moran",
            "Autocorrelação espacial residual (|I de Moran|)",
            "lowerAbs",
            lambda m: _wavg(m, lambda c: None if c.moran_resid is None else abs(c.moran_resid)),
        )
    add("levene", "Diferença de dispersão entre tratamentos (F de Levene, média ponderada)", "lower", lambda m: _wavg(m, lambda c: c.levene_f))
    add("same", "Pares vizinhos com o mesmo tratamento", "lower", lambda m: m.same_neighbor_pairs)

    for k, pc in enumerate(proposed.per_cov):
        name = pc.name

        def c(m, k=k):
            return m.per_cov[k]

        add(f"F:{name}", "F (tratamentos)", "lower", lambda m: c(m).F, covariate=name)
        add(f"p:{name}", "Valor-p (maior = mais balanceado)", "higher", lambda m: c(m).p, covariate=name, no_pct=True)
        add(f"range:{name}", "Amplitude das médias de tratamentos", "lower", lambda m: c(m).range, covariate=name)
        add(f"cv:{name}", "CV das médias de tratamentos (%)", "lower", lambda m: c(m).cv_means, covariate=name)
        add(f"smd:{name}", "Maior diferença padronizada (DP)", "lower", lambda m: c(m).max_smd, covariate=name)
        add(f"lev:{name}", "F de Levene (dispersão entre tratamentos)", "lower", lambda m: c(m).levene_f, covariate=name)
        add(f"levp:{name}", "Valor-p de Levene (maior = variâncias mais homogêneas)", "higher", lambda m: c(m).levene_p, covariate=name, no_pct=True)
        add(
            f"sdr:{name}",
            "Maior ÷ menor desvio-padrão dentro dos tratamentos",
            "lower",
            lambda m: c(m).sd_ratio if math.isfinite(c(m).sd_ratio) else None,
            covariate=name,
        )
        add(f"r2b:{name}", "R² dos blocos", "higher", lambda m: c(m).r2_blocks, covariate=name, pp=True)
        add(f"er:{name}", "Eficiência relativa DBC vs DIC", "higher", lambda m: c(m).er, covariate=name)
        if blocked:
            add(f"moran:{name}", "I de Moran residual", "lowerAbs", lambda m: c(m).moran_resid, covariate=name)
    return rows


SCORE_BANDS = [
    (0.9, "Excelente", "tratamentos praticamente idênticos na avaliação prévia"),
    (0.75, "Muito boa", "desbalanço residual pequeno"),
    (0.5, "Boa", "metade ou mais do desbalanço de um sorteio simples foi eliminado"),
    (0.25, "Regular", "pouco melhor que um sorteio simples"),
    (0.0, "Fraca", "equivalente ou pior que um sorteio simples típico"),
]


def score_band(s: float) -> tuple:
    for b in SCORE_BANDS:
        if s >= b[0]:
            return b
    return SCORE_BANDS[-1]
