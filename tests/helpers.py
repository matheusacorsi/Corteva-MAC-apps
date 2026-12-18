"""Conversão das fixtures JSON (camelCase, geradas pelo motor TS) para os tipos Python."""

from sr.core.types import CheckMinConfig, CovariateSpec, Dataset, Plot, RunConfig


def dataset_from_json(d: dict) -> Dataset:
    plots = [Plot(id=p["id"], row=p.get("row"), col=p.get("col"), block=p.get("block"), trt=p.get("trt"), cov=dict(p["cov"])) for p in d["plots"]]
    return Dataset(plots, list(d["covariateNames"]), list(d.get("warnings") or []))


def config_from_json(c: dict) -> RunConfig:
    cm = c.get("checkMin")
    return RunConfig(
        mode=c["mode"],
        covariates=[CovariateSpec(x["name"], x["weight"], x.get("transform", "none")) for x in c["covariates"]],
        n_treatments=c.get("nTreatments"),
        seed=c["seed"],
        method=c["method"],
        acceptance=c["acceptance"],
        criterion=c["criterion"],
        dispersion_weight=c["dispersionWeight"],
        fix_first_block=c["fixFirstBlock"],
        n_reference=c["nReference"],
        n_candidates=c["nCandidates"],
        pool_fraction=c["poolFraction"],
        adjacency_weight=c["adjacencyWeight"],
        check_min=CheckMinConfig(cm["enabled"], cm["trt"], cm["variable"], cm["min"]) if cm else CheckMinConfig(),
    )
