"""Conservative four-profile ranking, with no additional survey requests."""
import json
import re
from collections import defaultdict
import numpy as np
import pandas as pd

PROFILES = {
    "physical": "trig_tde_sara_physical",
    "wise": "trig_tde_sara_wise",
    "atat": "trig_tde_sara_atat",
    "bhrf": "trig_tde_sara_bhrf",
}
MODELS = {"lc_classifier_atat_forced_phot": "atat",
          "lc_classifier_bhrf_forced_phot": "bhrf"}
def norm(x):
    return re.sub(r"[^A-Z0-9]", "", str(x).upper())

def assess(target, config, selected_ml_records, truth, number):
    payload = target.get("ml_probabilities", "[]")
    try:
        records = json.loads(payload) if isinstance(payload, str) else payload
    except (ValueError, TypeError):
        records = []
    groups = defaultdict(list)
    for record in selected_ml_records(records if isinstance(records, list) else [], config):
        name = str(record.get("classifier_name", record.get("classifier", ""))).casefold().replace("(beta)", "").strip()
        model = MODELS.get(name)
        native = str(record.get("native_key") or "")
        if model and native:
            groups[(native, model)].append(record)
    stars = {norm(x) for x in config["ml"]["stellar_classes"]}
    agns = {"AGN", "QSO", "QUASAR", "BLLAC", "BLAZAR", "SEYFERT"}
    td = {"TDE", "TIDALDISRUPTIONEVENT"}
    valid, failures, used = {}, [], []
    for (native, model), group in groups.items():
        # Do not combine stale and fresh probabilities, different native
        # counterparts, conditional models or conflicting duplicate labels.
        if any(truth(r.get("cache_stale")) for r in group):
            failures.append(f"{native}:{model}:stale")
            continue
        values = {}
        bad = False
        for rec in group:
            label = norm(rec.get("class_name", rec.get("class", "")))
            p = number(rec.get("probability"))
            if not label or not 0 <= p <= 1 or (label in values and not np.isclose(values[label], p)):
                bad = True
                break
            values[label] = p
        if bad or len(values) < 2 or not np.isclose(sum(values.values()), 1., atol=.02, rtol=0):
            failures.append(f"{native}:{model}:incomplete_or_conflicting")
            continue
        valid[(native, model)] = {
            "stellar": sum(v for k,v in values.items() if k in stars),
            "agn": sum(v for k,v in values.items() if k in agns),
            "tde": sum(v for k,v in values.items() if k in td) if any(k in td for k in values) else None,
            "version": str(group[0].get("classifier_version", ""))}
        used.extend(group)
    veto, single = [], []
    for native in sorted({n for n,_ in valid}):
        for category, threshold in (("stellar", config["ml"]["stellar_probability"]),
                                    ("agn", config["ml"]["contaminant_probability"])):
            votes = [(model, valid[(native,model)][category]) for model in ("atat","bhrf")
                     if (native,model) in valid and valid[(native,model)][category] > threshold]
            if len(votes) == 2:
                veto.append(f"{native} {category}: " + ", ".join(f"{m}={p:.3f}" for m,p in votes))
            elif votes:
                single.append(f"{native} {category}: {votes[0][0]}={votes[0][1]:.3f}")
    probs = {}
    for model in ("atat", "bhrf"):
        p = [v["tde"] for (_,m),v in valid.items() if m == model and v["tde"] is not None]
        probs[f"ml_{model}_tde_probability"] = max(p) if p else np.nan
    all_tde = [p for p in probs.values() if np.isfinite(p)]
    return {**probs, "ml_veto": bool(veto), "ml_veto_detail": "; ".join(veto),
            "ml_consensus_flags": "; ".join(single + failures),
            "ml_model_evidence": json.dumps({f"{n}|{m}":v for (n,m),v in valid.items()}, sort_keys=True),
            "ml_tde_probability": max(all_tde) if all_tde else np.nan,
            "ml_tde_class_available": bool(all_tde), "ml_record_count": len(used),
            "ml_status": "available" if valid else "no_fresh_complete_ATAT_BHRF",
            "ml_used_classifiers": json.dumps(sorted({str(r.get("classifier_name", "")) + ":" + str(r.get("classifier_version", "")) for r in used}))}

def rerank(review, profile, config, ranked_provisional, truth):
    out = review.copy()
    out["selection_profile"] = profile
    if out.empty:
        return out
    r = config["ranking"]
    base = r["colour_weight"] * out.colour_score + r["rise_weight"] * out.rise_score + out.long_rise_bonus
    bonus = pd.Series(0., index=out.index)
    penalty = bonus.copy()
    if profile in ("atat","bhrf"):
        prob = pd.to_numeric(out[f"ml_{profile}_tde_probability"], errors="coerce")
        bonus = prob.fillna(0) * config["suite"]["tde_bonus"]
        out["ml_tde_probability"] = prob
        out["ml_tde_class_available"] = prob.notna()
    else:
        out["ml_tde_probability"] = np.nan
        out["ml_tde_class_available"] = False
    if profile == "wise":
        penalty = out.get("wise_agn_match", pd.Series(False, index=out.index)).map(truth).astype(float) * config["suite"]["wise_penalty"]
    out["ml_tde_bonus"] = bonus
    out["wise_agn_penalty"] = penalty
    out["physical_score"] = base
    out["combined_score"] = base + bonus - penalty
    out["bonus_score"] = out.long_rise_bonus + bonus - penalty
    out["selection_reason"] = out.selection_reason + pd.Series([
        f"; profile={profile}; model TDE bonus={b:.3f}; WISE penalty={p:.3f}" for b,p in zip(bonus,penalty)], index=out.index)
    out["rank"] = pd.Series(pd.NA, index=out.index, dtype="Int64")
    out["merit"] = 0.
    assessed = ranked_provisional(out)
    assessed = assessed[assessed.rank_state.ne("pending_history")]
    out.loc[assessed.index,"rank"] = np.arange(1,len(assessed)+1)
    if len(assessed):
        out.loc[assessed.index,"merit"] = (len(assessed)-np.arange(len(assessed)))/len(assessed)
    return out
