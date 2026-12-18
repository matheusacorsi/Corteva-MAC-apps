# Smart Randomizer — versão Streamlit

Versão **extra** do Smart Randomizer, para usuários **sem ARM** (ex.: parceiros externos).
A versão **principal** continua sendo o Power Apps Code App (pasta `src/` do projeto); novas funcionalidades
entram primeiro lá e depois são portadas para cá.

Diferenças em relação ao Power Apps:
- entrada só por planilha Excel/CSV (com modelo para download) ou dados colados do Excel — sem .dat/.dat0;
- sem a etapa de colunas/atributos do ARM;
- downloads: **relatório PDF**, **Excel do croqui** (grade colorida por tratamento) e CSV da randomização;
- só português.

## Rodar localmente

```bash
cd streamlit_app
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Testes: `python -m pytest tests` (a partir de `streamlit_app/`).

## Publicar no Streamlit Community Cloud

1. Crie um repositório no GitHub (privado ou público) contendo **o conteúdo desta pasta** na raiz
   (`app.py`, `requirements.txt`, `sr/`, `docs.md`, `.streamlit/`). A pasta `tests/` é opcional.
2. Em <https://share.streamlit.io>, **Create app** → selecione o repositório, branch e `app.py` como arquivo principal.
3. Python 3.11+ (em *Advanced settings*). Publicar.
4. Para restringir o acesso, em *Settings → Sharing* convide os e-mails autorizados (apps de repositórios privados
   ficam privados por padrão).

> Os dados enviados pelos usuários passam pelos servidores do Streamlit durante a sessão (nada é gravado pelo app).
> Para dados sensíveis, rode localmente.

## Estrutura e correspondência com o motor TypeScript

| Python (`sr/`) | TypeScript (`src/`) |
|---|---|
| `core/rng.py` | `core/rng.ts` (mulberry32 idêntico) |
| `core/fdlibm.py` | `Math.exp` / `Math.log1p` do V8 (porta fdlibm, bit a bit) |
| `core/stats.py` | `core/stats.ts` |
| `core/covariates.py` | `core/covariates.ts` |
| `core/spatial.py` | `core/spatial.ts` |
| `core/allocate.py` | `core/optimize/allocate.ts` |
| `core/metrics.py` | `core/metrics.ts` |
| `core/runner.py` | `core/runner.ts` (sem DBC com novos blocos) |
| `io/table.py` | `io/genericTable.ts`, `io/plotNumbering.ts` |
| `io/paste.py` | `io/paste.ts` |
| `io/template.py` | `io/template.ts` (só PT) |
| `io/croqui_xlsx.py`, `io/report_pdf.py`, `charts.py` | — (exclusivos desta versão) |

**Paridade:** com os mesmos dados, configuração e semente, o Python gera **a mesma randomização** que o Power Apps
(as funções `exp`/`log1p` foram portadas do fdlibm para reproduzir o V8 bit a bit). `tests/test_parity.py`
verifica isso contra `tests/fixtures/parity.json`. Ao mudar o motor TS, regenere as fixtures a partir da raiz do projeto:

```bash
GEN_PARITY=1 npx vitest run --config streamlit_app/tests/ts/vitest.parity.config.ts
```

e porte a mudança para `sr/core/` até `pytest` voltar a passar.
