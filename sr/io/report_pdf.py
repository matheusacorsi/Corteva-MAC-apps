"""Relatório PDF dos resultados (reportlab + figuras matplotlib)."""

from __future__ import annotations

import io
import math
import os
from datetime import datetime

import matplotlib
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .. import charts
from ..core.covariates import TRANSFORM_LABEL
from ..core.fmt import fmt_num
from ..core.metrics import score_band
from ..core.runner import _er_of
from .croqui_xlsx import config_rows

_FONT_DIR = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
_FONTS_OK = False


def _fonts():
    """DejaVu (vem com o matplotlib) cobre ≈, ≥, λ, √ etc., ausentes na Helvetica padrão."""
    global _FONTS_OK
    if not _FONTS_OK:
        pdfmetrics.registerFont(TTFont("DejaVu", os.path.join(_FONT_DIR, "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", os.path.join(_FONT_DIR, "DejaVuSans-Bold.ttf")))
        pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold")
        _FONTS_OK = True


BLUE = colors.HexColor("#1757ac")
LIGHT = colors.HexColor("#eef4fc")
GRAYL = colors.HexColor("#f2f2f2")
GOOD = colors.HexColor("#107c10")
BAD = colors.HexColor("#c50f1f")


def _styles():
    base = dict(fontName="DejaVu", leading=12, fontSize=9, alignment=TA_LEFT)
    return {
        "title": ParagraphStyle("t", **{**base, "fontName": "DejaVu-Bold", "fontSize": 16, "leading": 20, "textColor": BLUE}),
        "h1": ParagraphStyle("h1", **{**base, "fontName": "DejaVu-Bold", "fontSize": 12, "leading": 15, "spaceBefore": 10, "spaceAfter": 4, "textColor": BLUE}),
        "h2": ParagraphStyle("h2", **{**base, "fontName": "DejaVu-Bold", "fontSize": 10, "leading": 13, "spaceBefore": 6, "spaceAfter": 2}),
        "p": ParagraphStyle("p", **{**base, "spaceAfter": 4}),
        "small": ParagraphStyle("s", **{**base, "fontSize": 7.5, "leading": 9.5, "textColor": colors.HexColor("#555555")}),
        "cell": ParagraphStyle("c", **{**base, "fontSize": 7.5, "leading": 9}),
        "cellb": ParagraphStyle("cb", **{**base, "fontName": "DejaVu-Bold", "fontSize": 7.5, "leading": 9}),
    }


def _esc(s) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def fmt_metric(key: str, v) -> str:
    if v is None or not isinstance(v, (int, float)) or not math.isfinite(v):
        return "–"
    k = key.split(":")[0]
    if k in ("score", "r2b"):
        return fmt_num(v, 2)
    if k in ("pct", "cv"):
        return fmt_num(v, 1)
    if k == "same":
        return str(int(v))
    if k in ("p", "levp"):
        return fmt_num(v, 3)
    return fmt_num(v, 3) if abs(v) < 100 else fmt_num(v, 1)


def fmt_improvement(row) -> str:
    v = row.improvement_pct
    if v is None:
        return "–"
    return f"{'+' if v >= 0 else ''}{fmt_num(v, 1)}{' p.p.' if row.unit == 'pp' else '%'}"


def _table(data, widths, header=True, zebra=True, bold_first_col=False, extra=None):
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    st = [
        ("FONT", (0, 0), (-1, -1), "DejaVu", 7.5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d0d0d0")),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]
    if header:
        st += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dce6f2")), ("FONT", (0, 0), (-1, 0), "DejaVu-Bold", 7.5)]
    if zebra:
        for i in range(1 if header else 0, len(data)):
            if i % 2 == 0:
                st.append(("BACKGROUND", (0, i), (-1, i), GRAYL))
    if bold_first_col:
        st.append(("FONT", (0, 1 if header else 0), (0, -1), "DejaVu-Bold", 7.5))
    t.setStyle(TableStyle(st + (extra or [])))
    return t


def _img(fig, width_cm=17.0):
    png = charts.fig_png(fig)
    from reportlab.lib.utils import ImageReader

    ir = ImageReader(io.BytesIO(png))
    w, h = ir.getSize()
    W = width_cm * cm
    H = W * h / w
    max_h = 23 * cm
    if H > max_h:
        W, H = W * max_h / H, max_h
    return Image(io.BytesIO(png), width=W, height=H)


def _metric_rows(rows, has_orig, S):
    head = ["Métrica"] + (["Original"] if has_orig else []) + ["Típica", "Proposta", "Melhoria"]
    data = [head]
    extra = []
    for i, r in enumerate(rows, start=1):
        data.append(
            [Paragraph(_esc(r.label), S["cell"])]
            + ([fmt_metric(r.key, r.original)] if has_orig else [])
            + [fmt_metric(r.key, r.typical), fmt_metric(r.key, r.proposed), fmt_improvement(r)]
        )
        v = r.improvement_pct
        if v is not None and abs(v) > 0.5:
            extra.append(("TEXTCOLOR", (-1, i), (-1, i), GOOD if v > 0 else BAD))
    n = len(head)
    widths = [8.4 * cm] + [(17 - 8.4) / (n - 1) * cm] * (n - 1)
    return _table(data, widths, extra=extra + [("ALIGN", (1, 0), (-1, -1), "RIGHT")])


def report_pdf(dataset, r, label: str, scenario_set=None, file_name: str | None = None) -> bytes:
    _fonts()
    S = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.6 * cm, bottomMargin=1.6 * cm,
        title="Smart Randomizer — relatório", author="Smart Randomizer",
    )
    now = datetime.now().strftime("%d/%m/%Y %H:%M")

    def on_page(canvas, d):
        canvas.saveState()
        canvas.setFont("DejaVu", 7)
        canvas.setFillColor(colors.HexColor("#777777"))
        canvas.drawString(2 * cm, 1 * cm, f"Smart Randomizer · {file_name or 'dados'} · {now}")
        canvas.drawRightString(A4[0] - 2 * cm, 1 * cm, f"página {d.page}")
        canvas.restoreState()

    el = []
    P = lambda s, st="p": el.append(Paragraph(s, S[st]))  # noqa: E731
    has_orig = r.original is not None
    before = r.original or r.typical
    before_label = "Original" if has_orig else "Casualização típica"
    mp = r.metrics["proposed"]
    band = score_band(mp.score)

    # ---------- identificação e resumo ----------
    P("Relatório de randomização", "title")
    P(f"Smart Randomizer — otimização da casualização pela avaliação prévia · {now}", "small")
    el.append(Spacer(1, 6))
    nB = len([b for b in r.block_labels if b is not None]) if r.block_labels else 0
    info = [
        ["Arquivo", _esc(file_name or "dados colados")],
        ["Parcelas", str(len(dataset.plots))],
        ["Tratamentos", f"{len(r.treatments)}" + (f" · {nB} blocos" if nB else "")],
        ["Cenário", _esc(label)],
        ["Escore de randomização", f"{fmt_num(mp.score, 2)} — {band[1]} ({band[2]})"],
        ["Percentil do J", f"{fmt_num(mp.percentile, 1)} (melhor que {fmt_num(100 - (100 if mp.percentile is None else mp.percentile), 1)}% das casualizações aleatórias)" if mp.percentile is not None else "–"],
    ]
    el.append(_table([[Paragraph(f"<b>{a}</b>", S["cell"]), Paragraph(b, S["cell"])] for a, b in info], [4.5 * cm, 12.5 * cm], header=False, zebra=False))
    P("Recomendação", "h1")
    P(_esc(r.recommendation))
    if scenario_set is not None:
        P("Cenários avaliados", "h1")
        head = ["Cenário", "Escore", "J", "Percentil", "Efic. rel.", "Vizinhos iguais", ""]
        data = [[Paragraph(f"<b>{h}</b>", S["cell"]) for h in head]]
        extra = []
        for i, s in enumerate(scenario_set.scenarios, start=1):
            if s.result is None:
                data.append([Paragraph(_esc(s.label), S["cell"]), Paragraph(_esc(s.error or "falhou"), S["cell"]), "", "", "", "", ""])
                continue
            m = s.result.metrics["proposed"]
            er = _er_of(s.result)
            rec = s.key == scenario_set.recommended
            data.append(
                [Paragraph(("<b>" if rec else "") + _esc(s.label) + ("</b>" if rec else ""), S["cell"]),
                 fmt_num(m.score, 2), fmt_num(m.J, 3), fmt_num(m.percentile, 1),
                 fmt_num(er, 2) if er and math.isfinite(er) and s.mode == "DBC_FIXED" else "–",
                 "–" if m.same_neighbor_pairs is None else f"{m.same_neighbor_pairs}/{m.total_neighbor_pairs}",
                 "recomendado" if rec else ""]
            )
            if rec:
                extra.append(("BACKGROUND", (0, i), (-1, i), LIGHT))
        el.append(_table(data, [5.6 * cm, 1.6 * cm, 1.8 * cm, 1.8 * cm, 1.8 * cm, 2.2 * cm, 2.2 * cm], zebra=False, extra=extra + [("ALIGN", (1, 0), (5, -1), "RIGHT")]))
        if scenario_set.rationale:
            el.append(Spacer(1, 3))
            P(_esc(scenario_set.rationale), "small")

    # ---------- métricas ----------
    P("Métricas gerais", "h1")
    P(f"Comparação da proposta com a {'randomização original' if has_orig else 'casualização típica (mediana de sorteios simples)'}. "
      "Melhoria positiva = proposta mais equilibrada.", "small")
    summary = [x for x in r.improvements if not x.covariate]
    el.append(_metric_rows(summary, has_orig, S))
    fig = charts.improvement_figure([x for x in summary if x.unit == "pct" and x.key != "er"], before_label)
    if fig is not None:
        el.append(Spacer(1, 6))
        el.append(_img(fig, 16))

    # distribuição de referência
    markers = [("Proposta", mp.J, charts.C_PROP), ("Típica", r.metrics["typical"].J, "#9e9e9e")]
    if r.metrics.get("original"):
        markers.append(("Original", r.metrics["original"].J, charts.C_BASE))
    el.append(KeepTogether([Paragraph("Distribuição de referência do desequilíbrio", S["h2"]),
                            Paragraph(f"J de {len(r.reference['proposed'])} casualizações aleatórias do mesmo delineamento; "
                                      "quanto mais à esquerda a proposta, mais equilibrada em relação ao acaso.", S["small"]),
                            _img(charts.reference_figure(r.reference["proposed"], markers), 16)]))

    # ---------- por variável ----------
    for pc in mp.per_cov:
        name = pc.name
        values = [p.cov.get(name) if p.cov.get(name) is not None else float("nan") for p in dataset.plots]
        finite = [v for v in values if math.isfinite(v)]
        if not finite:
            continue
        el.append(PageBreak())
        P(f"Variável: {_esc(name)}", "h1")
        gm = sum(finite) / len(finite)
        sd = math.sqrt(sum((v - gm) ** 2 for v in finite) / max(1, len(finite) - 1))
        P(f"Média {fmt_num(gm, 2)} · DP {fmt_num(sd, 2)} · peso {fmt_num(pc.weight, 2)} · escala do critério: {_esc(TRANSFORM_LABEL.get(pc.transform, pc.transform))}", "small")
        P("Mapa de campo: cor = valor da avaliação prévia · T = tratamento · traço escuro = limite de bloco.", "small")
        el.append(_img(charts.field_maps_figure(dataset.plots, values, before, r.proposed, before_label, name), 17))

        def means(trt):
            out = []
            for t in r.treatments:
                v = [values[i] for i in range(len(values)) if trt[i] == t and math.isfinite(values[i])]
                out.append(sum(v) / len(v) if v else float("nan"))
            return out

        el.append(KeepTogether([Paragraph("Médias por tratamento (desvio da média geral, em DP)", S["h2"]),
                                _img(charts.means_figure(r.treatments, means(before.trt), means(r.proposed.trt), before_label, gm, sd), 16)]))
        el.append(_metric_rows([x for x in r.improvements if x.covariate == name], has_orig, S))

    # ---------- avisos ----------
    warns = list(dict.fromkeys(list(dataset.warnings) + list(r.warnings)))
    if warns:
        P("Avisos", "h1")
        for w in warns:
            P("• " + _esc(w))

    # ---------- configuração ----------
    P("Configuração", "h1")
    el.append(_table([[Paragraph(f"<b>{_esc(a)}</b>", S["cell"]), Paragraph(_esc(b), S["cell"])] for a, b in config_rows(r, label, file_name)], [5.2 * cm, 11.8 * cm], header=False))

    # ---------- randomização ----------
    el.append(PageBreak())
    P("Randomização proposta", "h1")
    P("Croqui completo (grade colorida) no Excel do croqui. Tratamentos em negrito = proposta.", "small")
    head = ["Parcela", "Linha", "Coluna", "Bloco", "Trat. proposto"] + (["Bloco orig.", "Trat. orig."] if has_orig else [])
    rows = [head]
    from ..core.runner import _natural_key

    order = sorted(range(len(dataset.plots)), key=lambda i: _natural_key(dataset.plots[i].id))
    for i in order:
        p = dataset.plots[i]
        rows.append(
            [p.id, fmt_num(p.row, 0) if p.row is not None else "–", fmt_num(p.col, 0) if p.col is not None else "–",
             r.proposed.block[i] or "–", f"T{r.proposed.trt[i]}"]
            + ([r.original.block[i] or "–", f"T{r.original.trt[i]}"] if has_orig else [])
        )
    w = 17 / len(head)
    el.append(_table(rows, [w * cm] * len(head), extra=[("FONT", (4, 1), (4, -1), "DejaVu-Bold", 7.5), ("ALIGN", (0, 0), (-1, -1), "CENTER")]))

    # ---------- notas ----------
    P("Notas de método e de análise", "h1")
    notes = [
        "A avaliação prévia (antes da aplicação) foi usada para escolher, entre muitas casualizações válidas do delineamento, "
        "uma em que os tratamentos partem equilibrados. O sorteio final é feito entre as melhores alocações (otimização + sorteio), "
        "preservando a casualização; a semente permite reproduzir o resultado.",
        "J = desequilíbrio combinado das médias (e, com peso de dispersão, das variâncias) entre tratamentos; o escore (0–1) "
        "compara J com a casualização típica: 0 = como um sorteio simples, 1 = equilíbrio perfeito.",
        "Na análise final, inclua a avaliação prévia como covariável (ANCOVA) e mantenha os blocos no modelo, se DBC.",
    ]
    if r.check_min is not None:
        notes.append(
            "Testemunha com infestação mínima: a testemunha só ocupa parcelas com a avaliação prévia ≥ mínimo, o que favorece o cálculo "
            "da eficácia por Abbott ou Henderson-Tilton. Como a testemunha parte mais infestada, a comparação direta entre tratamentos e "
            "testemunha deve ser feita com ANCOVA ou com as fórmulas de eficácia que usam a infestação prévia (Henderson-Tilton)."
        )
    for n in notes:
        P("• " + _esc(n))

    doc.build(el, onFirstPage=on_page, onLaterPages=on_page)
    return buf.getvalue()
