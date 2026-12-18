"""Paridade com o motor TS (versão principal): mesmas sequências do gerador, mesmas alocações e métricas."""

import json
import math
from pathlib import Path

import pytest

from helpers import config_from_json, dataset_from_json
from sr.core.rng import Rng
from sr.core.runner import run_randomizer, run_scenarios

FIX = json.loads((Path(__file__).parent / "fixtures" / "parity.json").read_text(encoding="utf-8"))


def close(a, b, tol=1e-9):
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, float) and math.isinf(a):
        return a == b
    return abs(a - b) <= tol * max(1.0, abs(b))


def test_rng_sequence_and_shuffle():
    r = Rng(12345)
    assert [r.next() for _ in range(20)] == FIX["rngSeq"]
    assert Rng(7).shuffle(list(range(10))) == FIX["shuf"]


@pytest.mark.parametrize("case", FIX["cases"], ids=[c["name"] for c in FIX["cases"]])
def test_case(case):
    d = dataset_from_json(case["data"])
    cfg = config_from_json(case["config"])
    r = run_randomizer(d, cfg)
    exp = case["result"]
    assert r.reference["proposed"][:5] == exp["refFirst"]  # idêntico, não só próximo
    assert r.reference["proposed"][-5:] == exp["refLast"]
    assert len(r.reference["proposed"]) == exp["refLen"]
    assert r.pool_size == exp["poolSize"]
    assert r.typical.trt == exp["typical"]["trt"], "casualização típica difere"
    assert r.proposed.trt == exp["proposed"]["trt"], "randomização proposta difere"
    assert r.proposed.block == exp["proposed"]["block"]
    for key, m in (("proposedMetrics", r.metrics["proposed"]), ("typicalMetrics", r.metrics["typical"]), ("originalMetrics", r.metrics["original"])):
        e = exp[key]
        if e is None:
            assert m is None
            continue
        assert close(m.J, e["J"]) and close(m.j_cov, e["jCov"]) and close(m.score, e["score"])
        assert close(m.percentile, e["percentile"])
        assert m.same_neighbor_pairs == e["same"]
        for c, ec in zip(m.per_cov, e["perCov"]):
            assert c.name == ec["name"]
            for a, b in (("F", "F"), ("p", "p"), ("max_smd", "maxSmd"), ("levene_f", "leveneF"), ("levene_p", "leveneP"), ("r2_blocks", "r2Blocks"), ("er", "er"), ("moran_resid", "moranResid")):
                assert close(getattr(c, a), ec[b], 1e-7), f"{key}.{c.name}.{a}: {getattr(c, a)} vs {ec[b]}"
            sdr = c.sd_ratio if math.isfinite(c.sd_ratio) else None
            assert close(sdr, ec["sdRatio"], 1e-9)
            assert c.trt_means == pytest.approx(ec["trtMeans"], rel=1e-12)
    if exp["checkMin"]:
        cm = r.check_min
        assert cm.eligible == exp["checkMin"]["eligible"]
        assert close(cm.mean_check, exp["checkMin"]["meanCheck"])
    assert len(r.warnings) == exp["nWarnings"]


def test_scenarios():
    s = FIX["scenarios"]
    res = run_scenarios(dataset_from_json(s["data"]), config_from_json(s["config"]))
    assert [x.key for x in res.scenarios] == s["keys"]
    assert [x.error is not None for x in res.scenarios] == [e is not None for e in s["errors"]]
    assert res.recommended == s["recommended"]
    assert [x.result.proposed.trt if x.result else None for x in res.scenarios] == s["proposed"]
