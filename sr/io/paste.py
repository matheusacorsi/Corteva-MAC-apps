"""Dados colados do Excel/Sheets (tabulação) ou CSV (← parsePastedTable em src/io/paste.ts)."""

from __future__ import annotations

import csv
import io

from .table import RawTable, parse_number


def parse_pasted_table(text: str) -> RawTable | None:
    """Detecta o cabeçalho quando a 1ª linha tem texto em colunas onde o resto é numérico."""
    clean = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
    if not clean.strip():
        return None
    if "\t" in clean:
        delim = "\t"
    else:
        first = clean.split("\n", 1)[0]
        delim = ";" if first.count(";") >= first.count(",") and ";" in first else ","
    data = [[(c or "").strip() for c in r] for r in csv.reader(io.StringIO(clean), delimiter=delim)]
    while data and all(c == "" for c in data[-1]):
        data.pop()
    if not data:
        return None
    width = max(len(r) for r in data)
    first = data[0]

    def text_cells(r):
        return sum(1 for c in r if c != "" and parse_number(c) is None)

    has_header = (
        len(data) > 1
        and text_cells(first) > 0
        and any(c != "" and parse_number(c) is None and any(parse_number(r[j] if j < len(r) else "") is not None for r in data[1:]) for j, c in enumerate(first))
    )
    fallback = (
        len(data) > 1
        and text_cells(first) == sum(1 for c in first if c != "")
        and text_cells(first) > 0
        and all(text_cells(r) < text_cells(first) for r in data[1:])
    )
    header = has_header or fallback
    headers = [first[j] if header and j < len(first) and first[j] else f"Coluna {j + 1}" for j in range(width)]
    body = data[1:] if header else data
    rows = [[(r[j] if j < len(r) and r[j] != "" else None) for j in range(width)] for r in body]
    return RawTable("Dados colados", headers, rows)
