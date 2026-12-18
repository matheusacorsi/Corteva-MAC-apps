"""Planilha modelo para preenchimento (← src/io/template.ts, versão PT)."""

from __future__ import annotations

import io

TEMPLATE_INFO_SHEETS = ["Instruções", "Instrucciones", "Instructions"]
DATA_SHEET = "Dados"
INFO_SHEET = "Instruções"
HEADERS = ["Parcela", "Linha", "Coluna", "Bloco", "Tratamento", "Contagem_previa", "NDVI"]


def example_rows() -> list:
    """3 blocos × 4 tratamentos, um bloco por linha do campo, numeração 101…304."""
    cont = [12, 8, 15, 10, 22, 30, 18, 25, 9, 14, 11, 7]
    ndvi = [0.71, 0.68, 0.74, 0.7, 0.62, 0.58, 0.65, 0.6, 0.73, 0.69, 0.72, 0.75]
    trt = [[1, 2, 3, 4], [3, 1, 4, 2], [2, 4, 1, 3]]
    rows = []
    for b in range(3):
        for c in range(4):
            k = b * 4 + c
            rows.append([(b + 1) * 100 + c + 1, b + 1, c + 1, b + 1, trt[b][c], cont[k], ndvi[k]])
    return rows


INFO = [
    ["Modelo de entrada — Randomizador inteligente"],
    [],
    [f'Preencha a aba "{DATA_SHEET}": uma linha por parcela. Os nomes das colunas abaixo são reconhecidos automaticamente.'],
    [],
    ["Coluna", "Obrigatória?", "Conteúdo"],
    ["Parcela", "Sim", "Identificação única da parcela (ex.: 101, 102… 201…). Sem repetições."],
    ["Linha", "Recomendada", "Posição da parcela no campo (linha/faixa), número inteiro. Necessária para o mapa e a penalidade de vizinhança."],
    ["Coluna", "Recomendada", "Posição da parcela no campo (coluna/passada), número inteiro."],
    ["Bloco", "Opcional", "Bloco (repetição) atual. Necessário para propor DBC com os blocos existentes."],
    ["Tratamento", "Opcional", "Tratamento da randomização atual (1, 2, 3…), para comparar original × proposta."],
    ["Variáveis da prévia", "Ao menos 1", "Uma coluna numérica por variável avaliada antes do ensaio (contagem, NDVI, altura…). Renomeie ou acrescente colunas à vontade."],
    [],
    ["Dicas"],
    ["• Apague as linhas de exemplo e cole seus dados a partir da linha 2, mantendo o cabeçalho na linha 1."],
    ["• Use números sem unidades; vírgula ou ponto decimal são aceitos. Deixe em branco a parcela sem avaliação."],
    ["• Sem Tratamento, informe o nº de tratamentos na etapa de configuração (é sugerido o nº de parcelas por bloco)."],
    [f'• Também é possível salvar a aba "{DATA_SHEET}" como CSV (separador ; ou ,).'],
]


def template_xlsx() -> bytes:
    import xlsxwriter

    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"in_memory": True})
    bold = wb.add_format({"bold": True, "bg_color": "#DCE6F2", "border": 1})
    ws = wb.add_worksheet(DATA_SHEET)
    for j, h in enumerate(HEADERS):
        ws.write(0, j, h, bold)
        ws.set_column(j, j, max(10, len(h) + 2))
    for i, r in enumerate(example_rows(), start=1):
        for j, v in enumerate(r):
            ws.write_number(i, j, v)
    ws.freeze_panes(1, 0)
    wi = wb.add_worksheet(INFO_SHEET)
    title = wb.add_format({"bold": True, "font_size": 13})
    head = wb.add_format({"bold": True, "bg_color": "#DCE6F2"})
    wrap = wb.add_format({"text_wrap": True, "valign": "top"})
    wi.set_column(0, 0, 22)
    wi.set_column(1, 1, 14)
    wi.set_column(2, 2, 100)
    for i, r in enumerate(INFO):
        for j, v in enumerate(r):
            fmt = title if i == 0 else head if r and r[0] in ("Coluna", "Dicas") and i in (4, 12) else wrap
            wi.write(i, j, v, fmt)
    wb.close()
    return buf.getvalue()
