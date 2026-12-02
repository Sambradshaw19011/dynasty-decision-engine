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
                          team_id=aid if pos=="D/ST" else None,name=f"Fixture {pos} {i+1:02}",team="BUF" if pos=="D/ST" else "KC",
                          birth_date="2001-09-01",position=pos,overall_rank=i+1,position_rank=i//6+1,
                          value=100-i,trade_value=100-i,trade_eligible=True,
                          projections=[dict(horizon=h,target_season_id=2026+h,projected_points=100-i-h,
                                            replacement_points=50,model_version="fixture-only") for h in range(4)])
    picks={}
    for year in range(2027,2030):
        for mode,slot in (("exact",1),("exact",2),("round",0),("early",0),("mid",0),("late",0)):
            key=f"{year}-1-{slot}-{mode}"
            picks[key]=dict(id=key,draft_year=year,round_number=1,slot=slot,estimate=mode,
                            expected_points=110,seasons_valued=2030-year,raw_value=30,trade_value=30,
                            method="nfl_draft_capital_proxy",sample_count=100)
    return dict(profile=CONFIG.copy(),assets=assets,picks=picks)


class FixtureWarehouse:
    def snapshot(self):
        return fixture_snapshot()
    def history(self,asset,scoring,season):
        return [dict(week=1,game_id="fixture",calculated_points=10)]
    def bridge(self,ids):
        return {i:IDS[int(i)-1] for i in ids if i.isdigit() and 1<=int(i)<=len(IDS)}
    def assert_current(self,snapshot,include_picks):
        return None


class FixtureSleeper:
    def get(self,path):
        if path.endswith("/rosters"):
            return [dict(roster_id=1,owner_id="owner1",players=["1","2","5","BUF"],starters=["1","5","BUF"]),
                    dict(roster_id=2,owner_id="owner2",players=["7","8","11","12"],starters=["7","11","12"])]
        if path.endswith("/users"):
            return [dict(user_id="owner1",display_name="East"),dict(user_id="owner2",display_name="West")]
        if path.endswith(("/drafts","/traded_picks")):
            return []
        if path.startswith("user/") and "/leagues/" not in path:
            return dict(user_id="owner1")
        league=dict(league_id="100", sport="nfl", season="2026", name="Fixture League",
                    total_rosters=2,roster_positions=["QB","SUPER_FLEX","K","DEF","BN"],
                    scoring_settings={"rec":1,"bonus_rec_te":1},settings={"draft_rounds":1})
        return [league] if "/leagues/" in path else league


def install_fixture():
    app.dependency_overrides[warehouse]=FixtureWarehouse
    app.dependency_overrides[sleeper]=FixtureSleeper


# An explicit test-only ASGI worker used by Playwright.
if __name__ == "application_fixture":
    install_fixture()
