"""Estatística básica, distribuição F, ANOVA e Levene (← src/core/stats.ts)."""

from __future__ import annotations

import math
from dataclasses import dataclass


def mean(x) -> float:
    s = 0.0
    for v in x:
        s += v
    return s / len(x) if len(x) else math.nan


def variance(x) -> float:
    """Variância amostral (n − 1)."""
    m = mean(x)
    s = 0.0
    for v in x:
        s += (v - m) * (v - m)
    return s / (len(x) - 1) if len(x) > 1 else math.nan


def quantile(sorted_x, q: float) -> float:
    if not len(sorted_x):
        return math.nan
    pos = (len(sorted_x) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    return sorted_x[lo] + (sorted_x[hi] - sorted_x[lo]) * (pos - lo)


def percentile_of(sample, v: float) -> float:
    """Percentil (0–100) de v na amostra: % de valores ≤ v."""
    c = 0
    for s in sample:
        if s <= v + 1e-12:
            c += 1
    return 100 * c / len(sample)


# ---------- distribuição F ----------

_LG = [
    0.99999999999980993,
    676.5203681218851,
    -1259.1392167224028,
    771.32342877765313,
    -176.61502916214059,
    12.507343278686905,
    -0.13857109526572012,
    9.9843695780195716e-6,
    1.5056327351493116e-7,
]


def _lgamma(x: float) -> float:
    g = 7
    if x < 0.5:
        return math.log(math.pi / math.sin(math.pi * x)) - _lgamma(1 - x)
    x -= 1
    a = _LG[0]
    t = x + g + 0.5
    for i in range(1, g + 2):
        a += _LG[i] / (x + i)
    return 0.5 * math.log(2 * math.pi) + (x + 0.5) * math.log(t) - t + math.log(a)


def _betacf(a: float, b: float, x: float) -> float:
    MAXIT, EPS, FPMIN = 300, 3e-16, 1e-300
    qab, qap, qam = a + b, a + 1, a - 1
    c = 1.0
    d = 1 - (qab * x) / qap
    if abs(d) < FPMIN:
        d = FPMIN
    d = 1 / d
    h = d
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = (m * (b - m) * x) / ((qam + m2) * (a + m2))
        d = 1 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1 / d
        h *= d * c
        aa = (-(a + m) * (qab + m) * x) / ((a + m2) * (qap + m2))
        d = 1 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1 / d
        de = d * c
        h *= de
        if abs(de - 1) < EPS:
            break
    return h


def beta_inc(a: float, b: float, x: float) -> float:
    """Beta incompleta regularizada I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    bt = math.exp(_lgamma(a + b) - _lgamma(a) - _lgamma(b) + a * math.log(x) + b * math.log(1 - x))
    if x < (a + 1) / (a + b + 2):
        return bt * _betacf(a, b, x) / a
    return 1 - bt * _betacf(b, a, 1 - x) / b


def f_pvalue(f: float, d1: float, d2: float) -> float:
    """P(F(d1, d2) > f)."""
    if not math.isfinite(f):
        return 0.0 if f > 0 else 1.0
    if f <= 0:
        return 1.0
    return beta_inc(d2 / 2, d1 / 2, d2 / (d2 + d1 * f))


# ---------- ANOVA ----------


@dataclass
class Anova:
    ss_total: float
    ss_trt: float
    ss_block: float
    ss_res: float
    df_trt: int
    df_block: int
    df_res: int
    F: float
    p: float
    ms_block: float
    ms_res: float
    trt_means: list
    er: float | None
    block_resid: list


def anova(y, trt, nT: int, block, nB: int) -> Anova:
    """y ~ tratamento (block None) ou y ~ bloco + tratamento (aditivo, balanceado)."""
    n = len(y)
    g = mean(y)
    ss_total = 0.0
    for v in y:
        ss_total += (v - g) * (v - g)
    t_sum = [0.0] * nT
    t_cnt = [0.0] * nT
    for i in range(n):
        t_sum[trt[i]] += y[i]
        t_cnt[trt[i]] += 1
    trt_means = [t_sum[t] / t_cnt[t] if t_cnt[t] else math.nan for t in range(nT)]
    ss_trt = 0.0
    for t in range(nT):
        if t_cnt[t]:
            ss_trt += t_cnt[t] * ((trt_means[t] - g) * (trt_means[t] - g))
    df_trt = nT - 1
    ss_block = 0.0
    df_block = 0
    block_resid = [0.0] * n
    if block is not None:
        b_sum = [0.0] * nB
        b_cnt = [0.0] * nB
        for i in range(n):
            b_sum[block[i]] += y[i]
            b_cnt[block[i]] += 1
        for b in range(nB):
            if b_cnt[b]:
                d = b_sum[b] / b_cnt[b] - g
                ss_block += b_cnt[b] * (d * d)
        df_block = nB - 1
        for i in range(n):
            block_resid[i] = y[i] - b_sum[block[i]] / b_cnt[block[i]]
    else:
        for i in range(n):
            block_resid[i] = y[i] - g
    ss_res = max(0.0, ss_total - ss_trt - ss_block)
    df_res = n - 1 - df_trt - df_block
    ms_res = ss_res / df_res if df_res > 0 else math.nan
    ms_trt = ss_trt / df_trt
    if ms_res > 0:
        F = ms_trt / ms_res
    else:
        F = math.inf if ms_trt > 0 else 0.0
    p = f_pvalue(F, df_trt, df_res)
    ms_block = ss_block / df_block if df_block > 0 else math.nan
    er = None
    if block is not None:
        b, t = nB, nT
        # Avaliação prévia = "ensaio em branco": o erro do DBC é a variação dentro dos blocos.
        ms_within = (ss_total - ss_block) / (b * (t - 1))
        er = ((b - 1) * ms_block + b * (t - 1) * ms_within) / ((b * t - 1) * ms_within) if ms_within > 0 else math.inf
    return Anova(ss_total, ss_trt, ss_block, ss_res, df_trt, df_block, df_res, F, p, ms_block, ms_res, trt_means, er, block_resid)


def levene(y, trt, nT: int, block, nB: int) -> tuple[float, float, float]:
    """Levene (Brown–Forsythe) após remover blocos; retorna (F, p, maior÷menor DP)."""
    n = len(y)
    a = list(y)
    if block is not None and nB > 1:
        s = [0.0] * nB
        c = [0.0] * nB
        for i in range(n):
            s[block[i]] += y[i]
            c[block[i]] += 1
        g = mean(y)
        a = [a[i] - s[block[i]] / c[block[i]] + g for i in range(n)]
    groups: list[list[float]] = [[] for _ in range(nT)]
    for i in range(n):
        groups[trt[i]].append(a[i])
    med = [quantile(sorted(gr), 0.5) if gr else 0.0 for gr in groups]
    u = [abs(a[i] - med[trt[i]]) for i in range(n)]
    r = anova(u, trt, nT, None, 0)
    sds = [math.sqrt(variance(gr)) for gr in groups if len(gr) > 1]
    lo, hi = min(sds), max(sds)
    sd_ratio = hi / lo if lo > 1e-12 else (math.inf if hi > 1e-12 else 1.0)
    return (r.F if math.isfinite(r.F) else 0.0, r.p if math.isfinite(r.p) else 1.0, sd_ratio)
