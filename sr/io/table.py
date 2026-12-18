"""Leitura de planilhas (xlsx/xls/csv), mapeamento de colunas e numeração 101/201
(← src/io/genericTable.ts e src/io/plotNumbering.ts)."""

from __future__ import annotations

import csv
import io
import math
import re
import unicodedata
from dataclasses import dataclass, field, replace
from typing import Optional

import pandas as pd

from ..core.types import Dataset, Plot
from .template import TEMPLATE_INFO_SHEETS


@dataclass
class RawTable:
    name: str
    headers: list
    rows: list  # lista de linhas (células: str | float | None)


def norm(s) -> str:
    s = unicodedata.normalize("NFD", str(s if s is not None else ""))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]", "", s.lower())


_THOUSANDS = re.compile(r"^-?\d{1,3}(\.\d{3})+,\d+$")
_COMMA = re.compile(r"^-?\d+,\d+$")


def parse_number(v) -> Optional[float]:
    """Número aceitando vírgula decimal ("1,5", "1.234,5")."""
    if v is None:
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    s = str(v).strip()
    if not s:
        return None
    if _THOUSANDS.match(s):
        s = s.replace(".", "").replace(",", ".")
    elif _COMMA.match(s):
        s = s.replace(",", ".")
    try:
        x = float(s)
    except ValueError:
        return None
    return x if math.isfinite(x) else None


def _clean(c):
    if c is None:
        return None
    if isinstance(c, float) and math.isnan(c):
        return None
    if isinstance(c, str) and c.strip() == "":
        return None
    if hasattr(c, "item"):  # numpy scalar
        c = c.item()
    if isinstance(c, float) and c.is_integer():
        return int(c)
    return c


def to_table(name: str, matrix: list) -> Optional[RawTable]:
    """Cabeçalho = primeira linha com ≥ 2 células de texto não numérico."""
    clean = [[_clean(c) for c in r] for r in matrix]
    h = next((i for i, r in enumerate(clean) if sum(1 for c in r if c is not None and parse_number(c) is None) >= 2), -1)
    if h < 0:
        return None
    width = max(len(r) for r in clean[h:])
    headers = []
    for i in range(width):
        v = clean[h][i] if i < len(clean[h]) else None
        headers.append(f"Coluna {i + 1}" if v is None else str(v).strip())
    rows = [r for r in clean[h + 1 :] if any(c is not None for c in r)]
    return RawTable(name, headers, [[r[i] if i < len(r) else None for i in range(width)] for r in rows])


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def parse_csv_text(name: str, text: str) -> Optional[RawTable]:
    text = text.lstrip("﻿")
    sample = text[:5000]
    try:
        delim = csv.Sniffer().sniff(sample, delimiters=";,\t|").delimiter
    except csv.Error:
        delim = "\t" if "\t" in sample else ";" if sample.count(";") >= sample.count(",") else ","
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=delim)]
    return to_table(name, rows)


def read_file_tables(name: str, data: bytes) -> list:
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext in ("csv", "txt", "tsv"):
        t = parse_csv_text(name, _decode(data))
        return [t] if t else []
    sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, header=None, dtype=object)
    out = []
    for sn, df in sheets.items():
        if sn in TEMPLATE_INFO_SHEETS:
            continue
        t = to_table(str(sn), df.values.tolist())
        if t and t.rows:
            out.append(t)
    return out


# ---------------- mapeamento de colunas ----------------


@dataclass
class ColumnMapping:
    plot: str
    row: Optional[str] = None
    col: Optional[str] = None
    block: Optional[str] = None
    trt: Optional[str] = None
    covariates: list = field(default_factory=list)


GUESS = {
    "plot": ["plot", "plotno", "parcela", "plotid", "idparcela", "plotnumber", "id", "nparcela", "numeroparcela"],
    "row": ["row", "linha", "range", "fila", "y", "rowno", "hilera"],
    "col": ["col", "column", "coluna", "x", "colno", "pass", "columna", "pasada"],
    "block": ["block", "bloco", "rep", "repeticao", "replicate", "repno", "replication", "bloque", "repeticion"],
    "trt": ["trt", "trtno", "treatment", "tratamento", "trat", "treatmentno", "tratamentoorig", "tratamiento", "tratamientoorig", "tratamientooriginal"],
}


def numeric_columns(tb: RawTable) -> list:
    out = []
    for i, h in enumerate(tb.headers):
        vals = [r[i] for r in tb.rows if r[i] is not None]
        if vals and sum(1 for v in vals if parse_number(v) is not None) / len(vals) >= 0.9:
            out.append(h)
    return out


def guess_mapping(tb: RawTable) -> ColumnMapping:
    used: set = set()

    def find(keys):
        h = next((x for x in tb.headers if x not in used and norm(x) in keys), None)
        if h:
            used.add(h)
        return h

    m = ColumnMapping(plot=find(GUESS["plot"]) or tb.headers[0])
    m.row = find(GUESS["row"])
    m.col = find(GUESS["col"])
    m.block = find(GUESS["block"])
    m.trt = find(GUESS["trt"])
    used.add(m.plot)
    m.covariates = [h for h in numeric_columns(tb) if h not in used]
    return m


def _cell_str(v) -> Optional[str]:
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).strip()
    return s or None


def apply_mapping(tb: RawTable, m: ColumnMapping) -> Dataset:
    def idx(h):
        return tb.headers.index(h) if h and h in tb.headers else -1

    iP, iR, iC, iB, iT = idx(m.plot), idx(m.row), idx(m.col), idx(m.block), idx(m.trt)
    i_cov = [(c, idx(c)) for c in m.covariates]
    warnings: list = []
    seen: set = set()
    plots: list = []
    for r in tb.rows:
        pid = _cell_str(r[iP]) if iP >= 0 else None
        if not pid:
            continue
        if pid in seen:
            warnings.append(f'Parcela "{pid}" duplicada; mantida apenas a primeira ocorrência.')
            continue
        seen.add(pid)
        plots.append(
            Plot(
                id=pid,
                row=parse_number(r[iR]) if iR >= 0 else None,
                col=parse_number(r[iC]) if iC >= 0 else None,
                block=_cell_str(r[iB]) if iB >= 0 else None,
                trt=_cell_str(r[iT]) if iT >= 0 else None,
                cov={c: parse_number(r[i]) for c, i in i_cov},
            )
        )
    if (iR >= 0 or iC >= 0) and any(p.row is None or p.col is None for p in plots):
        warnings.append("Algumas parcelas sem linha/coluna numéricas: mapa de campo e métricas espaciais desativados.")
    return Dataset(plots, list(m.covariates), warnings)


# ---------------- numeração 101, 102… / 201… ----------------


@dataclass
class NumberingPattern:
    base: int
    n_blocks: int
    per_block: list


def detect_numbering(ids: list) -> Optional[NumberingPattern]:
    """Centena = bloco (100, 200…) e unidade = posição sequencial no bloco; também milhar (1001…)."""
    if len(ids) < 4:
        return None
    if not all(str(s).strip().isdigit() for s in ids):
        return None
    nums = [int(str(s).strip()) for s in ids]
    for base in (100, 1000):
        blocks: dict = {}
        ok = True
        for x in nums:
            b, pos = x // base, x % base
            if b < 1 or pos < 1:
                ok = False
                break
            blocks.setdefault(b, set()).add(pos)
        if not ok or len(blocks) < 2:
            continue
        if all(all(p <= len(s) for p in s) for s in blocks.values()):
            return NumberingPattern(base, len(blocks), [len(s) for s in blocks.values()])
    return None


def block_from_numbering(plots: list, base: int) -> list:
    return [replace(p, block=str(int(p.id) // base)) for p in plots]


def position_from_numbering(plots: list, base: int, serpentine: bool = False) -> list:
    """Cada bloco vira uma faixa (linha) e a unidade é a posição na faixa (coluna)."""
    max_pos = max(int(p.id) % base for p in plots)
    blocks = sorted({int(p.id) // base for p in plots})
    rank = {b: i for i, b in enumerate(blocks)}
    out = []
    for p in plots:
        b, pos = int(p.id) // base, int(p.id) % base
        rev = serpentine and rank[b] % 2 == 1
        out.append(replace(p, row=float(b), col=float(max_pos + 1 - pos if rev else pos)))
    return out
