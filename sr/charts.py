"""Gráficos (matplotlib) usados na tela e no PDF — mesma paleta da versão Power Apps.

Proposta = azul (#257de0); Original/típica = laranja (#f47230); mapa = rampa azul sequencial.
"""

from __future__ import annotations

import io
import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from .core.fmt import fmt_num  # noqa: E402

BLUE = ["#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced", "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"]
SEQ = LinearSegmentedColormap.from_list("sr_blue", BLUE)
C_PROP = "#257de0"
C_BASE = "#f47230"
INK = "#1f1f1f"
INK2 = "#616161"
GRID = "#e0e0e0"

plt.rcParams.update(
    {
        "font.size": 9,
        "axes.edgecolor": "#bdbdbd",
        "axes.labelcolor": INK2,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.dpi": 110,
    }
)


def _finite(v):
    return v is not None and isinstance(v, (int, float)) and math.isfinite(v)


def fig_png(fig, dpi=160) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


# ---------------- mapa de campo ----------------


def field_layout(plots, blocks):
    """(linha, coluna) por parcela: coordenadas reais, ou blocos em faixas na ordem de numeração."""
    if all(p.row is not None and p.col is not None for p in plots):
        rows = sorted({p.row for p in plots})
        cols = sorted({p.col for p in plots})
        ri = {v: i for i, v in enumerate(rows)}
        ci = {v: i for i, v in enumerate(cols)}
        return [ri[p.row] for p in plots], [ci[p.col] for p in plots], True
    from .core.runner import _natural_key

    order = sorted(range(len(plots)), key=lambda i: _natural_key(plots[i].id))
    r = [0] * len(plots)
    c = [0] * len(plots)
    if blocks and all(b is not None for b in blocks):
        labels = sorted(set(blocks), key=_natural_key)
        pos = {b: 0 for b in labels}
        for i in order:
            r[i] = labels.index(blocks[i])
            c[i] = pos[blocks[i]]
            pos[blocks[i]] += 1
    else:
        w = max(1, math.ceil(math.sqrt(len(plots))))
        for k, i in enumerate(order):
            r[i], c[i] = divmod(k, w)
    return r, c, False


def field_map(ax, plots, values, trt, block, title, domain):
    rr, cc, real = field_layout(plots, block)
    nr, nc = max(rr) + 1, max(cc) + 1
    lo, hi = domain
    span = (hi - lo) or 1.0
    cell = {}
    for i in range(len(plots)):
        v = values[i]
        t = (v - lo) / span if _finite(v) else None
        color = SEQ(t) if t is not None else "#f5f5f5"
        ax.add_patch(plt.Rectangle((cc[i], rr[i]), 1, 1, facecolor=color, edgecolor="white", linewidth=1.2))
        ink = "white" if t is not None and t > 0.5 else "#0b0b0b"
        fs = 7 if nc <= 12 else 5.5
        ax.text(cc[i] + 0.5, rr[i] + 0.38, f"T{trt[i]}", ha="center", va="center", fontsize=fs + 1, fontweight="bold", color=ink)
        ax.text(cc[i] + 0.5, rr[i] + 0.72, plots[i].id, ha="center", va="center", fontsize=fs - 0.5, color=ink)
        cell[(rr[i], cc[i])] = i
    # limites de bloco (traço escuro onde o bloco muda)
    if block and any(b is not None for b in block):
        for (r, c), i in cell.items():
            for dr, dc, seg in ((0, 1, ((c + 1, c + 1), (r, r + 1))), (1, 0, ((c, c + 1), (r + 1, r + 1)))):
                k = cell.get((r + dr, c + dc))
                if k is not None and block[k] != block[i]:
                    ax.plot(*seg, color=INK, linewidth=2.2, solid_capstyle="butt")
    ax.set_xlim(0, nc)
    ax.set_ylim(nr, 0)
    ax.set_aspect("equal")
    ax.set_xticks([x + 0.5 for x in range(nc)])
    ax.set_yticks([y + 0.5 for y in range(nr)])
    if real:
        cols = sorted({p.col for p in plots})
        rows = sorted({p.row for p in plots})
        ax.set_xticklabels([fmt_num(x, 0) for x in cols], fontsize=7)
        ax.set_yticklabels([fmt_num(y, 0) for y in rows], fontsize=7)
    else:
        ax.set_xticklabels([])
        ax.set_yticklabels([])
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title(title, fontsize=10, color=INK, loc="left")


def field_maps_figure(plots, values, before, after, before_label, cov_name):
    rr, cc, _ = field_layout(plots, after.block)
    nr, nc = max(rr) + 1, max(cc) + 1
    w = max(3.0, min(7.2, 0.55 * nc + 0.6))
    h = 0.55 * nr + 0.6
    finite = [v for v in values if _finite(v)]
    domain = (min(finite), max(finite)) if finite else (0, 1)
    side = w * 2 + 0.8 <= 11
    fig, axes = plt.subplots(1 if side else 2, 2 if side else 1, figsize=((w * 2 + 0.8) if side else w, (h + 0.5) if side else (2 * h + 1.0)))
    field_map(axes[0], plots, values, before.trt, before.block, before_label, domain)
    field_map(axes[1], plots, values, after.trt, after.block, "Proposta", domain)
    sm = plt.cm.ScalarMappable(cmap=SEQ, norm=plt.Normalize(*domain))
    cb = fig.colorbar(sm, ax=list(axes), orientation="horizontal", fraction=0.04 if side else 0.025, pad=0.1 if side else 0.06, aspect=40)
    cb.set_label(f"{cov_name} (cor da célula)", fontsize=8)
    cb.outline.set_visible(False)
    return fig


# ---------------- médias por tratamento ----------------


def means_figure(treatments, before_means, after_means, before_label, grand_mean, sd):
    sd = sd or 1.0
    dev = lambda m: (m - grand_mean) / sd if _finite(m) else float("nan")  # noqa: E731
    x = list(range(len(treatments)))
    fig, ax = plt.subplots(figsize=(7.2, 2.6))
    ax.axhline(0, color=INK2, linewidth=0.8)
    if before_means is not None:
        b = [dev(m) for m in before_means]
        a = [dev(m) for m in after_means]
        for k in x:
            ax.plot([k, k], [b[k], a[k]], color=GRID, linewidth=2, zorder=1)
        ax.scatter(x, b, s=36, color=C_BASE, edgecolor="white", linewidth=1.5, zorder=2, label=before_label)
    ax.scatter(x, [dev(m) for m in after_means], s=40, color=C_PROP, edgecolor="white", linewidth=1.5, zorder=3, label="Proposta")
    ax.set_xticks(x)
    ax.set_xticklabels([f"T{t}" for t in treatments], fontsize=7 if len(x) > 14 else 8)
    ax.set_ylabel("desvio da média geral (DP)")
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.legend(frameon=False, loc="upper left", ncol=2, bbox_to_anchor=(0, 1.18), fontsize=8)
    return fig


# ---------------- distribuição de referência ----------------


def reference_figure(sample, markers):
    """Histograma de J nas casualizações de referência, com marcadores (rótulo, valor, cor)."""
    fig, ax = plt.subplots(figsize=(7.2, 2.5))
    vals = [v for v in sample if _finite(v)]
    if vals:
        hi = sorted(vals)[int(0.995 * (len(vals) - 1))]
        hi = max([hi] + [v for _, v, _ in markers if _finite(v)])
        ax.hist([min(v, hi) for v in vals], bins=40, color="#c7c7c7", edgecolor="white", linewidth=0.6)
    ymax = ax.get_ylim()[1]
    for k, (lab, v, color) in enumerate(sorted(markers, key=lambda m: m[1])):
        ax.axvline(v, color=color, linewidth=2)
        ax.text(v, ymax * (0.95 - 0.13 * k), f" {lab}: {fmt_num(v, 3)}", color=INK, fontsize=8, va="top")
    ax.set_xlabel("desequilíbrio J (menor = mais equilibrado)")
    ax.set_ylabel("casualizações")
    ax.set_xlim(left=0)
    return fig


# ---------------- ganhos ----------------


def improvement_figure(rows, base_label):
    data = [r for r in rows if r.improvement_pct is not None]
    if not data:
        return None
    fig, ax = plt.subplots(figsize=(7.2, 0.42 * len(data) + 0.6))
    y = list(range(len(data)))[::-1]
    v = [r.improvement_pct for r in data]
    ax.barh(y, v, color=[C_PROP if x >= 0 else C_BASE for x in v], height=0.55)
    ax.axvline(0, color=INK2, linewidth=0.8)
    for yy, x in zip(y, v):
        ax.text(x, yy, f" {'+' if x >= 0 else ''}{fmt_num(x, 1)}% ", va="center", ha="left" if x >= 0 else "right", fontsize=8, color=INK)
    ax.set_yticks(y)
    ax.set_yticklabels([r.label if len(r.label) < 60 else r.label[:57] + "…" for r in data], fontsize=8)
    ax.set_xlabel(f"melhoria da proposta frente à {base_label.lower()} (%)")
    lo, hi = min(0, *v), max(0, *v)
    pad = (hi - lo) * 0.18 or 5
    ax.set_xlim(lo - (pad if lo < 0 else 0), hi + pad)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    return fig


# ---------------- pontos por tratamento ----------------


def strip_figure(treatments, before_trt, after_trt, values, before_label, cov_name):
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.6), sharey=True)
    finite = [v for v in values if _finite(v)]
    gm = sum(finite) / len(finite) if finite else 0
    for ax, trt, lab, color in ((axes[0], before_trt, before_label, C_BASE), (axes[1], after_trt, "Proposta", C_PROP)):
        ax.axhline(gm, color=INK2, linewidth=0.8, linestyle="--")
        for k, t in enumerate(treatments):
            vs = [values[i] for i in range(len(values)) if trt[i] == t and _finite(values[i])]
            n = len(vs)
            xs = [k + (j - (n - 1) / 2) * min(0.12, 0.6 / max(1, n)) for j in range(n)]
            ax.scatter(xs, vs, s=14, color=color, alpha=0.85, edgecolor="white", linewidth=0.5)
            if vs:
                m = sum(vs) / n
                ax.plot([k - 0.3, k + 0.3], [m, m], color=INK, linewidth=1.6)
        ax.set_xticks(range(len(treatments)))
        ax.set_xticklabels([f"T{t}" for t in treatments], fontsize=6 if len(treatments) > 14 else 7)
        ax.set_title(lab, fontsize=9, loc="left", color=INK)
        ax.grid(axis="y", color=GRID, linewidth=0.6)
    axes[0].set_ylabel(cov_name)
    return fig
