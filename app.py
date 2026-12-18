"""Smart Randomizer — versão Streamlit (usuários sem ARM).

Otimiza a casualização dos tratamentos às parcelas a partir da avaliação prévia do ensaio (DIC/DBC).
A versão principal é o Power Apps; esta é uma versão extra com o mesmo motor portado para Python.
"""

from __future__ import annotations

import io
import math
import os
import time
from dataclasses import replace

import pandas as pd
import streamlit as st

from sr import charts
from sr.core.covariates import TRANSFORM_LABEL, skewness, suggest_transform
from sr.core.fmt import fmt_num, fmt_val
from sr.core.metrics import score_band
from sr.core.runner import _er_of, _natural_key, find_first_block, infer_n_treatments, natural_sorted, run_scenarios
from sr.core.types import CheckMinConfig, CovariateSpec, RunConfig
from sr.io.croqui_xlsx import croqui_xlsx
from sr.io.paste import parse_pasted_table
from sr.io.report_pdf import fmt_improvement, fmt_metric, report_pdf
from sr.io.table import (
    ColumnMapping,
    apply_mapping,
    block_from_numbering,
    detect_numbering,
    guess_mapping,
    numeric_columns,
    position_from_numbering,
    read_file_tables,
)
from sr.io.template import template_xlsx

st.set_page_config(page_title="Smart Randomizer", page_icon="🎲", layout="wide")

HERE = os.path.dirname(os.path.abspath(__file__))
NONE = "(nenhuma)"
STEPS = ["1 · Dados", "2 · Colunas", "3 · Configuração", "4 · Resultados"]
TF_OPTIONS = ["none", "dual", "log1p", "sqrt", "rank"]

ss = st.session_state
ss.setdefault("step", 0)


def go(step: int):
    ss.step = step


def reset_from(step: int):
    """Descarta o que depende de etapas posteriores."""
    if step <= 1:
        ss.pop("dataset", None)
    if step <= 2:
        ss.pop("results", None)
        ss.pop("downloads", None)


# ---------------------------------------------------------------- etapa 1 — dados


def step_data():
    st.subheader("Dados da avaliação prévia")
    st.info(
        "🔒 **Privacidade:** os dados são processados apenas durante a sua sessão e não são gravados. "
        "Na versão hospedada (Streamlit Community Cloud), eles trafegam pelos servidores do Streamlit enquanto a sessão estiver aberta. "
        "Evite incluir nomes de pessoas ou informações confidenciais na planilha."
    )
    c1, c2 = st.columns([3, 2])
    with c2:
        st.markdown("**Planilha modelo**")
        st.caption("Uma linha por parcela: Parcela, Linha, Coluna, Bloco, Tratamento (opcional) e as variáveis da avaliação prévia.")
        st.download_button("⬇️ Baixar planilha modelo", template_xlsx(), "modelo_smart_randomizer.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)
    with c1:
        tab_file, tab_paste = st.tabs(["📄 Carregar planilha", "📋 Colar dados"])
        with tab_file:
            up = st.file_uploader("Excel (.xlsx, .xls) ou CSV/TXT", type=["xlsx", "xlsm", "xls", "csv", "txt", "tsv"])
            if up is not None and ss.get("file_key") != (up.name, up.size):
                try:
                    tables = read_file_tables(up.name, up.getvalue())
                except Exception as e:  # noqa: BLE001
                    st.error(f"Não foi possível ler o arquivo: {e}")
                    tables = []
                if tables:
                    ss.tables, ss.file_name, ss.file_key = tables, up.name, (up.name, up.size)
                    ss.table_idx = 0
                    reset_from(1)
                    ss.pop("mapping_for", None)
                elif not tables:
                    st.error("Nenhuma tabela com cabeçalho e dados foi encontrada no arquivo.")
        with tab_paste:
            st.caption("Copie as células no Excel (com a linha de cabeçalho) e cole abaixo. Vírgula decimal é aceita.")
            txt = st.text_area("Dados colados", height=180, placeholder="Parcela\tLinha\tColuna\tContagem_previa\n101\t1\t1\t12\n…", label_visibility="collapsed")
            if st.button("Usar dados colados", disabled=not txt.strip()):
                tb = parse_pasted_table(txt)
                if tb is None:
                    st.error("Não foi possível interpretar os dados colados: inclua o cabeçalho e ao menos 2 linhas.")
                else:
                    ss.tables, ss.file_name, ss.file_key = [tb], None, ("paste", hash(txt))
                    ss.table_idx = 0
                    reset_from(1)
                    ss.pop("mapping_for", None)

    tables = ss.get("tables")
    if not tables:
        return
    st.divider()
    if len(tables) > 1:
        names = [t.name for t in tables]
        idx = st.selectbox("Aba", range(len(tables)), index=ss.get("table_idx", 0), format_func=lambda i: names[i])
        if idx != ss.get("table_idx"):
            ss.table_idx = idx
            reset_from(1)
            ss.pop("mapping_for", None)
    tb = tables[ss.get("table_idx", 0)]
    st.markdown(f"**{ss.file_name or 'Dados colados'}** — {tb.name}: {len(tb.rows)} linhas × {len(tb.headers)} colunas")
    st.dataframe(pd.DataFrame(tb.rows[:15], columns=tb.headers), use_container_width=True, hide_index=True)
    st.button("Próximo: colunas →", type="primary", on_click=go, args=(1,))


# ---------------------------------------------------------------- etapa 2 — colunas


def step_columns():
    tb = ss.tables[ss.get("table_idx", 0)]
    if ss.get("mapping_for") != (ss.file_key, ss.get("table_idx")):
        g = guess_mapping(tb)
        ss.mapping_for = (ss.file_key, ss.get("table_idx"))
        for k in ("plot", "row", "col", "block", "trt"):
            ss[f"map_{k}"] = getattr(g, k) or NONE
        ss.map_covs = g.covariates
    st.subheader("Papel de cada coluna")
    st.caption("Sugestões automáticas pelo nome das colunas; ajuste se necessário.")
    opts = [NONE] + tb.headers
    c = st.columns(5)
    labels = {"plot": "Parcela *", "row": "Linha", "col": "Coluna", "block": "Bloco / repetição", "trt": "Tratamento original"}
    for col, k in zip(c, labels):
        with col:
            st.selectbox(labels[k], opts if k != "plot" else tb.headers, key=f"map_{k}", on_change=reset_from, args=(2,))
    used = {ss[f"map_{k}"] for k in labels}
    num_cols = [h for h in numeric_columns(tb) if h not in used]
    ss.map_covs = [h for h in ss.map_covs if h in num_cols]
    st.multiselect("Variáveis da avaliação prévia (numéricas)", num_cols, key="map_covs", on_change=reset_from, args=(2,),
                   help="Ex.: contagem de insetos, severidade, NDVI, estande. Serão equilibradas entre os tratamentos.")
    m = ColumnMapping(
        plot=ss.map_plot,
        **{k: (None if ss[f"map_{k}"] == NONE else ss[f"map_{k}"]) for k in ("row", "col", "block", "trt")},
        covariates=list(ss.map_covs),
    )
    ds = apply_mapping(tb, m)
    pat = detect_numbering([p.id for p in ds.plots])
    if pat:
        st.success(f"Numeração por bloco detectada: {pat.base + 1}, {pat.base + 2}… / {2 * pat.base + 1}… — {pat.n_blocks} blocos de {max(pat.per_block)} parcelas.")
        cc = st.columns(3)
        if not m.block:
            if cc[0].checkbox(f"Usar a {'centena' if pat.base == 100 else 'milhar'} como bloco", value=True, key="num_block", on_change=reset_from, args=(2,)):
                ds = replace(ds, plots=block_from_numbering(ds.plots, pat.base))
        if not (m.row and m.col):
            if cc[1].checkbox("Derivar a posição da numeração (cada bloco em uma faixa)", value=True, key="num_pos", on_change=reset_from, args=(2,)):
                serp = cc[2].checkbox("Serpentina (blocos pares em ordem inversa)", value=False, key="num_serp", on_change=reset_from, args=(2,))
                ds = replace(ds, plots=position_from_numbering(ds.plots, pat.base, serp))
    for w in ds.warnings:
        st.warning(w)
    if not m.covariates:
        st.error("Selecione ao menos uma variável da avaliação prévia.")
    has_xy = all(p.row is not None and p.col is not None for p in ds.plots)
    if not has_xy:
        st.caption("Sem linha/coluna: o croqui sai em lista por bloco e as métricas espaciais ficam desativadas.")
    prev = pd.DataFrame(
        [{"Parcela": p.id, "Linha": p.row, "Coluna": p.col, "Bloco": p.block, "Tratamento": p.trt, **p.cov} for p in ds.plots]
    )
    st.markdown(f"**{len(ds.plots)} parcelas**")
    st.dataframe(prev.head(200), use_container_width=True, hide_index=True)
    b1, b2 = st.columns([1, 6])
    b1.button("← Voltar", on_click=go, args=(0,))
    if b2.button("Próximo: configuração →", type="primary", disabled=not m.covariates or len(ds.plots) < 4):
        ss.dataset = ds
        go(2)
        st.rerun()


# ---------------------------------------------------------------- etapa 3 — configuração


def _treatments(ds, nT):
    if ds.plots and all(p.trt for p in ds.plots):
        return natural_sorted({p.trt for p in ds.plots})
    return [str(i + 1) for i in range(nT or 0)]


def step_config():
    ds = ss.dataset
    st.subheader("Configuração")
    has_trt = all(p.trt for p in ds.plots)
    has_block = all(p.block for p in ds.plots)
    has_xy = all(p.row is not None and p.col is not None for p in ds.plots)
    c1, c2 = st.columns(2)
    with c1:
        if has_trt:
            nT = len({p.trt for p in ds.plots})
            st.metric("Tratamentos (da randomização original)", nT)
        else:
            guess = infer_n_treatments(ds.plots) or 2
            nT = st.number_input("Nº de tratamentos", 2, max(2, len(ds.plots) // 2), int(min(guess, max(2, len(ds.plots) // 2))),
                                 help="Sugerido = nº de parcelas por bloco.")
        st.caption(f"{len(ds.plots)} parcelas · {len(ds.plots) / nT:g} repetições" + (f" · {len({p.block for p in ds.plots})} blocos" if has_block else " · sem coluna de bloco (DBC indisponível)"))
    first = find_first_block(ds.plots, int(nT))
    with c2:
        fix = st.checkbox("Prefiro manter o bloco 100 sequencial (101 = T1, 102 = T2…) — considerado na recomendação",
                          value=True, disabled=first is None, key="cfg_fix")
        if first is None:
            st.caption(f"Bloco 100 com {int(nT)} parcelas não identificado: opção desativada.")
        fix = fix and first is not None

    # variáveis
    st.markdown("**Variáveis e pesos**")
    rows = []
    for name in ds.covariate_names:
        vals = [p.cov.get(name) for p in ds.plots]
        fin = [v for v in vals if v is not None and math.isfinite(v)]
        sk = skewness(fin) if len(fin) > 2 else 0.0
        rows.append({"Variável": name, "Peso": 1.0, "Escala": TRANSFORM_LABEL[suggest_transform(vals)],
                     "Assimetria": round(sk, 2), "Média": round(sum(fin) / len(fin), 3) if fin else None,
                     "Faltantes": len(vals) - len(fin)})
    key = f"cov_editor_{hash(tuple(ds.covariate_names))}"
    ed = st.data_editor(
        pd.DataFrame(rows), key=key, hide_index=True, use_container_width=True, disabled=["Variável", "Assimetria", "Média", "Faltantes"],
        column_config={
            "Peso": st.column_config.NumberColumn(min_value=0.0, max_value=10.0, step=0.1, help="0 = ignorar a variável"),
            "Escala": st.column_config.SelectboxColumn(options=[TRANSFORM_LABEL[t] for t in TF_OPTIONS], required=True,
                                                       help="Assimetria > 1 sugere 'original + log(x+1)' (contagens, severidade)."),
        },
    )
    inv = {v: k for k, v in TRANSFORM_LABEL.items()}
    specs = [CovariateSpec(r["Variável"], float(r["Peso"] or 0), inv.get(r["Escala"], "none")) for _, r in ed.iterrows()]
    if not any(s.weight > 0 for s in specs):
        st.error("Dê peso > 0 a ao menos uma variável.")

    # testemunha com infestação mínima
    st.markdown("**Testemunha com infestação mínima**")
    cm_on = st.toggle("Alocar a testemunha só em parcelas com avaliação prévia ≥ mínimo", value=False, key="cm_on",
                      help="Útil em ensaios de inseticida (Abbott, Henderson-Tilton): garante pressão de praga na testemunha.")
    check = CheckMinConfig()
    if cm_on:
        trts = _treatments(ds, int(nT))
        k1, k2, k3 = st.columns(3)
        ctrt = k1.selectbox("Tratamento testemunha", trts, format_func=lambda t: f"T{t}", key="cm_trt")
        cvar = k2.selectbox("Variável", ds.covariate_names, key="cm_var")
        vals = [p.cov.get(cvar) for p in ds.plots]
        fin = sorted(v for v in vals if v is not None and math.isfinite(v))
        default = fin[len(fin) // 2] if fin else 0.0
        cmin = k3.number_input("Valor mínimo", value=float(default), key=f"cm_min_{cvar}")
        ok = [v is not None and math.isfinite(v) and v >= cmin for v in vals]
        need = sum(1 for p in ds.plots if p.trt == ctrt) if has_trt else len(ds.plots) // int(nT)
        st.caption(f"{sum(ok)} de {len(ds.plots)} parcelas elegíveis (≥ {fmt_val(cmin)}); a testemunha precisa de {need}.")
        if sum(ok) < need:
            st.error("Parcelas elegíveis insuficientes para a testemunha: reduza o mínimo.")
        if has_block:
            bad = [b for b in natural_sorted({p.block for p in ds.plots}) if not any(ok[i] for i, p in enumerate(ds.plots) if p.block == b)]
            if bad:
                st.warning(f"Blocos sem parcela elegível ({', '.join(bad)}): o DBC com blocos atuais fica inviável com esse mínimo.")
        if fix and first is not None:
            pos = trts.index(ctrt) if ctrt in trts else -1
            if 0 <= pos < len(first) and not ok[first[pos]]:
                st.info(f"A parcela {ds.plots[first[pos]].id} (T{ctrt} no bloco 100 fixo) está abaixo do mínimo: "
                        "a testemunha tem precedência e os cenários com bloco 100 fixo não serão recomendados.")
        check = CheckMinConfig(True, ctrt, cvar, float(cmin))

    with st.expander("Opções avançadas"):
        a1, a2, a3 = st.columns(3)
        method = a1.radio("Método", ["optimized", "rerandomization"], format_func=lambda m: {"optimized": "Otimização + sorteio (recomendado)", "rerandomization": "Re-randomização (Morgan & Rubin)"}[m])
        criterion = a1.radio("Critério", ["weighted", "mahalanobis"], format_func=lambda c: {"weighted": "Soma ponderada", "mahalanobis": "Mahalanobis"}[c])
        disp = a2.slider("Peso da dispersão (variâncias)", 0.0, 1.0, 0.25, 0.05, help="Fração do critério dedicada a equilibrar a dispersão (Levene).")
        lam = a2.slider("Peso da vizinhança (λ)", 0.0, 1.0, 0.0, 0.05, disabled=not has_xy, help="Penaliza parcelas vizinhas com o mesmo tratamento.")
        seed = a3.number_input("Semente", 1, 2**31 - 1, 12345, help="Mesma semente e dados = mesmo resultado.")
        n_ref = a3.select_slider("Casualizações de referência", [2000, 5000, 10000, 20000], 10000)
        if method == "optimized":
            n_cand = a1.select_slider("Alocações otimizadas candidatas", [20, 50, 100, 200], 100)
            pool = a2.slider("Sorteio entre as melhores (%)", 5, 50, 20, 5) / 100
            acc = 0.01
        else:
            n_cand, pool = 100, 0.2
            acc = a2.select_slider("Fração aceita (p_a)", [0.001, 0.005, 0.01, 0.05, 0.1], 0.01)

    cfg = RunConfig(covariates=specs, n_treatments=None if has_trt else int(nT), seed=int(seed), method=method, acceptance=acc,
                    criterion=criterion, dispersion_weight=disp, fix_first_block=fix, n_reference=int(n_ref),
                    n_candidates=int(n_cand), pool_fraction=pool, adjacency_weight=lam if has_xy else 0.0, check_min=check)
    b1, b2 = st.columns([1, 6])
    b1.button("← Voltar", on_click=go, args=(1,))
    if b2.button("🎲 Gerar randomização", type="primary", disabled=not any(s.weight > 0 for s in specs)):
        bar = st.progress(0.0, "Iniciando…")
        t0 = time.time()
        res = run_scenarios(ds, cfg, lambda ph, f: bar.progress(min(1.0, max(0.0, f)), ph))
        bar.empty()
        ss.results = res
        ss.results_time = time.time() - t0
        ss.downloads = {}
        ss.scenario_key = res.recommended
        go(3)
        st.rerun()


# ---------------------------------------------------------------- etapa 4 — resultados


def _scenario_table(res):
    rows = []
    for s in res.scenarios:
        if s.result is None:
            rows.append({"Cenário": s.label, "Escore": "–", "J": "–", "Percentil": "–", "Efic. relativa": "–", "Vizinhos iguais": "–", "": f"indisponível: {s.error}"})
            continue
        m = s.result.metrics["proposed"]
        er = _er_of(s.result)
        rows.append({
            "Cenário": s.label, "Escore": fmt_num(m.score, 2), "J": fmt_num(m.J, 4), "Percentil": fmt_num(m.percentile, 1),
            "Efic. relativa": fmt_num(er, 2) if s.mode == "DBC_FIXED" and er and math.isfinite(er) else "–",
            "Vizinhos iguais": "–" if m.same_neighbor_pairs is None else f"{m.same_neighbor_pairs}/{m.total_neighbor_pairs}",
            "": "⭐ recomendado" if s.key == res.recommended else "",
        })
    return pd.DataFrame(rows)


def _rand_df(ds, r):
    order = sorted(range(len(ds.plots)), key=lambda i: _natural_key(ds.plots[i].id))
    out = []
    for i in order:
        p = ds.plots[i]
        row = {"Parcela": p.id, "Linha": p.row, "Coluna": p.col, "Bloco (proposto)": r.proposed.block[i], "Tratamento (proposto)": r.proposed.trt[i]}
        if r.original:
            row["Bloco original"] = r.original.block[i]
            row["Tratamento original"] = r.original.trt[i]
        row.update({c: p.cov.get(c) for c in ds.covariate_names})
        out.append(row)
    return pd.DataFrame(out)


def _metric_df(rows, has_orig):
    out = []
    for x in rows:
        d = {"Métrica": x.label}
        if has_orig:
            d["Original"] = fmt_metric(x.key, x.original)
        d.update({"Típica": fmt_metric(x.key, x.typical), "Proposta": fmt_metric(x.key, x.proposed), "Melhoria": fmt_improvement(x)})
        out.append(d)
    return pd.DataFrame(out)


def step_results():
    ds, res = ss.dataset, ss.results
    st.subheader("Resultados")
    st.caption(f"{len(res.scenarios)} cenários avaliados em {fmt_num(ss.get('results_time', 0), 1)} s.")
    st.dataframe(_scenario_table(res), use_container_width=True, hide_index=True)
    if res.rationale:
        st.markdown(f"**Por que esse cenário:** {res.rationale}")
    valid = [s for s in res.scenarios if s.result]
    if not valid:
        st.error("Nenhum cenário pôde ser gerado.")
        st.button("← Voltar", on_click=go, args=(2,))
        return
    keys = [s.key for s in valid]
    if ss.get("scenario_key") not in keys:
        ss.scenario_key = keys[0]
    sk = st.selectbox("Cenário exibido", keys, index=keys.index(ss.scenario_key),
                      format_func=lambda k: next(s.label for s in valid if s.key == k) + ("  ⭐ recomendado" if k == res.recommended else ""))
    ss.scenario_key = sk
    sc = next(s for s in valid if s.key == sk)
    r = sc.result
    mp, mb = r.metrics["proposed"], (r.metrics.get("original") or r.metrics["typical"])
    has_orig = r.original is not None
    before = r.original or r.typical
    before_label = "Original" if has_orig else "Casualização típica"
    band = score_band(mp.score)

    m = st.columns(4)
    m[0].metric("Escore de randomização", fmt_num(mp.score, 2), f"{'+' if mp.score >= mb.score else ''}{fmt_num(100 * (mp.score - mb.score), 1)} p.p. vs. {before_label.lower()}")
    m[1].metric("Faixa", band[1], help=band[2], delta_color="off")
    m[2].metric("Desbalanço J", fmt_num(mp.J, 3), f"{fmt_num(100 * (mb.J - mp.J) / mb.J, 1)}% menor" if mb.J > 0 else None)
    m[3].metric("Melhor que", f"{fmt_num(100 - (100 if mp.percentile is None else mp.percentile), 1)}%", "das casualizações aleatórias", delta_color="off")
    st.success(r.recommendation)
    for w in dict.fromkeys(r.warnings):
        st.warning(w)

    # downloads
    dl = ss.setdefault("downloads", {})
    if sk not in dl:
        with st.spinner("Preparando relatório e croqui…"):
            df = _rand_df(ds, r)
            csv = df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")
            dl[sk] = {
                "pdf": report_pdf(ds, r, sc.label, res, ss.get("file_name")),
                "xlsx": croqui_xlsx(ds, r, sc.label, ss.get("file_name")),
                "csv": csv,
            }
    base = os.path.splitext(ss.get("file_name") or "dados")[0]
    d1, d2, d3 = st.columns(3)
    d1.download_button("📄 Relatório PDF", dl[sk]["pdf"], f"{base}_relatorio.pdf", "application/pdf", type="primary", use_container_width=True)
    d2.download_button("🗺️ Excel do croqui", dl[sk]["xlsx"], f"{base}_croqui.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary", use_container_width=True)
    d3.download_button("CSV da randomização", dl[sk]["csv"], f"{base}_randomizacao.csv", "text/csv", use_container_width=True)

    covs = [c.name for c in mp.per_cov]
    t_map, t_means, t_ref, t_met, t_rand = st.tabs(["Mapa de campo", "Médias por tratamento", "Distribuição de referência", "Métricas", "Randomização"])
    with t_map:
        cov = st.selectbox("Variável", covs, key="cov_map")
        values = [p.cov.get(cov) if p.cov.get(cov) is not None else float("nan") for p in ds.plots]
        st.caption("Cor = valor da avaliação prévia · T = tratamento · traço escuro = limite de bloco.")
        st.pyplot(charts.field_maps_figure(ds.plots, values, before, r.proposed, before_label, cov), use_container_width=False)
        st.pyplot(charts.strip_figure(r.treatments, before.trt, r.proposed.trt, values, before_label, cov), use_container_width=True)
    with t_means:
        cov2 = st.selectbox("Variável", covs, key="cov_means")
        values = [p.cov.get(cov2) if p.cov.get(cov2) is not None else float("nan") for p in ds.plots]
        fin = [v for v in values if math.isfinite(v)]
        gm = sum(fin) / len(fin)
        sd = math.sqrt(sum((v - gm) ** 2 for v in fin) / max(1, len(fin) - 1))

        def means(trt):
            o = []
            for t in r.treatments:
                v = [values[i] for i in range(len(values)) if trt[i] == t and math.isfinite(values[i])]
                o.append(sum(v) / len(v) if v else float("nan"))
            return o

        st.pyplot(charts.means_figure(r.treatments, means(before.trt), means(r.proposed.trt), before_label, gm, sd), use_container_width=True)
        tbl = pd.DataFrame({"Tratamento": [f"T{t}" for t in r.treatments], before_label: [round(x, 3) for x in means(before.trt)],
                            "Proposta": [round(x, 3) for x in means(r.proposed.trt)]})
        st.dataframe(tbl, hide_index=True)
    with t_ref:
        markers = [("Proposta", mp.J, charts.C_PROP), ("Típica", r.metrics["typical"].J, "#9e9e9e")]
        if r.metrics.get("original"):
            markers.append(("Original", r.metrics["original"].J, charts.C_BASE))
        st.caption(f"Desbalanço J de {len(r.reference['proposed'])} casualizações aleatórias do mesmo delineamento.")
        st.pyplot(charts.reference_figure(r.reference["proposed"], markers), use_container_width=True)
    with t_met:
        summary = [x for x in r.improvements if not x.covariate]
        st.dataframe(_metric_df(summary, has_orig), hide_index=True, use_container_width=True)
        fig = charts.improvement_figure([x for x in summary if x.unit == "pct" and x.key != "er"], before_label)
        if fig is not None:
            st.pyplot(fig, use_container_width=True)
        cov3 = st.selectbox("Métricas por variável", covs, key="cov_met")
        st.dataframe(_metric_df([x for x in r.improvements if x.covariate == cov3], has_orig), hide_index=True, use_container_width=True)
    with t_rand:
        st.dataframe(_rand_df(ds, r), hide_index=True, use_container_width=True)

    st.divider()
    b1, b2 = st.columns([1, 6])
    b1.button("← Configuração", on_click=go, args=(2,))
    if b2.button("Recomeçar com outros dados"):
        for k in list(ss.keys()):
            del ss[k]
        st.rerun()


# ---------------------------------------------------------------- páginas


def page_tool():
    st.title("🎲 Smart Randomizer")
    st.caption("Otimiza a casualização dos tratamentos às parcelas usando a avaliação prévia do ensaio (DIC e DBC).")
    avail = [True, bool(ss.get("tables")), "dataset" in ss, "results" in ss]
    cols = st.columns(len(STEPS))
    for i, (c, name) in enumerate(zip(cols, STEPS)):
        cur = ss.step == i
        c.button(name, key=f"nav_{i}", disabled=not avail[i], type="primary" if cur else "secondary", use_container_width=True, on_click=go, args=(i,))
    if not avail[ss.step]:
        ss.step = max(i for i, a in enumerate(avail) if a)
    [step_data, step_columns, step_config, step_results][ss.step]()


def page_docs():
    with open(os.path.join(HERE, "docs.md"), encoding="utf-8") as f:
        st.markdown(f.read())


page = st.sidebar.radio("Navegação", ["Ferramenta", "Documentação"], label_visibility="collapsed")
st.sidebar.caption("Smart Randomizer · versão Streamlit\n\nOs dados não são gravados: ficam apenas na sessão.")
if page == "Ferramenta":
    page_tool()
else:
    page_docs()
