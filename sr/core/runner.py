"""Execução: proposta, métricas, cenários e recomendação (← src/core/runner.ts; sem formação de novos blocos)."""

from __future__ import annotations

import math
import re
import time

import numpy as np

from .allocate import AllocDesign, BalanceState, Eligible, dic_design, optimize_one, permute_labels, random_allocation, rcbd_design, with_fixed
from .covariates import build_cov_matrix, correlations, whiten, with_dispersion, with_dual_scale
from .fmt import fmt_num, fmt_val
from .metrics import compute_metrics, improvement_table
from .rng import Rng
from .spatial import build_grid
from .stats import percentile_of
from .types import Allocation, CheckMinResult, Dataset, RunConfig, RunResult, Scenario, ScenarioSet

MODE_LABEL = {"DIC": "DIC", "DBC_FIXED": "DBC – blocos atuais"}


def mode_label(mode: str, fix: bool = False) -> str:
    return MODE_LABEL[mode] + (" + bloco 100 fixo" if fix else "")


_NUM_RE = re.compile(r"(\d+)")


def _natural_key(s: str):
    return [(0, int(p), "") if p.isdigit() else (1, 0, p.lower()) for p in _NUM_RE.split(str(s)) if p != ""]


def natural_sorted(values) -> list:
    return sorted(values, key=_natural_key)


def _labels_of(values) -> list | None:
    if any(v is None or v == "" for v in values):
        return None
    return natural_sorted(set(values))


def _int_id(p) -> float:
    s = str(p.id).strip()
    return float(int(s)) if s.isdigit() else math.nan


def infer_n_treatments(plots) -> int | None:
    """Nº de tratamentos = nº de parcelas de um bloco (coluna de bloco ou numeração 100/200…)."""
    blocks = _labels_of([p.block for p in plots])
    if blocks:
        sizes = {sum(1 for p in plots if p.block == b) for b in blocks}
        if len(sizes) == 1:
            return next(iter(sizes))
    ids = [_int_id(p) for p in plots]
    if all(math.isfinite(x) for x in ids):
        base = 1000 if min(ids) >= 1000 else 100
        cnt: dict[int, int] = {}
        for x in ids:
            cnt[int(x // base)] = cnt.get(int(x // base), 0) + 1
        sizes = set(cnt.values())
        if len(cnt) >= 2 and len(sizes) == 1:
            return next(iter(sizes))
    return None


def find_first_block(plots, nT: int) -> list | None:
    """Parcelas do bloco 100 em ordem (101, 102… → T1, T2…)."""
    idx = list(range(len(plots)))
    ids = [_int_id(p) for p in plots]
    if all(math.isfinite(x) for x in ids):
        base = 1000 if min(ids) >= 1000 else 100
        first = sorted([i for i in idx if int(ids[i] // base) == 1], key=lambda i: ids[i])
        if len(first) == nT:
            return first
    blocks = _labels_of([p.block for p in plots])
    if blocks:
        first = sorted([i for i in idx if plots[i].block == blocks[0]], key=lambda i: _natural_key(plots[i].id))
        if len(first) == nT:
            return first
    return None


# ---------------- distribuição de referência ----------------


def _batch_J(cm, trts: np.ndarray, nT: int, neighbors, lam: float, n_pairs: int) -> np.ndarray:
    """J de um lote de alocações (R × n), com a mesma ordem de operações de BalanceState (resultados idênticos)."""
    R, n = trts.shape
    rows = np.arange(R)
    r = np.zeros(nT)
    for t in trts[0]:
        r[t] += 1  # o multiconjunto de tratamentos é o mesmo em todas as alocações do delineamento
    J = np.zeros(R)
    for k in range(len(cm.z)):
        z = cm.z[k]
        sums = np.zeros((R, nT))
        G = 0.0
        for i in range(n):
            sums[rows, trts[:, i]] += z[i]
            G += z[i]
        g2n = (G * G) / n
        s = np.zeros(R)
        for t in range(nT):
            if r[t]:
                v = sums[:, t]
                s = s + (v * v) / r[t]
        ss = s - g2n
        J = J + (cm.weights[k] * ss) / cm.sst[k]
    if lam > 0 and n_pairs and neighbors:
        same = np.zeros(R)
        for i in range(n):
            for j in neighbors[i]:
                if j > i:
                    same += trts[:, i] == trts[:, j]
        J = J + (lam * same) / n_pairs
    return J


class Reference:
    def __init__(self, J: list, states: list, design: AllocDesign):
        self.J = J
        self.states = states
        self.design = design


def reference_dist(d: AllocDesign, cm, grid, lam: float, n_ref: int, rng: Rng, progress=None) -> Reference:
    states = []
    trts = np.zeros((n_ref, d.n), dtype=np.int64)
    for k in range(n_ref):
        states.append(rng.state)
        trts[k] = random_allocation(d, rng)
        if progress and k % 500 == 0:
            progress(k / n_ref)
    J = _batch_J(cm, trts, d.nT, grid.neighbors if grid else None, lam, grid.n_pairs if grid else 0)
    order = sorted(range(n_ref), key=lambda i: J[i])  # estável, como Array.sort
    return Reference([float(J[i]) for i in order], [states[i] for i in order], d)


def _draw_at(ref: Reference, k: int) -> list:
    return random_allocation(ref.design, Rng.from_state(ref.states[k]))


# ---------------- execução ----------------


def run_randomizer(data: Dataset, config: RunConfig, on_progress=lambda phase, f: None) -> RunResult:
    t0 = time.time()
    plots = data.plots
    n = len(plots)
    if n < 4:
        raise ValueError("São necessárias ao menos 4 parcelas.")
    warnings = list(data.warnings or [])
    rng = Rng(config.seed)

    cm = build_cov_matrix(plots, config.covariates)
    warnings.extend(cm.warnings)
    if len(cm.z) > 1:
        Rm = correlations(cm)
        for a in range(len(Rm)):
            for b in range(a + 1, len(Rm)):
                if abs(Rm[a][b]) > 0.8:
                    tail = "." if config.criterion == "mahalanobis" else ": considere usar só uma, reduzir o peso de uma delas ou o critério de Mahalanobis."
                    warnings.append(f'"{cm.names[a]}" e "{cm.names[b]}" são muito correlacionadas (r = {fmt_num(Rm[a][b], 2)}){tail}')
    cm_crit = cm
    if config.criterion == "mahalanobis" and len(cm.z) > 1:
        w = whiten(cm)
        if w is not None:
            cm_crit = w
        else:
            warnings.append("Covariáveis linearmente dependentes: critério de Mahalanobis indisponível, usando a soma ponderada.")
    cm_crit = with_dual_scale(cm_crit, cm)
    cm_score = cm_crit
    cm_crit = with_dispersion(cm_crit, cm, config.dispersion_weight or 0)
    grid = build_grid(plots)
    if grid is None:
        warnings.append("Sem coordenadas de linha/coluna: métricas espaciais e penalidade de vizinhança desativadas.")
    lam = max(0.0, config.adjacency_weight) if grid else 0.0
    neighbors = grid.neighbors if grid else None
    n_pairs = grid.n_pairs if grid else 0

    # ---- tratamentos ----
    treatments = _labels_of([p.trt for p in plots])
    if not treatments and any(p.trt for p in plots):
        warnings.append("Tratamento original ausente em algumas parcelas: randomização original ignorada.")
    has_original = bool(treatments)
    if not treatments:
        nt = config.n_treatments or infer_n_treatments(plots) or 0
        if nt < 2:
            raise ValueError("Informe o nº de tratamentos (≥ 2) ou mapeie a coluna de tratamento original.")
        treatments = [str(i + 1) for i in range(nt)]
    nT = len(treatments)
    if nT > n / 2:
        raise ValueError(f"Nº de tratamentos ({nT}) incompatível com {n} parcelas (mínimo de 2 repetições).")
    t_idx = {t: i for i, t in enumerate(treatments)}
    orig_trt = [t_idx[p.trt] for p in plots] if has_original else None

    # ---- blocos originais ----
    orig_block_labels = _labels_of([p.block for p in plots])
    b_idx = {b: i for i, b in enumerate(orig_block_labels or [])}
    orig_block = [b_idx[p.block] for p in plots] if orig_block_labels else None

    # ---- bloco 100 fixo ----
    fixed_plots = None
    if config.fix_first_block:
        fixed_plots = find_first_block(plots, nT)
        if not fixed_plots:
            raise ValueError(
                f"Não foi possível identificar o bloco 100 com {nT} parcelas (numeração 101…{100 + nT} ou primeiro bloco da coluna de bloco)."
            )
        if config.mode == "DBC_FIXED" and orig_block and len({orig_block[i] for i in fixed_plots}) != 1:
            raise ValueError("As parcelas 101… não pertencem a um mesmo bloco original.")
    fixed_trts = list(range(len(fixed_plots))) if fixed_plots else []

    # ---- delineamento proposto ----
    block_labels: list = []
    if config.mode == "DIC":
        if orig_trt is not None:
            reps = [0] * nT
            for t in orig_trt:
                reps[t] += 1
        else:
            base = n // nT
            reps = [base + (1 if t < n % nT else 0) for t in range(nT)]
            if n % nT:
                warnings.append(f"{n} parcelas não dividem igualmente em {nT} tratamentos: repetições desiguais.")
        design = dic_design(n, reps)
    else:
        if not orig_block or not orig_block_labels:
            raise ValueError("DBC com blocos fixos exige a coluna de bloco/repetição mapeada para todas as parcelas.")
        design = rcbd_design(orig_block, len(orig_block_labels), nT)
        block_labels = orig_block_labels
    if fixed_plots:
        design = with_fixed(design, fixed_plots, fixed_trts)

    # ---- testemunha com infestação mínima ----
    chk = config.check_min if config.check_min and config.check_min.enabled else None
    check_idx = -1
    check_ok = None
    fixed_conflict = None
    if chk:
        check_idx = t_idx.get(str(chk.trt).strip(), -1)
        if check_idx < 0:
            raise ValueError(f'Testemunha: o tratamento "{chk.trt}" não existe (tratamentos: {", ".join(treatments)}).')
        if chk.variable not in data.covariate_names:
            raise ValueError(f'Testemunha: variável "{chk.variable}" não encontrada.')

        def _ok(p):
            x = p.cov.get(chk.variable)
            return 1 if x is not None and math.isfinite(x) and x >= chk.min else 0

        check_ok = [_ok(p) for p in plots]
        if fixed_plots and check_idx < len(fixed_plots):
            fi = fixed_plots[check_idx]
            if not check_ok[fi]:
                fixed_conflict = plots[fi].id
                xv = plots[fi].cov.get(chk.variable)
                warnings.append(
                    f"Testemunha: a parcela {plots[fi].id} (bloco 100 fixo, T{chk.trt}) tem {chk.variable} = {fmt_num(xv, 1) if xv is not None else '–'}, "
                    f"abaixo do mínimo {fmt_val(chk.min)}. Desmarque o bloco 100 fixo ou revise o limite."
                )
        short = []
        for gi, g in enumerate(design.groups):
            need = sum(1 for x in design.group_trts[gi] if x == check_idx)
            have = sum(1 for i in g if check_ok[i])
            if have < need:
                short.append(block_labels[design.block[g[0]]] if design.block else f"{have} de {need}")
        if short:
            if design.block:
                raise ValueError(f"Testemunha: blocos sem parcela com {chk.variable} ≥ {fmt_val(chk.min)}: {', '.join(short)}. Reduza o mínimo ou use o DIC.")
            raise ValueError(f"Testemunha: parcelas com {chk.variable} ≥ {fmt_val(chk.min)} insuficientes ({', '.join(short)}).")
        design.eligible = Eligible(check_idx, check_ok)

    # ---- delineamento da randomização original (referência) ----
    orig_design = None
    orig_eval_block = None
    if orig_trt is not None:
        if config.mode != "DIC" and orig_block and orig_block_labels:
            try:
                od = rcbd_design(orig_block, len(orig_block_labels), nT)
                ok = True
                for gi, g in enumerate(od.groups):
                    cnt = [0] * nT
                    for i in g:
                        cnt[orig_trt[i]] += 1
                    if any(c != len(od.group_trts[gi]) / nT for c in cnt):
                        ok = False
                        break
                if ok:
                    orig_design, orig_eval_block = od, orig_block
                else:
                    warnings.append("A randomização original não tem cada tratamento uma vez por bloco; avaliada como DIC.")
            except ValueError as e:
                warnings.append(f"Blocos originais inválidos ({e}); original avaliada como DIC.")
        if orig_design is None:
            reps = [0] * nT
            for t in orig_trt:
                reps[t] += 1
            orig_design = dic_design(n, reps)

    # ---- distribuições de referência ----
    on_progress("Distribuição de referência", 0.02)
    n_ref = max(100, round(config.n_reference))
    ref_prop = reference_dist(design, cm_crit, grid, lam, n_ref, rng, lambda f: on_progress("Distribuição de referência", 0.02 + 0.5 * f))
    ref_orig = reference_dist(orig_design, cm_crit, grid, lam, min(n_ref, 5000), rng) if orig_design else None

    # ---- escolha da proposta ----
    threshold = None
    if config.method == "rerandomization":
        pa = min(0.5, max(1 / n_ref, config.acceptance))
        pool_size = max(1, math.floor(pa * n_ref))
        threshold = ref_prop.J[pool_size - 1]
        prop_trt = _draw_at(ref_prop, rng.int(pool_size))
        if pool_size < 20:
            warnings.append(f"Apenas {pool_size} casualizações aceitas: aumente o nº de casualizações sorteadas ou a fração aceita.")
    else:
        cands = []
        for c in range(config.n_candidates):
            cands.append(optimize_one(design, cm_crit, neighbors, n_pairs, lam, rng))
            if c % 5 == 0:
                on_progress("Otimizando alocações", 0.55 + 0.4 * c / config.n_candidates)
        cands.sort(key=lambda x: x[1])
        pool_size = max(1, math.ceil(config.pool_fraction * len(cands)))
        prop_trt = permute_labels(cands[rng.int(pool_size)][0], design, rng)
    typ_trt = _draw_at(ref_prop, len(ref_prop.J) // 2)

    # ---- métricas ----
    on_progress("Calculando métricas", 0.96)
    m_prop = compute_metrics(prop_trt, nT, design.block, design.nB, cm, grid, lam, cm_crit, cm_score)
    m_prop.percentile = percentile_of(ref_prop.J, m_prop.J)
    m_typ = compute_metrics(typ_trt, nT, design.block, design.nB, cm, grid, lam, cm_crit, cm_score)
    m_typ.percentile = percentile_of(ref_prop.J, m_typ.J)
    m_orig = None
    if orig_trt is not None and orig_design is not None:
        m_orig = compute_metrics(orig_trt, nT, orig_eval_block, orig_design.nB if orig_eval_block else 0, cm, grid, lam, cm_crit, cm_score)
        m_orig.percentile = percentile_of(ref_orig.J, m_orig.J)
        for c in m_orig.per_cov:
            if c.p < 0.01:
                warnings.append(
                    f'"{c.name}" difere entre os tratamentos da randomização original (p = {c.p:.2g}). '
                    "Se foi medida após a aplicação, reflete efeito de tratamento e não deve ser usada como avaliação prévia."
                )

    er_prop = 0.0
    for c in m_prop.per_cov:
        er_prop += c.weight * (c.er if c.er is not None else math.nan)
    if design.block:
        if er_prop > 1.1:
            recommendation = f"Os blocos capturam bem a heterogeneidade da avaliação prévia (eficiência relativa ≈ {fmt_num(er_prop, 2)}): o DBC é recomendado."
        else:
            recommendation = (
                f"Os blocos capturam pouca heterogeneidade da avaliação prévia (eficiência relativa ≈ {fmt_num(er_prop, 2)}): "
                "um DIC balanceado seria igualmente adequado."
            )
    else:
        recommendation = "DIC balanceado pela avaliação prévia."
    if fixed_plots:
        recommendation += " O bloco 100 foi mantido sequencial (101 = T1, 102 = T2…), sem casualização nesse bloco."

    check_min = None
    if chk and check_ok is not None:
        vals = [p.cov.get(chk.variable) for p in plots]

        def _mean(f):
            s, c = 0.0, 0
            for i, x in enumerate(vals):
                if f(i) and x is not None and math.isfinite(x):
                    s += x
                    c += 1
            return s / c if c else math.nan

        allv = [x for x in vals if x is not None and math.isfinite(x)]
        mu = sum(allv) / len(allv)
        sd = math.sqrt(sum((b - mu) ** 2 for b in allv) / max(1, len(allv) - 1))
        mc = _mean(lambda i: prop_trt[i] == check_idx)
        mo = _mean(lambda i: prop_trt[i] != check_idx)
        check_min = CheckMinResult(chk.trt, chk.variable, chk.min, sum(check_ok), n, mc, mo, (mc - mo) / sd if sd > 0 else 0.0, fixed_conflict)
        recommendation += (
            f" Testemunha (T{chk.trt}) restrita a parcelas com {chk.variable} ≥ {fmt_val(chk.min)}: média prévia {fmt_num(mc, 1)} na testemunha "
            f"vs. {fmt_num(mo, 1)} nos demais tratamentos. Para eficácia, prefira Henderson-Tilton (corrige pela contagem prévia) a Abbott."
        )
        if abs(check_min.diff_sd) > 0.5:
            warnings.append(
                f"Testemunha: a restrição deixou a testemunha com infestação prévia {fmt_num(check_min.diff_sd, 2)} desvio-padrão acima dos demais "
                "tratamentos. Abbott tende a superestimar a eficácia nesse caso; use Henderson-Tilton e a contagem prévia como covariável, ou reduza o mínimo."
            )
    recommendation += " Na análise final, inclua a avaliação prévia como covariável (ANCOVA) e mantenha os blocos no modelo."

    def lbl(b, labels):
        return [labels[b[i]] if b is not None else None for i in range(n)]

    on_progress("Concluído", 1)
    return RunResult(
        mode=config.mode,
        treatments=treatments,
        block_labels=block_labels,
        proposed=Allocation([treatments[t] for t in prop_trt], lbl(design.block, block_labels)),
        typical=Allocation([treatments[t] for t in typ_trt], lbl(design.block, block_labels)),
        original=Allocation([treatments[t] for t in orig_trt], lbl(orig_block, orig_block_labels or [])) if orig_trt is not None else None,
        metrics={"original": m_orig, "typical": m_typ, "proposed": m_prop},
        improvements=improvement_table(m_orig, m_typ, m_prop),
        reference={"proposed": ref_prop.J, "original": ref_orig.J if ref_orig else None},
        recommendation=recommendation,
        warnings=warnings,
        config=config,
        fixed_plots=fixed_plots,
        check_min=check_min,
        pool_size=pool_size,
        threshold=threshold,
        elapsed_ms=(time.time() - t0) * 1000,
    )


def _er_of(r: RunResult) -> float:
    s = 0.0
    for c in r.metrics["proposed"].per_cov:
        s += c.weight * (c.er if c.er is not None else 1)
    return s


def run_scenarios(data: Dataset, base: RunConfig, on_progress=lambda phase, f: None) -> ScenarioSet:
    """Cenários viáveis: {DIC, DBC blocos atuais} × {bloco 100 livre, fixo}."""
    from dataclasses import replace

    combos = [(m, fix) for m in ("DIC", "DBC_FIXED") for fix in (False, True)]
    scenarios = []
    for k, (mode, fix) in enumerate(combos):
        key = f"{mode}{'+F' if fix else ''}"
        label = mode_label(mode, fix)
        try:
            res = run_randomizer(
                data,
                replace(base, mode=mode, fix_first_block=fix),
                lambda ph, f, k=k, label=label: on_progress(f"{label}: {ph}", (k + f) / len(combos)),
            )
            scenarios.append(Scenario(key, label, mode, fix, res, None))
        except ValueError as e:
            scenarios.append(Scenario(key, label, mode, fix, None, str(e)))
    on_progress("Concluído", 1)
    rec, why = _recommend(scenarios, base.fix_first_block)
    return ScenarioSet(scenarios, rec, why)


def _recommend(sc: list, prefer_fixed: bool) -> tuple:
    conflict = next((s.result.check_min.fixed_conflict for s in sc if s.fix_first_block and s.result and s.result.check_min and s.result.check_min.fixed_conflict), None)
    usable = [s for s in sc if s.result and not (s.fix_first_block and s.result.check_min and s.result.check_min.fixed_conflict)]
    ok = [s for s in usable if s.fix_first_block == prefer_fixed]
    pool = ok or usable or [s for s in sc if s.result]
    if not pool:
        return None, "Nenhum cenário pôde ser executado."
    fixed_b = next((s for s in pool if s.mode == "DBC_FIXED"), None)
    dic = next((s for s in pool if s.mode == "DIC"), None)

    def er(s):
        return _er_of(s.result) if s and s.result else 0.0

    max_er = max(er(fixed_b), 1)
    if max_er >= 1.1 and fixed_b:
        pick = fixed_b
        why = (
            f'Os blocos de "{pick.label}" capturam a heterogeneidade da área (eficiência relativa ≈ {fmt_num(er(pick), 2)} sobre o DIC), '
            "então o DBC deve reduzir o erro experimental."
        )
    else:
        pick = dic or pool[0]
        why = (
            f"Nenhum arranjo de blocos capturou heterogeneidade relevante (eficiência relativa máxima ≈ {fmt_num(max_er, 2)}); "
            "o DIC balanceado pela avaliação prévia preserva mais graus de liberdade do resíduo."
        )
    if prefer_fixed and conflict:
        why += f" O bloco 100 fixo não foi usado: a parcela {conflict}, que seria a testemunha, está abaixo do mínimo de infestação."
    elif not ok and prefer_fixed:
        why += " Não foi possível fixar o bloco 100; mostrado o cenário sem bloco fixo."
    return pick.key, why


__all__ = [
    "run_randomizer",
    "run_scenarios",
    "mode_label",
    "infer_n_treatments",
    "find_first_block",
    "natural_sorted",
]
