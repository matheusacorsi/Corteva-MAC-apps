"""Estrutura de casualização, critério J incremental e recozimento simulado (← src/core/optimize/allocate.ts).

A ordem das operações e dos sorteios segue a versão TS para que a mesma semente produza a mesma randomização.
"""

from __future__ import annotations

import math

from .fdlibm import exp as _exp_v8
from dataclasses import dataclass, replace
from typing import Optional

from .covariates import CovMatrix
from .rng import Rng


@dataclass
class Eligible:
    trt: int
    ok: list  # 1/0 por parcela


@dataclass
class AllocDesign:
    n: int
    nT: int
    groups: list  # parcelas permutáveis de cada grupo (DIC: 1 grupo; DBC: 1 por bloco)
    group_trts: list  # multiconjunto de tratamentos de cada grupo
    block: Optional[list]
    nB: int
    fixed: Optional[list] = None  # tratamento fixo por parcela (−1 = livre)
    eligible: Optional[Eligible] = None  # testemunha restrita a parcelas elegíveis


def with_fixed(d: AllocDesign, idx: list, trts: list) -> AllocDesign:
    fixed = [-1] * d.n
    for k, i in enumerate(idx):
        fixed[i] = trts[k]
    groups, group_trts = [], []
    for gi, g in enumerate(d.groups):
        free = [i for i in g if fixed[i] < 0]
        gt = list(d.group_trts[gi])
        for i in g:
            if fixed[i] >= 0:
                if fixed[i] not in gt:
                    raise ValueError("Tratamento fixo incompatível com o delineamento (repetições insuficientes).")
                gt.remove(fixed[i])  # remove a primeira ocorrência (= indexOf + splice)
        if free:
            groups.append(free)
            group_trts.append(gt)
    return replace(d, groups=groups, group_trts=group_trts, fixed=fixed)


def dic_design(n: int, rep_counts: list) -> AllocDesign:
    trts = []
    for t, r in enumerate(rep_counts):
        trts.extend([t] * r)
    if len(trts) != n:
        raise ValueError(f"Soma das repetições ({len(trts)}) ≠ nº de parcelas ({n}).")
    return AllocDesign(n, len(rep_counts), [list(range(n))], [trts], None, 0)


def rcbd_design(block: list, nB: int, nT: int) -> AllocDesign:
    n = len(block)
    groups = [[] for _ in range(nB)]
    for i in range(n):
        groups[block[i]].append(i)
    group_trts = []
    for b, g in enumerate(groups):
        if len(g) % nT != 0:
            raise ValueError(f"Bloco {b + 1} tem {len(g)} parcelas, não múltiplo do nº de tratamentos ({nT}).")
        c = len(g) // nT
        out = []
        for t in range(nT):
            out.extend([t] * c)
        group_trts.append(out)
    if len({len(g) for g in groups}) > 1:
        raise ValueError("Os blocos têm tamanhos diferentes; o DBC exige blocos completos e de mesmo tamanho.")
    return AllocDesign(n, nT, groups, group_trts, list(block), nB)


def random_allocation(d: AllocDesign, rng: Rng) -> list:
    trt = [0] * d.n
    if d.fixed is not None:
        for i in range(d.n):
            if d.fixed[i] >= 0:
                trt[i] = d.fixed[i]
    el = d.eligible
    for gi, g in enumerate(d.groups):
        if el is None:
            t = rng.shuffle(list(d.group_trts[gi]))
            for k in range(len(g)):
                trt[g[k]] = t[k]
            continue
        # Sorteio uniforme entre as alocações que respeitam a restrição da testemunha.
        rest = [x for x in d.group_trts[gi] if x != el.trt]
        need = len(d.group_trts[gi]) - len(rest)
        ok = rng.shuffle([i for i in g if el.ok[i]])
        if len(ok) < need:
            raise ValueError("Parcelas elegíveis insuficientes para a testemunha.")
        chosen = set(ok[:need])
        for i in chosen:
            trt[i] = el.trt
        others = [i for i in g if i not in chosen]
        sh = rng.shuffle(rest)
        for k, i in enumerate(others):
            trt[i] = sh[k]
    return trt


class BalanceState:
    """J = Σ_k w_k · SS_trt,k / SS_total,k (+ λ · pares vizinhos iguais / pares), com atualização O(K) por troca."""

    __slots__ = ("trt", "K", "nT", "r", "sums", "ss", "w", "sst", "z", "neighbors", "lam", "n_pairs", "same")

    def __init__(self, cm: CovMatrix, trt: list, nT: int, neighbors, lam: float, n_pairs: int):
        self.trt = list(trt)
        self.K = len(cm.z)
        self.nT = nT
        self.z = cm.z
        self.w = cm.weights
        self.sst = cm.sst
        self.neighbors = neighbors
        self.lam = lam
        self.n_pairs = n_pairs
        n = len(trt)
        r = [0.0] * nT
        for i in range(n):
            r[trt[i]] += 1
        self.r = r
        sums = [0.0] * (self.K * nT)
        ss = [0.0] * self.K
        for k in range(self.K):
            z = cm.z[k]
            G = 0.0
            base = k * nT
            for i in range(n):
                sums[base + trt[i]] += z[i]
                G += z[i]
            g2n = (G * G) / n
            s = 0.0
            for t in range(nT):
                if r[t]:
                    v = sums[base + t]
                    s += (v * v) / r[t]
            ss[k] = s - g2n
        self.sums = sums
        self.ss = ss
        same = 0
        if neighbors and lam > 0:
            for i in range(n):
                for j in neighbors[i]:
                    if j > i and trt[i] == trt[j]:
                        same += 1
        self.same = same

    def J(self) -> float:
        J = 0.0
        for k in range(self.K):
            J += (self.w[k] * self.ss[k]) / self.sst[k]
        if self.lam > 0 and self.n_pairs:
            J += (self.lam * self.same) / self.n_pairs
        return J

    def _same_delta(self, i: int, j: int) -> int:
        if not self.neighbors or self.lam <= 0:
            return 0
        trt = self.trt
        a, b = trt[i], trt[j]
        d = 0
        for m in self.neighbors[i]:
            if m == j:
                continue
            tm = trt[m]
            if tm == a:
                d -= 1
            if tm == b:
                d += 1
        for m in self.neighbors[j]:
            if m == i:
                continue
            tm = trt[m]
            if tm == b:
                d -= 1
            if tm == a:
                d += 1
        return d

    def j_after_swap(self, i: int, j: int) -> float:
        a, b = self.trt[i], self.trt[j]
        if a == b:
            return self.J()
        J = 0.0
        nT = self.nT
        sums, r, ss, w, sst, zs = self.sums, self.r, self.ss, self.w, self.sst, self.z
        ra, rb = r[a], r[b]
        for k in range(self.K):
            z = zs[k]
            d = z[j] - z[i]
            Sa = sums[k * nT + a]
            Sb = sums[k * nT + b]
            x = Sa + d
            y = Sb - d
            s2 = ss[k] + (x * x - Sa * Sa) / ra + (y * y - Sb * Sb) / rb
            J += (w[k] * s2) / sst[k]
        if self.lam > 0 and self.n_pairs:
            J += (self.lam * (self.same + self._same_delta(i, j))) / self.n_pairs
        return J

    def swap(self, i: int, j: int) -> None:
        a, b = self.trt[i], self.trt[j]
        if a == b:
            return
        self.same += self._same_delta(i, j)
        nT = self.nT
        sums, r, ss, zs = self.sums, self.r, self.ss, self.z
        for k in range(self.K):
            z = zs[k]
            d = z[j] - z[i]
            Sa = sums[k * nT + a]
            Sb = sums[k * nT + b]
            x = Sa + d
            y = Sb - d
            ss[k] += (x * x - Sa * Sa) / r[a] + (y * y - Sb * Sb) / r[b]
            sums[k * nT + a] = x
            sums[k * nT + b] = y
        self.trt[i] = b
        self.trt[j] = a


def optimize_one(d: AllocDesign, cm: CovMatrix, neighbors, n_pairs: int, lam: float, rng: Rng) -> tuple[list, float]:
    """Recozimento simulado por trocas dentro dos grupos, a partir de uma casualização aleatória."""
    st = BalanceState(cm, random_allocation(d, rng), d.nT, neighbors, lam, n_pairs)
    group_of = [0] * d.n
    for gi, g in enumerate(d.groups):
        for i in g:
            group_of[i] = gi
    free = [i for g in d.groups for i in g]
    el = d.eligible
    ok = el.ok if el else None
    check = el.trt if el else -1
    groups = d.groups
    trt = st.trt
    nfree = len(free)

    def pick_pair():
        for _ in range(20):
            i = free[rng.int(nfree)]
            g = groups[group_of[i]]
            j = g[rng.int(len(g))]
            ti, tj = trt[i], trt[j]
            if ti == tj:
                continue
            if ok is not None and ((ti == check and not ok[j]) or (tj == check and not ok[i])):
                continue
            return i, j
        return None

    J = st.J()
    avg = 0.0
    cnt = 0
    for _ in range(50):
        p = pick_pair()
        if not p:
            continue
        avg += abs(st.j_after_swap(p[0], p[1]) - J)
        cnt += 1
    if not cnt:
        return list(st.trt), J
    T0 = max(avg / cnt, 1e-12)
    iters = max(3000, 40 * d.n)
    cool = math.pow(1e-4, 1 / iters)
    T = T0
    best = J
    best_trt = list(st.trt)
    exp = _exp_v8  # mesmo exp do V8: decisões de aceite idênticas às da versão TS
    for _ in range(iters):
        p = pick_pair()
        if not p:
            break
        Jn = st.j_after_swap(p[0], p[1])
        if Jn <= J or rng.next() < exp((J - Jn) / T):
            st.swap(p[0], p[1])
            J = Jn
            if J < best - 1e-15:
                best = J
                best_trt = list(st.trt)
        T *= cool
    return best_trt, best


def permute_labels(trt: list, d: AllocDesign, rng: Rng) -> list:
    """Permuta rótulos entre tratamentos com o mesmo padrão de repetição (não altera J)."""
    if d.fixed is not None:
        return list(trt)
    sig: dict[str, list[int]] = {}
    for t in range(d.nT):
        if d.eligible is not None and t == d.eligible.trt:
            continue
        key = ",".join(str(sum(1 for x in gt if x == t)) for gt in d.group_trts)
        sig.setdefault(key, []).append(t)
    pi = list(range(d.nT))
    for ts in sig.values():
        sh = rng.shuffle(list(ts))
        for k, t in enumerate(ts):
            pi[t] = sh[k]
    return [pi[t] for t in trt]
