"""Conservative five-profile ranking, with no additional survey requests."""
import json
import re
from collections import defaultdict
from datetime import date, timedelta
import numpy as np
import pandas as pd

from pathlib import Path
import yaml
import math


class _ProfileLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        values = super().construct_mapping(node, deep=deep)
        if len(values) != len(node.value):
            raise ValueError("Duplicate profile key")
        return values


def load_profiles(folder, saved=None):
    """Use the resolved snapshot for replay or read all five files at startup."""
    if saved is not None and (not isinstance(saved, dict) or set(saved) != set(PROFILES)):
        raise ValueError("Expected a saved configuration for each selector")
    result = {}
    for name in PROFILES:
        path = Path(folder)/name/"config.yaml"
        try:
            data = saved[name] if saved is not None else yaml.load(path.read_text(), Loader=_ProfileLoader)
        except (OSError, yaml.YAMLError, ValueError) as exc:
            raise ValueError(f"Cannot load {path}: {exc}") from exc
        keys = {"colour_weight","rise_weight"}
        if name in ("atat","bhrf"):
            keys.add("tde_bonus")
        if name == "wise":
            keys.add("wise_penalty")
        if name == "rise":
            keys.add("rise_rate")
        if not isinstance(data,dict) or set(data) != keys:
            raise ValueError(f"{path}: expected {sorted(keys)}")
        for key in keys - {"rise_rate"}:
            if type(data[key]) not in (float,int) or not 0 <= data[key] <= 1:
                raise ValueError(f"{path}: {key} must be between 0 and 1")
        if not math.isclose(data["colour_weight"]+data["rise_weight"],1.):
            raise ValueError(f"{path}: colour_weight and rise_weight must sum to 1")
        if name == "rise":
            rate = data["rise_rate"]
            required = {"min_detections","min_nights","window_days","min_significance",
                        "max_bonus","full_bonus_mag_per_day"}
            if not isinstance(rate,dict) or set(rate) != required:
                raise ValueError(f"{path}: expected rise_rate fields {sorted(required)}")
            for key, value in rate.items():
                if type(value) not in (int,float) or not math.isfinite(value) or value < 0:
                    raise ValueError(f"{path}: invalid {key}")
                if key != "max_bonus" and value == 0:
                    raise ValueError(f"{path}: {key} must be positive")
            if (type(rate["min_detections"]) is not int or type(rate["min_nights"]) is not int
                    or rate["min_nights"] < 3 or rate["min_detections"] < 3 or rate["max_bonus"] > 1):
                raise ValueError(f"{path}: fit requires at least three detections and three nights, max_bonus <= 1")
        result[name] = data
    return result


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
    shared_days = config["cuts"]["rise_window_days"]
    settings = config["profiles"]["rise"]["rise_rate"]
    evidence = _measure(raw, config, now, shared_days, settings)
    if settings["window_days"] != shared_days:
        alternate = _measure(raw, config, now, settings["window_days"], settings)
        for key in alternate:
            if key.startswith(("rate_", "brightening_")):
                evidence[key] = alternate[key]
    return evidence


def _measure(raw, config, now, window, settings):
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
    cutoff = now - window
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
        if len(t) < settings["min_detections"] or len(day) < settings["min_nights"]:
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
    first = np.fmin(first,ev.get("first_seen",np.nan))
    year = re.match(r"^(?:AT|SN)?\s*((?:19|20)\d{2})",str(target.get("tns_name","")),re.I)
    # An old TNS designation only withholds the discovery bonus.
    old_name = year and int(year[1]) < (date(1858,11,17)+timedelta(days=int(now-20))).year
    new = 0 <= now-first <= 20 and not old_name
    ongoing = phase in ("rising_now","possible_rise")
    early = (new and (ongoing or phase=="insufficient") and ev.get("has_colour",False)
             and 2 <= ev.get("n10",detections) <= 4 and ev.get("nights10",nights)>=2)
    rate = ev["brightening_mag_day"]
    settings = config["profiles"]["rise"]["rise_rate"]
    common = config["suite"]
    supported = (ongoing and ev["rate_fit_age_days"] <= fresh and ev["rate_near_high"]
                 and not ev["rate_recent_fade"] and rate >= settings["min_significance"]*ev["brightening_error"])
    parts = dict(early_bonus=common["early_bonus"] if early else 0.,
                 new_bonus=common["new_bonus"] if new else 0.,
                 rising_bonus=common["rising_bonus"] if ongoing else 0.,
                 reddening_penalty=common["reddening_penalty"] if ev.get("reddening_z",0)>=2 else 0.,
                 fading_penalty=(common["fading_penalty"] if phase=="fading" else
                                 common["possible_fade_penalty"] if phase in ("possible_fade","turning_over") else 0.),
                 limit_bonus=common["limit_bonus"] if ongoing and ev["prior_limit"] else 0.,
                 agn_penalty=common["agn_penalty"] if agn > config["ml"]["contaminant_probability"] else 0.,
                 variability_penalty=common["variability_penalty"] if ev["prior_variability"] or ev.get("repeated_activity") else 0.,
                 age_penalty=0., near_high_bonus=0.)
    adjustment = sum(-v if k.endswith("penalty") else v for k,v in parts.items())
    return {**ev, **parts, "max_ml_agn":agn, "shared_adjustment":adjustment,
            "rate_bonus":0., "rate_bonus_available":settings["max_bonus"]*min(1.,rate/settings["full_bonus_mag_per_day"]) if supported else 0.}


def rerank(review, profile, config, ranked_provisional, truth):
    out = review.copy()
    out["selection_profile"] = profile
    if out.empty:
        return out
    r = config["profiles"][profile]
    base = r["colour_weight"] * out.colour_score + r["rise_weight"] * out.rise_score + out.long_rise_bonus
    adj = out.get("shared_adjustment", pd.Series(0., index=out.index))
    base += adj
    bonus = pd.Series(0., index=out.index)
    rate = out.get("rate_bonus_available", bonus) if profile == "rise" else bonus.copy()
    out["rate_bonus"] = rate
    penalty = bonus.copy()
    if profile in ("atat","bhrf"):
        prob = pd.to_numeric(out[f"ml_{profile}_tde_probability"], errors="coerce")
        bonus = prob.fillna(0) * r["tde_bonus"]
        out["ml_tde_probability"] = prob
        out["ml_tde_class_available"] = prob.notna()
    else:
        out["ml_tde_probability"] = np.nan
        out["ml_tde_class_available"] = False
    if profile == "wise":
        penalty = out.get("wise_agn_match", pd.Series(False, index=out.index)).map(truth).astype(float) * r["wise_penalty"]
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

def nightly_features(raw, config, now):
    """Independent same-MJD-night colours and recent within-band trends."""
    cuts = config["cuts"]
    result = dict(n10=0, nights10=0, repeated_activity=False, rise_z=np.nan,
                  fade_z=np.nan, nightly_phase="insufficient", nightly_series="[]",
                  first_seen=np.nan)
    if raw.empty:
        return [], result
    valid = raw[raw.mjd.le(now) & ~raw.quality_bad & ~raw.is_limit_only
                & (raw.quality.isna() | raw.quality.ge(cuts["quality_min"]))
                & raw.fluxerr_ujy.gt(0) & np.isfinite(raw.flux_ujy)
                & np.isfinite(raw.fluxerr_ujy)]
    det = valid[valid.flux_ujy.ge(cuts["snr_min"]*valid.fluxerr_ujy)]
    if len(det):
        result["first_seen"] = det.mjd.min()
        recent = det[det.mjd.ge(now-10)]
        result["n10"] = len(set(zip(recent.band.str.split("-").str[0], recent.mjd.round(4))))
        result["nights10"] = int(np.floor(recent.mjd).nunique())
    usable = valid[valid.photometry_kind.isin(["difference","host_subtracted"])]
    if usable.empty:
        return [], result

    old = usable[usable.mjd.lt(now-90) &
                 usable.flux_ujy.ge(cuts["snr_min"]*usable.fluxerr_ujy)]
    for _,past in old.groupby(["survey","origin_object_id","band","reference_id"],dropna=False):
        days = np.unique(np.floor(past.mjd))
        if len(days)>=5 and days[-1]-days[0]>=180:
            result["repeated_activity"] = True
            break

    usable = usable[usable.mjd.ge(now-cuts["rise_window_days"])]
    colours, trends = [], []
    for (survey, obj), group in usable.groupby(["survey","origin_object_id"],dropna=False):
        bands = defaultdict(dict)
        for band, series in group.groupby("band"):
            # Average distinct visits across fields. A broker copy may lack
            # the reference ID present in the other report of the same visit.
            series = series.sort_values("fluxerr_ujy",kind="stable")
            for key in ("measurement_id","exposure_id"):
                if key in series:
                    ids = series[key].fillna("").astype(str)
                    series = series[ids.eq("") | ~ids.duplicated()]
            series = series.drop_duplicates("mjd").sort_values("mjd")
            t, flux, err = (series[k].to_numpy(float) for k in ("mjd","flux_ujy","fluxerr_ujy"))
            days, ix = np.unique(np.floor(t), return_inverse=True)
            w = 1/err**2
            total = np.bincount(ix, weights=w)
            f = np.bincount(ix, weights=w*flux)/total
            x = np.bincount(ix, weights=w*t)/total
            good = f*np.sqrt(total) >= cuts["snr_min"]
            x, f, total = x[good], f[good], total[good]
            m = 23.9-2.5*np.log10(f)
            e = np.hypot(.03, 1.085736/(f*np.sqrt(total)))
            bands[band] = dict(zip(days[good],zip(x,m,e)))
            recent = x >= now-12
            x,m,e = (a[recent][-4:] for a in (x,m,e))
            if len(x)<2 or now-x[-1]>10 or x[-1]-x[0]<cuts["min_recent_rise_span_days"]:
                continue
            w = 1/e**2
            dx = np.average(x,weights=w)-x
            z = np.sum(w*dx*m)/np.sqrt(np.sum(w*dx**2))
            fade = max((m[-1]-m[:-1])/np.hypot(e[-1],e[:-1]))
            trends.append(dict(survey=str(survey), band=str(band), object_id=str(obj),
                               nights=len(x), rise_z=float(z), fade_z=float(fade)))
        for pair,limit in cuts["blue_limits"].items():
            left,right = (bands[k] for k in pair.split("-"))
            values = []
            for night in sorted(left.keys() & right.keys()):
                a,b = left[night], right[night]
                dt = abs(a[0]-b[0])
                if dt <= cuts["colour_dt_days"]:
                    values.append(dict(survey=str(survey),pair=pair,colour=a[1]-b[1],
                                       error=np.hypot(a[2],b[2]),mjd=(a[0]+b[0])/2,
                                       dt=dt,limit=limit))
            if values:
                first,last = values[0],values[-1]
                last["reddening_z"] = (last["colour"]-first["colour"])/np.hypot(last["error"],first["error"])
                colours.append(last)
    if trends:
        z = sum(t["rise_z"] for t in trends)/np.sqrt(len(trends))
        fade = max(t["fade_z"] for t in trends)
        phase = "flat_or_near_peak"
        if z <= -cuts["trend_sigma"] or fade >= cuts["trend_sigma"]:
            phase = "fading"
        elif z <= -cuts["possible_rise_sigma"] or fade >= 1.5:
            phase = "possible_fade"
        elif z >= cuts["trend_sigma"] and fade < 1:
            phase = "rising_now"
        elif z >= cuts["possible_rise_sigma"] and fade < 1:
            phase = "possible_rise"
        result.update(rise_z=z,fade_z=fade,nightly_phase=phase,nightly_series=json.dumps(trends))
    return colours,result


def nightly_scores(colour, ev, phase):
    age = colour["rank_colour_age_days"]
    value = colour["rank_colour_value"]
    error = colour["rank_colour_error"]
    blue = .5
    if np.isfinite(value):
        margin = colour.get("rank_colour_limit",0.)-value
        blue += .5*math.erf(margin/(math.sqrt(2)*math.hypot(error,.1)))*math.exp(-age/10)
    z = ev["rise_z"] if np.isfinite(ev["rise_z"]) else 0.
    rise = .25+.65*math.tanh(max(z,0)/2.5)-.2*math.tanh(max(-z,0))
    if phase in ("fading","possible_fade","turning_over"):
        rise = .08
    return blue,rise
