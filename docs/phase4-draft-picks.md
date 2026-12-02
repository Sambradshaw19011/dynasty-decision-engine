# Phase 4.1 dynasty rookie draft pick valuation

## Sources and coverage

The configured Sleeper league links its 2026 season to 2025. Its completed
2026 rookie-only draft had 60 distinct picks and 60 prospects, 12 picks in each
of five rounds and one at each exact slot. The draft's player pool setting was
1 (rookie-only). The 2025 all-player startup had 288 selections and was excluded.
There were 57 mapped prospects (95%), three unmapped, zero duplicates and zero
drafts with missing settings. The imported format was 12-team superflex,
full PPR and one bonus point per TE reception. Ingestion uses bounded API
retries, a per-run response cache and canonical-key upserts. Personal data
and ambiguous draft pools are excluded.

The available Sleeper endpoints require league or draft IDs. Public ADP
pages were reviewed, with no verified reusable pick-level dataset containing
completed outcomes in the configured format. The one imported fantasy rookie
class has zero completed NFL outcomes through 2025. All 180 possible first-three-year
outcomes are right-censored. [Sleeper API](https://docs.sleeper.com/) ·
[Fantasy Orphans](https://www.fantasyorphans.com/rookie-draft-adp) ·
[FootballADP](https://footballadp.com/home) ·
[FantasyPros](https://www.fantasypros.com/nfl/adp/rookies.php)

## Provisional model and evaluation

The proxy ranks QB, RB, WR, TE and K prospects within each NFL class by
actual NFL draft capital. The rank is a proxy for a generic fantasy slot.
It cannot measure fantasy draft preferences, superflex QB inflation or
undrafted-player slot rates. Actual fantasy selections, including mapped
undrafted players, remain eligible for empirical analysis as outcomes
complete. Repeated mapped fantasy selections are collapsed to one
prospect-year for outcome analysis.

The training set includes 1,667 prospects and 4,746 complete NFL outcome
rows from 2005–2025 under the current league scoring configuration.
There were 1,136 zero-game outcomes and 255 right-censored outcomes.
An absent stat line counts as zero realized production after canonical
season coverage passes. Unmapped player identities and missing seasons
remain unknown. Analysis computes games, points, PPG, positional finishes
and points above replacement. Replacement is the highest scoring player
left at each position after filling the league's starter slots. A starter
exceeds replacement, an elite result also finishes in the positional top
half of league size, and a bust season has zero positive value over replacement.

The model compared a mean within each round with a Gaussian-weighted
local mean, with bandwidth one-third of league size and support up to one
round away. The selected curve does not enforce monotonicity. Rolling
holdouts cover 2014–2025. Training outcomes must end before the holdout
draft year. Errors are in historical fantasy points above replacement.

| Candidate | Holdout rows | MAE | RMSE | Bias | Mean Spearman |
| --- | ---: | ---: | ---: | ---: | ---: |
| Round mean | 1,188 | 26.67 | 42.98 | -3.15 | 0.367 |
| Local mean, selected | 1,188 | 26.24 | 42.79 | -3.80 | 0.385 |

These are comparable validation results on the NFL capital proxy.
The sample supports no empirical fantasy-slot calibration or calibrated
prediction intervals. Published counts are distinct contributing prospects.
The private method registry stores the content checksum, observations,
configuration, feature definition, cutoff, dependencies and metrics.

## League, calendar and common scale

The launch profile uses current 12-team, three-round settings. The completed
historical draft retains its five actual rounds. Each of 2027–2029 has exactly
36 picks and 12 range estimates (round, early, middle and late for each round).
Unknown slots use uniform probability over their documented support. Early,
middle and late partition slots into contiguous thirds, with extra slots
assigned to earlier thirds. The three draft years contribute three, two and
one seasons respectively within the player forecast calendar. Later picks
are unpriced. The engine uses a separate trained configuration per league
scoring and lineup profile. Unsupported lineup slots, invalid league size,
format mismatches and insufficient historical starter depth stop publication.
D/ST is a team asset and has no rookie prospect pool.

Every outcome is valued above the position's replacement in the applicable
future player forecast season, averaged and discounted to the player run
origin using the exact player-run annual factor (0.85 at launch). Trade value
is 100 times raw value divided by the player run's maximum raw value, with
values above 100 preserved. A generic pick represents access to a class.
Count that asset once when a specific prospect is selected.

The launch anchor was 624.825651 from player run
6067857b-46a0-4986-af97-48481674d0a4. The 2027 1.03 was 28.67 versus
Kyren Williams at 28.44. The 2027 1.03 plus 1.09 was 50.50 versus Puka
Nacua at 49.27. These are modeled values on one linked publication scale.

## Operations

Run python -m src.draft.pipeline followed by ingest, train, or publish using
server-side warehouse credentials. Optional flags select the scoring ID
and require an expected player run. The Weekly D/ST Refresh workflow also
exposes picks-ingest, picks-train, picks-publish and picks-initialize. Weekly
revaluation reads the saved model and cached current league settings after
player publication. Refresh ingestion and training when league settings or
the scoring profile change.

Migrations 009 and 010 create private source, method, run and valuation tables
and enforce atomic publication and slot distribution validity. Use
v_current_draft_pick_valuations from a server-side connection. Filter by
scoring_settings_id, player_run_id and is_stale = false before comparing any
trade legs. Publication verifies ancestry using the same scoring-config
transaction lock as Phase 3 and calculates the anchor inside the database.
Prior pick rows become stale when the player pointer moves. Failed publication
preserves the last successful pick run. Launch verification found 144 rows
and zero stale rows. [Initialization run](https://github.com/Sambradshaw19011/dynasty-decision-engine/actions/runs/46967312554)

For SQL regression tests, apply tests/sql/phase4_draft_fixture.sql, migrations
009 and 010, and tests/sql/phase4_draft_publication.sql in order to a disposable
PostgreSQL database with ON_ERROR_STOP.
