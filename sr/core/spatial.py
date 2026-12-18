"""Grade do campo, vizinhança e I de Moran (← src/core/spatial.ts)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Grid:
    neighbors: list  # vizinhos "torre" (±1 linha ou coluna)
    n_pairs: int
    rows: list
    cols: list
    cell: list  # [r][c] → índice da parcela (−1 = vazia)
    row_idx: list
    col_idx: list
    full: bool


def build_grid(plots) -> Grid | None:
    if not plots or any(p.row is None or p.col is None for p in plots):
        return None
    rows = sorted({p.row for p in plots})
    cols = sorted({p.col for p in plots})
    r_map = {r: i for i, r in enumerate(rows)}
    c_map = {c: i for i, c in enumerate(cols)}
    cell = [[-1] * len(cols) for _ in rows]
    row_idx = [0] * len(plots)
    col_idx = [0] * len(plots)
    for i, p in enumerate(plots):
        r, c = r_map[p.row], c_map[p.col]
        if cell[r][c] != -1:
            raise ValueError(f"Duas parcelas na mesma posição (linha {_fmt(p.row)}, coluna {_fmt(p.col)}).")
        cell[r][c] = i
        row_idx[i] = r
        col_idx[i] = c
    neighbors: list[list[int]] = [[] for _ in plots]
    n_pairs = 0
    for r in range(len(rows)):
        for c in range(len(cols)):
            i = cell[r][c]
            if i < 0:
                continue
            right = cell[r][c + 1] if c + 1 < len(cols) else -1
            down = cell[r + 1][c] if r + 1 < len(rows) else -1
            for j in (right, down):
                if j >= 0:
                    neighbors[i].append(j)
                    neighbors[j].append(i)
                    n_pairs += 1
    return Grid(neighbors, n_pairs, rows, cols, cell, row_idx, col_idx, len(plots) == len(rows) * len(cols))


def _fmt(x) -> str:
    return str(int(x)) if float(x).is_integer() else str(x)


def moran_i(x, neighbors) -> float:
    n = len(x)
    m = 0.0
    for v in x:
        m += v
    m /= n
    num = 0.0
    den = 0.0
    W = 0
    for i in range(n):
        di = x[i] - m
        den += di * di
        for j in neighbors[i]:
            num += di * (x[j] - m)
            W += 1
    if not W or not den > 0:
        return 0.0
    return (n / W) * (num / den)


def same_neighbor_pairs(trt, neighbors) -> int:
    c = 0
    for i, nb in enumerate(neighbors):
        for j in nb:
            if j > i and trt[i] == trt[j]:
                c += 1
    return c
