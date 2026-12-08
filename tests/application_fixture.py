"""Test-only fixture. Production entrypoint never imports this module."""
from uuid import UUID

from src.application.api import app, sleeper, warehouse
from src.application.data import POSITIONS

RUN = str(UUID(int=100))
SCORING = str(UUID(int=101))
PICK_RUN = str(UUID(int=102))
IDS = [str(UUID(int=i+1)) for i in range(30)]
CONFIG = dict(player_run_id=RUN,scoring_settings_id=SCORING,pick_run_id=PICK_RUN,pick_status="current",
              season_id=2026,cutoff_week=12,published_at="2026-12-02T00:00:00Z",teams=2,league_id="100",
              slots=["D/ST","K","QB","SUPER_FLEX"],scoring={"rec":1,"bonus_rec_te":1},
              models=["fixture-only"],anchor=100)

def fixture_snapshot():
    assets={}
    for i,aid in enumerate(IDS):
        pos=POSITIONS[i%6]
        assets[aid]=dict(asset_id=aid,player_id=aid if pos!="D/ST" else None,
                          team_id=aid if pos=="D/ST" else None,name=f"Fixture {pos} {i+1:02}",
                          team=("BUF","KC","ATL","CAR","DEN")[i//6] if pos=="D/ST" else "KC",
                          birth_date="2001-09-01",position=pos,overall_rank=i+1,position_rank=i//6+1,
                          value=100-i,trade_value=100-i,trade_eligible=True,
                          projections=[dict(horizon=h,target_season_id=2026+h,projected_points=100-i-h+(8 if i==0 else 0),
                                            replacement_points=50,model_version="fixture-only") for h in range(4)])
    picks={}
    for year in range(2027,2030):
        for mode,slot in (("exact",1),("exact",2),("round",0),("early",0),("mid",0),("late",0)):
            key=f"{year}-1-{slot}-{mode}"
            picks[key]=dict(id=key,draft_year=year,round_number=1,slot=slot,estimate=mode,
                            expected_points=110,seasons_valued=2030-year,raw_value=30,trade_value=30,
                            method="nfl_draft_capital_proxy",sample_count=100,
                            slot_distribution=[{"slot": s} for s in ([1] if mode=="early" else [2] if mode=="late" else [1,2])])
    return dict(profile=CONFIG.copy(),assets=assets,picks=picks)


class FixtureWarehouse:
    def snapshot(self):
        return fixture_snapshot()
    def scoring_profiles(self):
        return [dict(scoring_settings_id=SCORING, scoring=CONFIG["scoring"], league_id=CONFIG["league_id"],
                     teams=CONFIG["teams"], roster_positions=[*CONFIG["slots"],"BN"])]
    def history(self,asset,scoring,season):
        return [dict(week=1,game_id="fixture",calculated_points=10)]
    def usage(self,player_id,season,cutoff):
        return [dict(week=1,game_id="fixture",attempts=4,passing_yards=24,carries=1,rushing_yards=0,
                     targets=None,receptions=None,receiving_yards=None,target_share=None)]
    def model_evaluation(self, scoring, version):
        assert scoring == SCORING and version == "fixture-only"
        return {"training_through":2025, "manifest":{"selection":{"remaining_points/QB":"baseline"},
                "holdout_metrics":[{"target":"remaining_points","position":"QB","mae":20.0,"rmse":30.0,"r2":.42}]}}
    def sleeper_directory(self, ids):
        return {i: dict(full_name=f"Fixture {POSITIONS[(int(i)-1)%6]} {int(i):02}",
                        position=POSITIONS[(int(i)-1)%6], birth_date="2001-09-01")
                for i in ids if i.isdigit() and 1<=int(i)<=len(IDS)}
    def sleeper_mappings(self,ids):
        return {i:(IDS[int(i)-1],"matched") for i in ids if i.isdigit() and 1<=int(i)<=len(IDS)}
    def assert_current(self,snapshot,include_picks):
        return None
    def rows(self, table, select, filters, order, cap):
        assert table == "dim_game"
        teams = ("KC BUF ARI ATL BAL CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX LAC LAR "
                 "LV MIA MIN NE NO NYG NYJ PHI PIT SEA SF TB TEN WAS").split()
        return [dict(week=week,home_team_code=teams[i],away_team_code=teams[i+1])
                for week in range(1,19) for i in range(0,len(teams),2)]
    def by_ids(self,table,select,column,ids,filters,**options):
        if table=="fact_player_weekly_injuries":
            return [dict(player_id=IDS[0],report_status="questionable",retrieved_at="2026-12-01T00:00:00Z")] if IDS[0] in ids else []
        assert filters["scoring_settings_id"] == f"eq.{SCORING}"
        limit = int(filters.get("week", "lte.18").split(".")[-1])
        return [{column:key, "week":week, "calculated_points": 3*week%19-7+(i%4)}
                for i,key in enumerate(sorted(ids)) for week in range(1,limit+1)]


class FixtureSleeper:
    def directory(self):
        return {"BUF":dict(full_name="Fixture D/ST 06",position="DEF",team="BUF"),
                "KC":dict(full_name="Fixture D/ST 12",position="DEF",team="KC"),
                "91":dict(full_name="Fixture Reserve QB",position="QB",team="KC",injury_status="IR")}

    def get(self,path):
        if path=="state/nfl":
            return dict(season="2026",season_type="regular",week=13)
        if "/matchups/" in path:
            return [dict(roster_id=1,matchup_id=1,points=100.5,custom_points=None),
                    dict(roster_id=2,matchup_id=1,points=90,custom_points=101)]
        if path.endswith("/rosters"):
            rosters = [dict(roster_id=1,owner_id="owner1",players=["1","2","5","BUF"],starters=["1","0","5","BUF"]),
                       dict(roster_id=2,owner_id="owner2",players=["7","8","11","KC"],starters=["7","0","11","KC"])]
            if path == "league/101/rosters":
                rosters[0]["players"].append("91")
            return rosters
        if path.endswith("/users"):
            return [dict(user_id="owner1",display_name="East"),dict(user_id="owner2",display_name="West")]
        if path.endswith(("/drafts","/traded_picks")):
            return []
        if path.startswith("user/") and "/leagues/" not in path:
            return dict(user_id="owner1")
        league=dict(league_id="100", sport="nfl", season="2026", name="Fixture League",
                    total_rosters=2,roster_positions=["QB","SUPER_FLEX","K","DEF","BN"],
                    scoring_settings={"rec":1,"bonus_rec_te":1},
                    status="in_season",settings={"draft_rounds":1,"playoff_teams":2,"playoff_week_start":15,
                                                  "reserve_slots":0,"taxi_slots":0,"playoff_seed_type":0,"playoff_round_type":0,
                                                  "divisions":0,"league_average_match":0,"start_week":1})
        return [league] if "/leagues/" in path else league


def install_fixture():
    app.dependency_overrides[warehouse]=FixtureWarehouse
    app.dependency_overrides[sleeper]=FixtureSleeper


# An explicit test-only ASGI worker used by Playwright.
if __name__ == "application_fixture":
    install_fixture()
