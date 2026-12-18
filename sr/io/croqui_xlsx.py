"""Excel do croqui: mapa de campo da randomização proposta (e original), lista, métricas e configuração."""

from __future__ import annotations

import io
import math
from datetime import datetime

from ..core.covariates import TRANSFORM_LABEL
from ..core.fmt import fmt_num
from ..core.runner import mode_label, natural_sorted

# Cores de preenchimento por tratamento (claras, texto escuro legível); repetem após 12, o rótulo T identifica.
TRT_FILLS = [
    "#CFE2F3", "#FCE5CD", "#D9EAD3", "#F4CCCC", "#D9D2E9", "#FFF2CC",
    "#D0E0E3", "#EAD1DC", "#E6E6E6", "#C9DAF8", "#B6D7A8", "#F9CB9C",
]


def trt_fill(trts: list, t: str) -> str:
    return TRT_FILLS[trts.index(t) % len(TRT_FILLS)] if t in trts else "#FFFFFF"


def _num(v):
    return v if isinstance(v, (int, float)) and math.isfinite(v) else None


def config_rows(r, label: str, file_name: str | None) -> list:
    c = r.config
    yes = lambda b: "Sim" if b else "Não"  # noqa: E731
    rows = [
        ["Arquivo", file_name or "–"],
        ["Gerado em", datetime.now().strftime("%d/%m/%Y %H:%M")],
        ["Cenário", label],
        ["Delineamento", "DBC – blocos atuais" if r.mode == "DBC_FIXED" else "DIC"],
        ["Método", "Otimização + sorteio" if c.method == "optimized" else "Re-randomização (Morgan & Rubin)"],
        ["Semente", c.seed],
        ["Casualizações de referência", c.n_reference],
    ]
    if c.method == "optimized":
        rows += [["Alocações otimizadas candidatas", c.n_candidates], ["Sorteada entre as melhores (%)", round(c.pool_fraction * 100)]]
    else:
        rows += [["Fração aceita (p_a)", c.acceptance]]
    rows += [
        ["Critério", "Mahalanobis" if c.criterion == "mahalanobis" else "Soma ponderada"],
        ["Peso da dispersão", c.dispersion_weight],
        ["Peso da vizinhança (λ)", c.adjacency_weight],
        ["Bloco 100 fixo (101 = T1…)", yes(c.fix_first_block)],
        ["Variáveis (peso, escala)", "; ".join(f"{s.name} ({fmt_num(s.weight, 2)}, {TRANSFORM_LABEL.get(s.transform, s.transform)})" for s in c.covariates if s.weight > 0)],
    ]
    cm = r.check_min
    rows.append(
        [
            "Testemunha com infestação mínima",
            f"T{cm.trt}: {cm.variable} ≥ {cm.min:g} ({cm.eligible} de {cm.n} parcelas elegíveis); média prévia {fmt_num(cm.mean_check, 1)} vs. {fmt_num(cm.mean_others, 1)} nos demais"
            if cm
            else "Não",
        ]
    )
    return rows


def _grid_sheet(wb, ws, title: str, dataset, trt: list, block: list, treatments: list, cache: dict):
    """Grade linha × coluna; célula = nº da parcela + tratamento; borda grossa entre blocos."""
    plots = dataset.plots
    rows = sorted({p.row for p in plots})
    cols = sorted({p.col for p in plots})
    pos = {(p.row, p.col): i for i, p in enumerate(plots)}
    head = wb.add_format({"bold": True, "align": "center", "valign": "vcenter", "bg_color": "#F2F2F2", "border": 1})
    ws.write(0, 0, title, wb.add_format({"bold": True, "font_size": 13}))
    ws.write(1, 0, "Linha 1 no topo; cada célula: nº da parcela e tratamento. Borda grossa = limite de bloco.", wb.add_format({"italic": True, "font_color": "#555555"}))
    r0, c0 = 3, 1
    ws.write(r0 - 1, 0, "Linha \\ Coluna", head)
    for j, c in enumerate(cols):
        ws.write(r0 - 1, c0 + j, _fmt_coord(c), head)
        ws.set_column(c0 + j, c0 + j, 9)
    ws.set_column(0, 0, 14)

    def blk(i):
        return block[i] if block else None

    for a, r in enumerate(rows):
        ws.write(r0 + a, 0, _fmt_coord(r), head)
        ws.set_row(r0 + a, 34)
        for j, c in enumerate(cols):
            i = pos.get((r, c))
            if i is None:
                ws.write_blank(r0 + a, c0 + j, None, _fmt(wb, cache, "#FFFFFF", 1, 1, 1, 1))
                continue
            b = blk(i)

            def edge(rr, cc):
                k = pos.get((rr, cc))
                return 2 if (k is None or blk(k) != b) and block else 1

            up = edge(rows[a - 1], c) if a > 0 else 2
            down = edge(rows[a + 1], c) if a + 1 < len(rows) else 2
            left = edge(r, cols[j - 1]) if j > 0 else 2
            right = edge(r, cols[j + 1]) if j + 1 < len(cols) else 2
            f = _fmt(wb, cache, trt_fill(treatments, trt[i]), up, down, left, right)
            ws.write(r0 + a, c0 + j, f"{plots[i].id}\nT{trt[i]}", f)
    # legenda
    lc = c0 + len(cols) + 1
    ws.write(r0 - 1, lc, "Tratamento", head)
    ws.set_column(lc, lc, 12)
    for k, t in enumerate(treatments):
        ws.write(r0 + k, lc, f"T{t}", _fmt(wb, cache, trt_fill(treatments, t), 1, 1, 1, 1))
    return r0 + max(len(rows), len(treatments)) + 1


def _list_sheet(wb, ws, title: str, dataset, trt: list, block: list, treatments: list, cache: dict):
    """Sem coordenadas: croqui em lista, uma linha por bloco (ou faixas de 10 parcelas no DIC)."""
    plots = dataset.plots
    ws.write(0, 0, title, wb.add_format({"bold": True, "font_size": 13}))
    ws.write(1, 0, "Sem linha/coluna no arquivo: parcelas em ordem de numeração, por bloco.", wb.add_format({"italic": True, "font_color": "#555555"}))
    head = wb.add_format({"bold": True, "bg_color": "#F2F2F2", "border": 1})
    order = sorted(range(len(plots)), key=lambda i: _nat(plots[i].id))
    groups: dict = {}
    if block and all(b is not None for b in block):
        for i in order:
            groups.setdefault(block[i], []).append(i)
        keys = natural_sorted(groups.keys())
    else:
        keys = []
        for k in range(0, len(order), 10):
            name = f"{k + 1}–{min(k + 10, len(order))}"
            groups[name] = order[k : k + 10]
            keys.append(name)
    ws.set_column(0, 0, 12)
    for a, key in enumerate(keys):
        ws.write(3 + a, 0, f"Bloco {key}" if block else key, head)
        ws.set_row(3 + a, 34)
        for j, i in enumerate(groups[key]):
            ws.set_column(1 + j, 1 + j, 9)
            ws.write(3 + a, 1 + j, f"{plots[i].id}\nT{trt[i]}", _fmt(wb, cache, trt_fill(treatments, trt[i]), 1, 1, 1, 1))


def _nat(s):
    from ..core.runner import _natural_key

    return _natural_key(s)


def _fmt_coord(x):
    return int(x) if float(x).is_integer() else x


def _fmt(wb, cache, color, up, down, left, right):
    key = (color, up, down, left, right)
    if key not in cache:
        cache[key] = wb.add_format(
            {"bg_color": color, "text_wrap": True, "align": "center", "valign": "vcenter", "top": up, "bottom": down, "left": left, "right": right, "font_size": 10}
        )
    return cache[key]


def croqui_xlsx(dataset, r, label: str, file_name: str | None = None) -> bytes:
    import xlsxwriter

    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"in_memory": True})
    cache: dict = {}
    has_grid = all(p.row is not None and p.col is not None for p in dataset.plots)
    treatments = list(r.treatments)
    sheets = [("Croqui proposto", f"Croqui proposto — {label}", r.proposed.trt, r.proposed.block)]
    if r.original:
        sheets.append(("Croqui original", "Croqui original (randomização atual)", r.original.trt, r.original.block))
    for name, title, trt, block in sheets:
        ws = wb.add_worksheet(name)
        blk = block if any(b is not None for b in block) else None
        if has_grid:
            _grid_sheet(wb, ws, title, dataset, trt, blk, treatments, cache)
        else:
            _list_sheet(wb, ws, title, dataset, trt, blk, treatments, cache)

    # lista da randomização
    ws = wb.add_worksheet("Randomização")
    head = wb.add_format({"bold": True, "bg_color": "#DCE6F2", "border": 1})
    cols = ["Parcela", "Linha", "Coluna", "Bloco (proposto)", "Tratamento (proposto)"]
    if r.original:
        cols += ["Bloco original", "Tratamento original"]
    cols += list(dataset.covariate_names)
    for j, h in enumerate(cols):
        ws.write(0, j, h, head)
        ws.set_column(j, j, max(10, len(h) + 2))
    bold = wb.add_format({"bold": True})
    for i, p in enumerate(dataset.plots):
        vals = [p.id, _num(p.row), _num(p.col), r.proposed.block[i], r.proposed.trt[i]]
        if r.original:
            vals += [r.original.block[i], r.original.trt[i]]
        vals += [_num(p.cov.get(c)) for c in dataset.covariate_names]
        for j, v in enumerate(vals):
            if v is None:
                continue
            fmt = bold if j in (3, 4) else None
            if isinstance(v, (int, float)):
                ws.write_number(i + 1, j, v, fmt)
            else:
                ws.write_string(i + 1, j, str(v), fmt)
    ws.freeze_panes(1, 0)
    ws.autofilter(0, 0, len(dataset.plots), len(cols) - 1)

    # métricas
    ws = wb.add_worksheet("Métricas")
    mh = ["Métrica", "Variável", "Original", "Casualização típica", "Proposta", "Melhoria", "Unidade"]
    for j, h in enumerate(mh):
        ws.write(0, j, h, head)
    ws.set_column(0, 0, 62)
    ws.set_column(1, 6, 16)
    for i, row in enumerate(r.improvements, start=1):
        vals = [row.label, row.covariate or "", _num(row.original), _num(row.typical), _num(row.proposed), _num(row.improvement_pct), "p.p." if row.unit == "pp" else "%"]
        for j, v in enumerate(vals):
            if v is None:
                continue
            ws.write(i, j, v) if not isinstance(v, (int, float)) else ws.write_number(i, j, v)

    # configuração
    ws = wb.add_worksheet("Configuração")
    ws.write(0, 0, "Parâmetro", head)
    ws.write(0, 1, "Valor", head)
    ws.set_column(0, 0, 34)
    ws.set_column(1, 1, 90)
    for i, (k, v) in enumerate(config_rows(r, label, file_name), start=1):
        ws.write(i, 0, k)
        ws.write(i, 1, v)
    ws.write(len(config_rows(r, label, file_name)) + 2, 0, "Recomendação", head)
    ws.write(len(config_rows(r, label, file_name)) + 2, 1, r.recommendation, wb.add_format({"text_wrap": True}))
    wb.close()
    return buf.getvalue()


__all__ = ["croqui_xlsx", "config_rows", "trt_fill", "TRT_FILLS", "mode_label"]
