import pandas as pd
import pytest

from src.draft.model import distributions, evaluate, format_for, mature_outcomes, observations, price, publication_precision, unique_selections, weights
from src.draft.sleeper import classification, map_picks, pages, read_history


def fixture():
    return {"teams":12,"rounds":2,"slots":["QB","RB","WR","TE","SUPER_FLEX"],
            "qb":"superflex","ppr":1,"te_premium":1}


def test_classification_mapping_and_pagination():
    rookie={"status":"complete","league_id":"a","settings":{"player_type":1}}
    assert classification(rookie)=="rookie"
    assert classification(dict(rookie,settings={"player_type":0}))=="all_players"
    assert classification(dict(rookie,league_id=None))=="excluded"
    assert classification(dict(rookie,settings={}))=="excluded"
    assert list(pages(lambda start,end:list(range(7))[start:start+2]))==list(range(7))
    picks=map_picks([{"source_player_id":"a"},{"source_player_id":"b"}],{"a":"canonical"})
    assert [(p["player_id"],p["mapping_status"]) for p in picks]==[("canonical","mapped"),(None,"unmapped")]


def test_sleeper_history_deduplicates_picks_and_excludes_startup():
    league={"season":"2026","sport":"nfl","previous_league_id":"old"}
    rookie={"league_id":"new","status":"complete","season":"2026","settings":{"player_type":1,"teams":3,"rounds":1},"type":"linear"}
    payload={"league/new":league,"league/old":dict(league,season="2025",previous_league_id=None),
             "league/new/drafts":[{"draft_id":"r"},{"draft_id":"r"}],"league/old/drafts":[{"draft_id":"s"}],
             "draft/r":rookie,"draft/s":dict(rookie,season="2025",league_id="old",settings={"player_type":0}),
             "draft/r/picks":[{"pick_no":1,"round":1,"player_id":"a"}]*2}
    _,drafts,picks,audit=read_history("new",payload.__getitem__)
    assert len(drafts)==len(picks)==1
    assert audit["duplicates"]==2
    assert audit["excluded"]=={"all_players":1}


def test_observed_zero_missing_and_censored_are_distinct():
    prospects=pd.DataFrame([dict(player_id="a",draft_year=2025,draft_pick=1,position="QB"),
                            dict(player_id="b",draft_year=2025,draft_pick=2,position="QB")])
    points=pd.DataFrame([dict(player_id="a",position="QB",points=200,games=10)]).set_index("player_id")
    observed,audit=observations(prospects,{2025:(points,{"QB":100})},2025,fixture())
    assert observed.games.tolist()==[10,0]
    assert observed.value.tolist()==[100,0]
    assert audit=={"censored_outcomes":4,"missing_outcomes":0}
    _,audit=observations(prospects,{},2025,fixture())
    assert audit["missing_outcomes"]==2


def test_format_distributions_and_calendar_discount():
    fmt=fixture()
    assert format_for({"total_teams":10,"roster_positions":["QB","TE","BN"]},{"rec":.5},3)["qb"]=="1QB"
    with pytest.raises(ValueError,match="Unsupported"):
        format_for({"total_teams":10,"roster_positions":["QB","UNKNOWN"]},{},3)
    assert [g for mode,_,g in distributions(10) if mode in ("early","mid","late")]==[
        [1,2,3,4],[5,6,7],[8,9,10]]
    manifest={"format":fmt,"selected":"local","observations":[
        dict(player_id=f"p{rank}",position="QB",age=age,rank=rank,points=100)
        for age in range(3) for rank in range(1,26)]}
    levels={year:{"QB":50} for year in (2027,2028,2029)}
    priced=price(manifest,2026,levels,.85)
    assert priced==price(manifest,2026,levels,.85)
    assert len(priced)==96
    first,last=priced[0],priced[-1]
    assert first["raw_value"]==pytest.approx(50*(.85+.85**2+.85**3))
    assert last["raw_value"]==pytest.approx(50*.85**3)
    assert first["seasons_valued"]==3 and last["seasons_valued"]==1
    anchor=60
    assert first["raw_value"]*100/anchor>100
    assert (first["raw_value"]+last["raw_value"])*100/anchor==pytest.approx(
        first["raw_value"]*100/anchor+last["raw_value"]*100/anchor)
    assert sum(p["probability"] for p in last["slot_distribution"])==pytest.approx(1)


def test_local_smoothing_and_rolling_validation():
    assert weights([1,2,12,20],1,12,"local")[0]>weights([1,2,12,20],1,12,"local")[1]
    data=pd.DataFrame([dict(draft_year=year,age=age,rank=rank,value=100-rank)
        for year in range(2005,2023) for age in range(3) for rank in range(1,25)])
    chosen,report=evaluate(data,2020,fixture())
    assert chosen=="local"
    assert report["local"]["mae"]<report["round"]["mae"]
    assert report["local"]["last_holdout"]==2020



def test_repeated_prospects_and_unmapped_selections():
    rows=pd.DataFrame([
        {"player_id":"a","draft_year":2024,"rank":3,"position":"QB"},
        {"player_id":"a","draft_year":2024,"rank":5,"position":"QB"},
        {"player_id":None,"draft_year":2024,"rank":8,"position":None},
        {"player_id":None,"draft_year":2024,"rank":9,"position":None},
    ])
    unique,mapped=unique_selections(rows)
    assert mapped==1
    assert unique[unique.player_id.eq("a")]["rank"].item()==4
    assert unique.player_id.isna().sum()==2


def test_outcomes_must_be_available_before_holdout_draft():
    rows=pd.DataFrame([dict(draft_year=year,age=age) for year in (2018,2019,2020,2021) for age in range(3)])
    assert mature_outcomes(rows,2021,0).draft_year.tolist()==[2018,2019,2020]
    assert mature_outcomes(rows,2021,1).draft_year.tolist()==[2018,2019]
    assert mature_outcomes(rows,2021,2).draft_year.tolist()==[2018]



def test_publication_precision_ignores_runner_float_noise():
    assert publication_precision(78.2345678901234) == publication_precision(78.2345678901235)
