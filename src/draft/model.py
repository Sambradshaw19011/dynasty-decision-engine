"""Chronological NFL draft capital proxy for generic fantasy rookie picks."""
import math

import numpy as np
import pandas as pd

from src.ml.valuation import LEAGUE_SLOTS, SPECIAL_SLOTS, POSITION_ALIASES, OTHER_SLOTS

POSITIONS = {"QB", "RB", "WR", "TE", "K"}


def format_for(league, scoring, rounds):
    slots = [POSITION_ALIASES.get(slot, slot) for slot in league["roster_positions"]]
    known = set(LEAGUE_SLOTS) | set(SPECIAL_SLOTS) | OTHER_SLOTS
    if set(slots)-known:
        raise ValueError("Unsupported league lineup slot")
    slots = [slot for slot in slots if slot in LEAGUE_SLOTS or slot in SPECIAL_SLOTS]
    if not 3 <= league["total_teams"] <= 32 or not 1 <= rounds <= 8:
        raise ValueError("Unsupported league size or rookie draft length")
    if "QB" not in slots:
        raise ValueError("League requires a supported QB lineup")
    return {"teams":league["total_teams"],"rounds":rounds,"slots":slots,
            "qb":"superflex" if "SUPER_FLEX" in slots or slots.count("QB")>1 else "1QB",
            "ppr":scoring.get("rec",0),"te_premium":scoring.get("bonus_rec_te",0)}


def replacement(annual, config):
    from scipy.optimize import linear_sum_assignment

    slots = {**LEAGUE_SLOTS, **SPECIAL_SLOTS}
    lineup = [slots[slot] & POSITIONS for slot in config["slots"] if slot in slots and slot != "D/ST"]
    pool = annual.sort_values("player_id")
    points = pool.points.to_numpy(float)
    eligible = np.array([pool.position.isin(slot) for slot in lineup * config["teams"]])
    _, placed = linear_sum_assignment(np.where(eligible,-points,np.inf))
    if len(placed) != len(eligible):
        raise ValueError("Historical season lacks lineup depth")
    free = pool.iloc[np.setdiff1d(np.arange(len(pool)),placed)]
    levels = free.groupby("position").points.max().clip(lower=0).to_dict()
    return {position:levels[position] for position in set.union(*lineup)}


def unique_selections(selections):
    """Retain unmapped rows for coverage and count each mapped outcome once."""
    unknown = selections.player_id.isna()
    mapped = (selections.loc[~unknown].groupby(["player_id", "draft_year"], as_index=False)
              .agg(rank=("rank", "mean"), position=("position", "first")))
    return pd.concat([mapped, selections.loc[unknown]], ignore_index=True), len(mapped)


def mature_outcomes(rows, year, age):
    return rows[rows.age.eq(age) & rows.draft_year.add(age).lt(year)]


def observations(prospects, annual, cutoff, config, *, ranks_are_proxy=True):
    """Use zero for absent production only in validated complete warehouse seasons."""
    if ranks_are_proxy:
        prospects = prospects.sort_values(["draft_year","draft_pick","player_id"]).copy()
        if prospects.duplicated(["draft_year","draft_pick"]).any():
            raise ValueError("Duplicate NFL draft capital")
        prospects["rank"] = prospects.groupby("draft_year").cumcount()+1
    rows, censored, missing = [], 0, 0
    for player in prospects.itertuples():
        for age in range(3):
            year = player.draft_year+age
            if year>cutoff:
                censored += 1
                continue
            if not player.player_id or year not in annual:
                missing += 1
                continue
            table, levels = annual[year]
            stats = table.loc[player.player_id] if player.player_id in table.index else None
            points = float(stats.points) if stats is not None else 0.
            games = int(stats.games) if stats is not None else 0
            position = stats.position if stats is not None else player.position
            level = levels.get(position)
            finish = int((table.loc[table.position.eq(position),"points"] > points).sum()+1) if games else None
            value = max(0.,points-level) if level is not None else 0.
            rows.append(dict(player_id=player.player_id,draft_year=player.draft_year,age=age,rank=player.rank,
                             position=position,points=points,games=games,ppg=points/games if games else None,
                             finish=finish,value=value,starter=value>0,
                             elite=finish is not None and finish<=max(1,config["teams"]//2) and value>0,
                             bust=value==0))
    return pd.DataFrame(rows), {"censored_outcomes":censored,"missing_outcomes":missing}


def weights(ranks, target, teams, mode):
    ranks = np.asarray(ranks)
    if mode=="round":
        w = ((ranks-1)//teams == (target-1)//teams).astype(float)
    else:
        w = np.exp(-.5*((ranks-target)/(teams/3))**2)
        w[np.abs(ranks-target)>teams] = 0
    if not w.any():
        raise ValueError(f"No comparable outcomes for slot {target}")
    return w


def evaluate(rows, through, config):
    result = []
    for year in range(max(2014,int(rows.draft_year.min())+5),through+1):
        for age in range(3):
            test = rows[rows.draft_year.eq(year) & rows.age.eq(age) & rows["rank"].le(config["teams"]*config["rounds"])]
            train = mature_outcomes(rows, year, age)
            if test.empty or train.empty:
                continue
            for mode in ("round","local"):
                predictions = {rank:np.average(train.value,weights=weights(train["rank"],rank,config["teams"],mode))
                               for rank in test["rank"].unique()}
                predicted = test["rank"].map(predictions)
                error = predicted-test.value
                correlation = predicted.rank().corr(test.value.rank()) if predicted.nunique()>1 and test.value.nunique()>1 else None
                result.append(dict(year=year,age=age,model=mode,n=len(test),mae=float(error.abs().mean()),
                                   mse=float(np.mean(error**2)),bias=float(error.mean()),spearman=correlation))
    if not result:
        raise ValueError("Insufficient chronological validation")
    evaluations = pd.DataFrame(result)
    summary = {}
    for name, sample in evaluations.groupby("model"):
        summary[name] = dict(mae=float(np.average(sample.mae,weights=sample.n)),
            rmse=math.sqrt(np.average(sample.mse,weights=sample.n)),bias=float(np.average(sample.bias,weights=sample.n)),
            spearman=float(sample.spearman.mean()) if sample.spearman.notna().any() else None,
            sample_count=int(sample.n.sum()),first_holdout=int(sample.year.min()),last_holdout=int(sample.year.max()))
    return min(summary,key=lambda name:summary[name]["mae"]),summary


def distributions(teams):
    slots = list(range(1,teams+1))
    thirds = np.array_split(slots,3)
    return [("exact",slot,[slot]) for slot in slots]+[("round",0,slots)]+[
        (label,0,group.tolist()) for label,group in zip(("early","mid","late"),thirds)]


def publication_precision(value):
    # Independent runners can differ in the lowest floating-point bits.
    return round(float(value), 9)


def price(manifest, season, levels, discount):
    config = manifest["format"]
    if not 0<discount<=1:
        raise ValueError("Invalid discount")
    history = pd.DataFrame(manifest["observations"])
    estimates=[]
    for year in range(season+1,season+4):
        ages = range(min(3,season+4-year))
        for rnd in range(1,config["rounds"]+1):
            exact={}
            for slot in range(1,config["teams"]+1):
                points,value,ids=0.,0.,set()
                rank=(rnd-1)*config["teams"]+slot
                for age in ages:
                    cohort=history[history.age.eq(age)]
                    w=weights(cohort["rank"],rank,config["teams"],manifest["selected"])
                    target=year+age
                    points += np.average(cohort.points,weights=w)
                    replacements=cohort.position.map(levels[target])
                    utility=(cohort.points-replacements).clip(lower=0).fillna(0)
                    value += np.average(utility,weights=w)*discount**(target-season)
                    ids.update(cohort.loc[w>0,"player_id"])
                exact[slot]=(points,value,ids)
            for mode,slot,support in distributions(config["teams"]):
                estimates.append(dict(draft_year=year,round_number=rnd,slot=slot,estimate=mode,
                    slot_distribution=[{"slot":s,"probability":1/len(support)} for s in support],
                    seasons_valued=len(ages),expected_points=publication_precision(np.mean([exact[s][0] for s in support])),
                    raw_value=publication_precision(np.mean([exact[s][1] for s in support])),
                    sample_count=len(set.union(*(exact[s][2] for s in support)))))
    return estimates
