"""Matriz de covariáveis, escalas, dupla escala, dispersão e Mahalanobis (← src/core/covariates.ts)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

from .fdlibm import log1p as _log1p
from .fmt import fmt_num

TRANSFORM_LABEL = {
    "none": "nenhuma",
    "log1p": "log(x+1)",
    "sqrt": "√x",
    "rank": "postos",
    "dual": "original + log(x+1)",
}


def _finite(x) -> bool:
    return x is not None and isinstance(x, (int, float)) and math.isfinite(x)


def skewness(x: list) -> float:
    """Coeficiente de assimetria amostral (g1)."""
    n = len(x)
    if n < 3:
        return 0.0
    m = 0.0
    for v in x:
        m += v
    m /= n
    m2 = 0.0
    m3 = 0.0
    for v in x:
        d = v - m
        m2 += d * d
        m3 += d**3
    m2 /= n
    m3 /= n
    return m3 / m2**1.5 if m2 > 1e-12 else 0.0


def suggest_transform(values) -> str:
    """Não negativa, ≥ 8 valores e assimetria > 1 → 'dual' (original + log(x+1))."""
    x = [v for v in values if _finite(v)]
    if len(x) < 8 or any(v < 0 for v in x):
        return "none"
    return "dual" if skewness(x) > 1 else "none"


def _ranks(v: list) -> list:
    idx = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(idx):
        j = i
        while j + 1 < len(idx) and v[idx[j + 1]] == v[idx[i]]:
            j += 1
        for k in range(i, j + 1):
            r[idx[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def _apply_transform(v: list, tf: str, name: str, warnings: list) -> list:
    if tf in ("none", "dual"):
        return v
    if tf in ("log1p", "sqrt") and any(x < 0 for x in v):
        warnings.append(f'"{name}": {TRANSFORM_LABEL[tf]} exige valores ≥ 0; variável usada sem transformação.')
        return v
    if tf == "log1p":
        return [_log1p(x) for x in v]
    if tf == "sqrt":
        return [math.sqrt(x) for x in v]
    return _ranks(v)


@dataclass
class CovMatrix:
    names: list
    weights: list  # normalizados (soma 1)
    raw: list  # valores na escala usada (ausentes imputados pela média)
    z: list  # z-scores
    means: list
    sds: list
    sst: list  # = n − 1
    transforms: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


def build_cov_matrix(plots, specs) -> CovMatrix:
    warnings: list[str] = []
    n = len(plots)
    used = [s for s in specs if s.weight > 0]
    if not used:
        raise ValueError("Selecione ao menos uma covariável com peso > 0.")
    names, w, raw, z, means, sds, sst, transforms = [], [], [], [], [], [], [], []
    for s in used:
        vals = [p.cov.get(s.name) for p in plots]
        ok = [x for x in vals if _finite(x)]
        if len(ok) < 2:
            warnings.append(f'Covariável "{s.name}" ignorada: menos de 2 valores válidos.')
            continue
        sm = 0.0
        for x in ok:
            sm += x
        m = sm / len(ok)
        missing = sum(1 for x in vals if not _finite(x))
        v = [float(x) if _finite(x) else m for x in vals]
        if missing:
            warnings.append(f'Covariável "{s.name}": {missing} valor(es) ausente(s) imputado(s) pela média.')
        tr = s.transform or "none"
        vt = _apply_transform(v, tr, s.name, warnings)
        applied = "none" if vt is v else tr
        if tr == "dual":
            if any(x < 0 for x in v):
                warnings.append(f'"{s.name}": log(x+1) exige valores ≥ 0; variável balanceada só na escala original.')
            else:
                applied = "dual"
        v = list(vt)
        mt = 0.0
        for x in v:
            mt += x
        m2 = mt / n
        ss = 0.0
        for x in v:
            ss += (x - m2) * (x - m2)
        sd = math.sqrt(ss / (n - 1))
        if not sd > 0:
            warnings.append(f'Covariável "{s.name}" ignorada: sem variação entre parcelas.')
            continue
        zz = [(x - m2) / sd for x in v]
        ext = [(p.id, zz[i]) for i, p in enumerate(plots) if abs(zz[i]) > 3.5]
        if ext:
            lst = ", ".join(f"{pid} (z = {fmt_num(zv, 1)})" for pid, zv in ext[:6]) + ("…" if len(ext) > 6 else "")
            tf_txt = f" em {TRANSFORM_LABEL[applied]}" if applied not in ("none", "dual") else ""
            tip = '; se for reboleira, a escala "original + log(x+1)" reduz a influência dessas parcelas' if applied == "none" else ""
            warnings.append(f'"{s.name}"{tf_txt}: valor(es) extremo(s) nas parcelas {lst} — confira o dado{tip}.')
        names.append(s.name)
        transforms.append(applied)
        w.append(s.weight)
        raw.append(v)
        z.append(zz)
        means.append(m2)
        sds.append(sd)
        sst.append(n - 1)
    if not names:
        raise ValueError("Nenhuma covariável utilizável (todas ausentes ou constantes).")
    tw = 0.0
    for x in w:
        tw += x
    return CovMatrix(names, [x / tw for x in w], raw, z, means, sds, sst, transforms, warnings)


def _norm_weights(w: list) -> list:
    tw = 0.0
    for x in w:
        tw += x
    return [x / tw for x in w]


def with_dual_scale(crit: CovMatrix, base: CovMatrix) -> CovMatrix:
    """Escala 'dual': acrescenta log(x+1) ao critério e divide o peso da variável entre as duas escalas."""
    dual = [k for k, t in enumerate(base.transforms) if t == "dual"]
    if not dual:
        return crit
    n = len(base.z[0])
    z = list(crit.z)
    w = list(crit.weights)
    sst = list(crit.sst)
    names = list(crit.names)
    for k in dual:
        v = [_log1p(x) for x in base.raw[k]]
        m = 0.0
        for x in v:
            m += x
        m /= n
        ss = 0.0
        for x in v:
            ss += (x - m) * (x - m)
        if not ss > 1e-12:
            continue
        sd = math.sqrt(ss / (n - 1))
        half = base.weights[k] / 2
        if crit is base or crit.z[k] is base.z[k]:
            w[k] = half
        z.append([(x - m) / sd for x in v])
        w.append(half)
        sst.append(n - 1)
        names.append(f"{base.names[k]} [log(x+1)]")
    return replace(crit, names=names, z=z, weights=_norm_weights(w), sst=sst)


def with_dispersion(crit: CovMatrix, base: CovMatrix, fraction: float) -> CovMatrix:
    """Acrescenta z² de cada variável (peso = fração × peso da variável): equilibra a variância dentro dos tratamentos."""
    if not fraction > 0:
        return crit
    n = len(base.z[0])
    z = list(crit.z)
    w = list(crit.weights)
    sst = list(crit.sst)
    names = list(crit.names)
    for k, zk in enumerate(base.z):
        d = [x * x for x in zk]
        m = 0.0
        for x in d:
            m += x
        m /= n
        ss = 0.0
        for x in d:
            ss += (x - m) * (x - m)
        if not ss > 1e-12:
            continue
        sd = math.sqrt(ss / (n - 1))
        z.append([(x - m) / sd for x in d])
        w.append(fraction * base.weights[k])
        sst.append(n - 1)
        names.append(f"{base.names[k]} (dispersão)")
    return replace(crit, names=names, z=z, weights=_norm_weights(w), sst=sst)


def correlations(cm: CovMatrix) -> list:
    K = len(cm.z)
    n = len(cm.z[0])
    out = []
    for a in range(K):
        row = []
        for b in range(K):
            s = 0.0
            za, zb = cm.z[a], cm.z[b]
            for i in range(n):
                s += za[i] * zb[i]
            row.append(s / (n - 1))
        out.append(row)
    return out


def whiten(cm: CovMatrix) -> CovMatrix | None:
    """Mahalanobis: descorrelaciona (Cholesky) e dá pesos iguais. None se R for quase singular."""
    K = len(cm.z)
    n = len(cm.z[0])
    R = correlations(cm)
    L = [[0.0] * K for _ in range(K)]
    for i in range(K):
        for j in range(i + 1):
            s = R[i][j]
            for k in range(j):
                s -= L[i][k] * L[j][k]
            if i == j:
                if s < 1e-6:
                    return None
                L[i][i] = math.sqrt(s)
            else:
                L[i][j] = s / L[j][j]
    z: list[list[float]] = []
    for k in range(K):
        v = [0.0] * n
        for i in range(n):
            s = cm.z[k][i]
            for m in range(k):
                s -= L[k][m] * z[m][i]
            v[i] = s / L[k][k]
        z.append(v)
    return replace(cm, z=z, weights=[1 / K] * K, sst=[n - 1] * K)
