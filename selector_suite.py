"""Conservative five-profile ranking, with no additional survey requests."""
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
    "rise": "trig_tde_sara_rise",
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


def rise_evidence(raw, config, now):
    """Photometric evidence only. Fit a single survey, band, object and reference."""
    out = dict(near_high=False, prior_limit=False, prior_variability=False,
               earliest_detection_mjd=np.nan, rate_fit_band="", rate_fit_series="",
               rate_fit_nights=0, rate_fit_detections=0, rate_fit_age_days=np.nan,
               brightening_mag_day=np.nan, brightening_error=np.nan,
               rate_near_high=False, rate_recent_fade=False)
    if raw.empty:
        return out
    c = config["cuts"]
    good = raw[raw.mjd.le(now) & raw.photometry_kind.isin(["difference","host_subtracted"])
               & ~raw.quality_bad & (raw.quality.isna() | raw.quality.ge(c["quality_min"]))]
    if good.empty:
        return out
    cutoff = now - c["rise_window_days"]
    best = None
    keys = ["survey","band","series_id","reference_id","origin_object_id"]
    for ids, group in good.groupby(keys, dropna=False, sort=True):
        det = group[~group.is_limit_only & np.isfinite(group.flux_ujy)
                    & np.isfinite(group.fluxerr_ujy) & group.fluxerr_ujy.gt(0)
                    & group.flux_ujy.ge(c["snr_min"]*group.fluxerr_ujy)]
        if det.empty:
            continue
        det = det.sort_values("mjd").drop_duplicates("mjd")
        out["earliest_detection_mjd"] = np.fmin(out["earliest_detection_mjd"], det.mjd.iloc[0])
        # Repeated significant reversals before this search window.
        past = det[det.mjd < cutoff]
        if len(past) >= 5:
            past = past.drop_duplicates("mjd").groupby(np.floor(past.mjd)).first()
            if len(past) >= 5 and past.index[-1]-past.index[0] >= 30:
                f = past.flux_ujy.to_numpy()
                e = past.fluxerr_ujy.to_numpy()
                df = np.diff(f)
                significant = np.abs(df) >= 3*np.hypot(e[1:],e[:-1])
                signs = np.sign(df[significant])
                if np.count_nonzero(np.diff(signs)) >= 3:
                    out["prior_variability"] = True
        d = det[det.mjd >= cutoff]
        if len(d) < 2:
            continue
        t = d.mjd.to_numpy()
        flux = d.flux_ujy.to_numpy()
        err = d.fluxerr_ujy.to_numpy()
        fresh = now-t[-1] <= c["max_current_mag_age_days"]
        # Independent nightly flux means, with a 0.03 mag error floor.
        day, ix = np.unique(np.floor(t), return_inverse=True)
        if len(day) < 2:
            continue
        w = 1/err**2
        norm = np.bincount(ix, weights=w)
        f = np.bincount(ix, weights=flux*w)/norm
        x = np.bincount(ix, weights=(t-now)*w)/norm
        m = 23.9-2.5*np.log10(f)
        sigma = np.hypot(1.085736/(f*np.sqrt(norm)), .03)
        near = bool(m[-1] < m.min()+.25 and m[-1] <= m.mean()+.05)
        falling = bool(m[-1]-m[-2] > 2*np.hypot(sigma[-1],sigma[-2]))
        if fresh and near and not falling:
            out["near_high"] = True
            limits = group[group.is_limit_only & group.upper_limit_sigma.ge(5)
                           & group.mjd.between(t[-1]-20,t[0]-.5)]
            if limits.limmag.gt(m[-1]+.5).any():
                out["prior_limit"] = True
        if len(t) < 4 or len(day) < 3:
            continue
        # Pick by coverage before measuring the slope.
        priority = (fresh, len(day), t[-1])
        if best is not None and priority <= best:
            continue
        best = priority
        weights = 1/sigma**2
        dx = np.average(x, weights=weights)-x
        dy = m-np.average(m, weights=weights)
        denom = np.sum(weights*dx**2)
        rate = np.sum(weights*dx*dy)/denom
        chi = np.sum(weights*(dy-rate*dx)**2)/(len(x)-2)
        out.update(rate_fit_band=str(ids[1]), rate_fit_series="|".join(map(str,ids)),
                   rate_fit_nights=len(day), rate_fit_detections=len(t),
                   rate_fit_age_days=now-t[-1], brightening_mag_day=rate,
                   brightening_error=np.sqrt(max(1.,chi)/denom),
                   rate_near_high=near, rate_recent_fade=falling)
    return out


def ranking_adjustments(ev, target, phase, detections, nights, age, ml, config, now, number):
    fresh = config["cuts"]["max_current_mag_age_days"]
    dates = [number(target.get(k)) for k in ("first_mjd","discovery_mjd")]
    dates.append(ev["earliest_detection_mjd"])
    first = min((v for v in dates if np.isfinite(v)), default=np.nan)
    agn = max((v["agn"] for v in json.loads(ml["ml_model_evidence"]).values()), default=np.nan)
    ongoing = phase not in ("fading","turning_over","mixed")
    early = (ongoing and 2 <= detections <= 4 and nights >= 2 and age <= fresh
             and 0 <= now-first <= 7 and not ev["prior_variability"])
    rate = ev["brightening_mag_day"]
    supported = (ongoing and ev["rate_fit_age_days"] <= fresh and ev["rate_near_high"]
                 and not ev["rate_recent_fade"] and rate >= 2*ev["brightening_error"])
    parts = dict(early_bonus=.06 if early else 0.,
                 near_high_bonus=.04 if ongoing and ev["near_high"] else 0.,
                 limit_bonus=.03 if ongoing and ev["prior_limit"] else 0.,
                 agn_penalty=.50 if agn > config["ml"]["contaminant_probability"] else 0.,
                 variability_penalty=.15 if ev["prior_variability"] else 0.,
                 age_penalty=.25 if age > fresh else 0.)
    adjustment = sum(-v if k.endswith("penalty") else v for k,v in parts.items())
    return {**ev, **parts, "max_ml_agn":agn, "shared_adjustment":adjustment,
            "rate_bonus":0., "rate_bonus_available":.30*min(1.,rate/.05) if supported else 0.}


def rerank(review, profile, config, ranked_provisional, truth):
    out = review.copy()
    out["selection_profile"] = profile
    if out.empty:
        return out
    r = config["ranking"]
    base = r["colour_weight"] * out.colour_score + r["rise_weight"] * out.rise_score + out.long_rise_bonus
    adj = out.get("shared_adjustment", pd.Series(0., index=out.index))
    base += adj
    bonus = pd.Series(0., index=out.index)
    rate = out.get("rate_bonus_available", bonus) if profile == "rise" else bonus.copy()
    out["rate_bonus"] = rate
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
    out["combined_score"] = base + bonus - penalty + rate
    out["bonus_score"] = out.long_rise_bonus + adj + bonus - penalty + rate
    out["selection_reason"] = out.selection_reason + pd.Series([
        f"; profile={profile}" + (f"; TDE bonus={b:.3f}" if b else "")
        + (f"; WISE penalty={p:.3f}" if p else "") + (f"; rate bonus={v:.3f}" if v else "")
        for b,p,v in zip(bonus,penalty,rate)], index=out.index)
    out["rank"] = pd.Series(pd.NA, index=out.index, dtype="Int64")
    out["merit"] = 0.
    assessed = ranked_provisional(out)
    assessed = assessed[assessed.rank_state.ne("pending_history")]
    out.loc[assessed.index,"rank"] = np.arange(1,len(assessed)+1)
    if len(assessed):
        out.loc[assessed.index,"merit"] = (len(assessed)-np.arange(len(assessed)))/len(assessed)
    return out
