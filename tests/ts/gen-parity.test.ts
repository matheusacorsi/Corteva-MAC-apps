/**
 * Fixtures de paridade: roda o motor TS (versão principal, Power Apps) em casos fixos e grava entradas e saídas em JSON.
 * Os testes Python (streamlit_app/tests/test_parity.py) exigem as mesmas sequências do gerador e os mesmos resultados.
 */
import { writeFileSync } from 'node:fs';
import { it } from 'vitest';
import { Rng } from '../../../src/core/rng';
import { buildCovMatrix } from '../../../src/core/covariates';
import { computeMetrics } from '../../../src/core/metrics';
import { runRandomizer, runScenarios } from '../../../src/core/runner';
import { buildGrid } from '../../../src/core/spatial';
import { DEFAULT_CONFIG, type Dataset, type RunConfig } from '../../../src/core/types';
import { syntheticField } from '../../../src/test/fixtures';

function numbered(seed: number, rows = 4, cols = 6, nT = 6): Dataset {
  const d = syntheticField({ rows, cols, nT, seed, noise: 1 });
  d.plots.forEach((p, i) => {
    p.id = String(p.row! * 100 + p.col!);
    // contagem assimétrica com reboleira, para exercitar a escala dupla
    p.cov.count = Math.max(0, Math.round((p.cov.count! - 40) * (i % 5 === 0 ? 3 : 0.6)));
  });
  return d;
}

const base = (extra: Partial<RunConfig>): RunConfig => ({
  ...DEFAULT_CONFIG,
  nReference: 600,
  nCandidates: 6,
  mode: 'DIC',
  covariates: [
    { name: 'count', weight: 1, transform: 'dual' },
    { name: 'ndvi', weight: 0.5 },
  ],
  ...extra,
});

const CASES: { name: string; data: () => Dataset; config: RunConfig }[] = [
  { name: 'scen_dbc', data: () => numbered(11), config: base({ mode: 'DBC_FIXED', fixFirstBlock: false }) },
  { name: 'dic_opt', data: () => numbered(3), config: base({ mode: 'DIC', fixFirstBlock: false }) },
  { name: 'dic_opt_fix', data: () => numbered(3), config: base({ mode: 'DIC', fixFirstBlock: true }) },
  { name: 'dbc_opt', data: () => numbered(4), config: base({ mode: 'DBC_FIXED', fixFirstBlock: false, seed: 777 }) },
  { name: 'dbc_opt_fix_lambda', data: () => numbered(5), config: base({ mode: 'DBC_FIXED', fixFirstBlock: true, adjacencyWeight: 0.3, seed: 99 }) },
  { name: 'dbc_rerand', data: () => numbered(6), config: base({ mode: 'DBC_FIXED', fixFirstBlock: false, method: 'rerandomization', acceptance: 0.05 }) },
  { name: 'dic_mahal', data: () => numbered(7), config: base({ mode: 'DIC', fixFirstBlock: false, criterion: 'mahalanobis', dispersionWeight: 0 }) },
  {
    name: 'dbc_checkmin',
    data: () => numbered(8),
    config: base({ mode: 'DBC_FIXED', fixFirstBlock: false, seed: 4242, checkMin: { enabled: true, trt: '2', variable: 'count', min: 3 } }),
  },
  {
    name: 'dic_no_trt',
    data: () => {
      const d = numbered(9);
      d.plots.forEach((p) => delete p.trt);
      return d;
    },
    config: base({ mode: 'DIC', fixFirstBlock: true, nTreatments: 6 }),
  },
];

const metricsJson = (m: ReturnType<typeof computeMetrics>) => ({
  J: m.J,
  jCov: m.jCov,
  score: m.score,
  percentile: m.percentile ?? null,
  same: m.sameNeighborPairs ?? null,
  perCov: m.perCov.map((c) => ({
    name: c.name,
    F: c.F,
    p: c.p,
    trtMeans: c.trtMeans,
    maxSmd: c.maxSmd,
    leveneF: c.leveneF,
    leveneP: c.leveneP,
    sdRatio: isFinite(c.sdRatio) ? c.sdRatio : null,
    r2Blocks: c.r2Blocks ?? null,
    er: c.er ?? null,
    moranResid: c.moranResid ?? null,
  })),
});

it.skipIf(!process.env.GEN_PARITY)('gera fixtures de paridade', () => {
  const rng = new Rng(12345);
  const rngSeq = Array.from({ length: 20 }, () => rng.next());
  const shuf = new Rng(7).shuffle(Array.from({ length: 10 }, (_, i) => i));
  const cases = CASES.map(({ name, data, config }) => {
    const d = data();
    const r = runRandomizer(d, config);
    // métricas de uma alocação dada (original), independentes do otimizador
    const cm = buildCovMatrix(d.plots, config.covariates);
    const grid = buildGrid(d.plots);
    return {
      name,
      data: d,
      config,
      result: {
        proposed: r.proposed,
        typical: r.typical,
        refFirst: r.reference.proposed.slice(0, 5),
        refLast: r.reference.proposed.slice(-5),
        refLen: r.reference.proposed.length,
        poolSize: r.poolSize,
        threshold: r.threshold,
        proposedMetrics: metricsJson(r.metrics.proposed),
        typicalMetrics: metricsJson(r.metrics.typical),
        originalMetrics: r.metrics.original ? metricsJson(r.metrics.original) : null,
        checkMin: r.checkMin ?? null,
        nWarnings: r.warnings.length,
      },
      gridPairs: grid?.nPairs ?? null,
      cmNames: cm.names,
    };
  });
  const sc = runScenarios(numbered(11), base({ fixFirstBlock: true }));
  const scenarios = {
    data: numbered(11),
    config: base({ fixFirstBlock: true }),
    keys: sc.scenarios.map((s) => s.key),
    errors: sc.scenarios.map((s) => s.error),
    recommended: sc.recommended,
    proposed: sc.scenarios.map((s) => s.result?.proposed.trt ?? null),
  };
  writeFileSync('streamlit_app/tests/fixtures/parity.json', JSON.stringify({ rngSeq, shuf, cases, scenarios }, null, 1));
});
