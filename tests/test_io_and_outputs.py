"""Leitura (modelo, colar, CSV), invariantes do motor, testemunha mínima, Excel do croqui e PDF."""

import io
import random
from collections import Counter

import openpyxl
import pytest

from sr.core.runner import run_randomizer, run_scenarios
from sr.core.types import CheckMinConfig, CovariateSpec, Dataset, Plot, RunConfig
from sr.io.croqui_xlsx import croqui_xlsx
from sr.io.paste import parse_pasted_table
from sr.io.report_pdf import report_pdf
from sr.io.table import (
    apply_mapping,
    block_from_numbering,
    detect_numbering,
    guess_mapping,
    parse_csv_text,
    parse_number,
    position_from_numbering,
    read_file_tables,
)
from sr.io.template import HEADERS, template_xlsx

FAST = dict(n_reference=1000, n_candidates=10)


def trial(nT=6, nB=4, seed=7, with_trt=False):
    rnd = random.Random(seed)
    plots = []
    for b in range(1, nB + 1):
        for k in range(1, nT + 1):
            x = rnd.gammavariate(1.2, 10) + 3 * b
            plots.append(Plot(str(100 * b + k), row=float(b), col=float(k), block=str(b), trt=str(k) if with_trt else None,
                              cov={"Contagem": round(x, 1), "NDVI": round(0.5 + rnd.random() * 0.3, 3)}))
    return Dataset(plots, ["Contagem", "NDVI"])


def cfg(**kw):
    base = dict(covariates=[CovariateSpec("Contagem", 1, "dual"), CovariateSpec("NDVI", 0.5)], **FAST)
    base.update(kw)
    return RunConfig(**base)


# ---------------- leitura ----------------


def test_template_roundtrip():
    tables = read_file_tables("modelo.xlsx", template_xlsx())
    assert len(tables) == 1 and tables[0].headers == HEADERS  # aba Instruções ignorada
    m = guess_mapping(tables[0])
    assert (m.plot, m.row, m.col, m.block, m.trt) == ("Parcela", "Linha", "Coluna", "Bloco", "Tratamento")
    ds = apply_mapping(tables[0], m)
    assert ds.covariate_names == ["Contagem_previa", "NDVI"] and len(ds.plots) == 12 and not ds.warnings


def test_paste_and_numbering():
    txt = "Plot\tContagem\n" + "\n".join(f"{100 * b + k}\t{b * 3 + k},5" for b in (1, 2, 3) for k in (1, 2, 3, 4))
    tb = parse_pasted_table(txt)
    m = guess_mapping(tb)
    assert m.plot == "Plot" and m.covariates == ["Contagem"]
    ds = apply_mapping(tb, m)
    assert ds.plots[0].cov["Contagem"] == 4.5
    pat = detect_numbering([p.id for p in ds.plots])
    assert pat and pat.base == 100 and pat.n_blocks == 3
    pl = position_from_numbering(block_from_numbering(ds.plots, 100), 100, serpentine=True)
    assert pl[0].block == "1" and (pl[0].row, pl[0].col) == (1, 1)
    p204 = next(p for p in pl if p.id == "204")
    assert p204.row == 2 and p204.col == 1  # serpentina inverte o bloco 2


def test_csv_semicolon_decimal_comma_and_duplicates():
    tb = parse_csv_text("x.csv", "Parcela;Bloco;Infest\n1;A;1,5\n2;A;2,5\n2;B;3\n")
    ds = apply_mapping(tb, guess_mapping(tb))
    assert [p.cov["Infest"] for p in ds.plots] == [1.5, 2.5]
    assert any("duplicada" in w for w in ds.warnings)
    assert parse_number("1.234,5") == 1234.5 and parse_number("abc") is None


# ---------------- invariantes do motor ----------------


@pytest.mark.parametrize("fix", [False, True])
def test_dbc_invariants(fix):
    ds = trial()
    r = run_randomizer(ds, cfg(mode="DBC_FIXED", n_treatments=6, fix_first_block=fix))
    for b in {p.block for p in ds.plots}:
        got = sorted(r.proposed.trt[i] for i, p in enumerate(ds.plots) if p.block == b)
        assert got == sorted(r.treatments)
    if fix:
        assert [r.proposed.trt[i] for i in range(6)] == [str(k) for k in range(1, 7)]
    assert r.metrics["proposed"].J <= r.metrics["typical"].J


def test_dic_replicates_and_seed_reproducible():
    ds = trial()
    a = run_randomizer(ds, cfg(mode="DIC", n_treatments=6, fix_first_block=False))
    b = run_randomizer(ds, cfg(mode="DIC", n_treatments=6, fix_first_block=False))
    assert Counter(a.proposed.trt) == {str(k): 4 for k in range(1, 7)}
    assert a.proposed.trt == b.proposed.trt


def test_check_min_and_precedence():
    ds = trial(seed=3)
    vals = sorted(p.cov["Contagem"] for p in ds.plots)
    mn = vals[len(vals) // 2]
    # força a parcela 101 (T1 no bloco 100 fixo) abaixo do mínimo
    ds.plots[0].cov["Contagem"] = mn - 5
    check = CheckMinConfig(True, "1", "Contagem", mn)
    r = run_randomizer(ds, cfg(mode="DIC", n_treatments=6, fix_first_block=False, check_min=check))
    assert all(ds.plots[i].cov["Contagem"] >= mn for i, t in enumerate(r.proposed.trt) if t == "1")
    assert r.check_min and r.check_min.eligible >= 4
    res = run_scenarios(ds, cfg(n_treatments=6, fix_first_block=True, check_min=check))
    assert res.recommended and not res.recommended.endswith("+F")


# ---------------- saídas ----------------


@pytest.fixture(scope="module")
def scen():
    ds = trial(with_trt=True)
    res = run_scenarios(ds, cfg())
    sc = next(s for s in res.scenarios if s.key == res.recommended)
    return ds, res, sc


def test_croqui_xlsx(scen):
    ds, res, sc = scen
    wb = openpyxl.load_workbook(io.BytesIO(croqui_xlsx(ds, sc.result, sc.label, "t.xlsx")))
    assert wb.sheetnames == ["Croqui proposto", "Croqui original", "Randomização", "Métricas", "Configuração"]
    ws = wb["Croqui proposto"]
    cells = {}
    for i, p in enumerate(ds.plots):
        v = ws.cell(row=3 + int(p.row), column=1 + int(p.col)).value
        assert v == f"{p.id}\nT{sc.result.proposed.trt[i]}"
        cells[p.id] = ws.cell(row=3 + int(p.row), column=1 + int(p.col))
    # borda grossa entre blocos (linha 1 → 2)
    assert cells["101"].border.bottom.style == "medium"
    assert cells["102"].border.right.style == "thin"
    rand = wb["Randomização"]
    assert rand.max_row == len(ds.plots) + 1


def test_croqui_without_coordinates():
    ds = trial()
    for p in ds.plots:
        p.row = p.col = None
    r = run_randomizer(ds, cfg(mode="DBC_FIXED", n_treatments=6))
    wb = openpyxl.load_workbook(io.BytesIO(croqui_xlsx(ds, r, "DBC")))
    ws = wb["Croqui proposto"]
    assert ws.cell(row=4, column=1).value == "Bloco 1"
    assert ws.cell(row=4, column=2).value.startswith("101\nT")


def test_report_pdf(scen):
    ds, res, sc = scen
    pdf = report_pdf(ds, sc.result, sc.label, res, "t.xlsx")
    assert pdf[:5] == b"%PDF-" and len(pdf) > 50_000
    import re

    pages = max(int(x) for x in re.findall(rb"/Count (\d+)", pdf))
    assert pages >= 5  # resumo, métricas, 2 variáveis, randomização
