# Proposed SRS v1.3 addendum

**Status: proposed for instructor approval.** The original SRS v1.2 remains the baseline. The project owner requested preservation of the existing draft valuation policy. Instructor approval of a specification deviation is pending.

## Rookie draft outcomes

Replace the empirical fantasy rookie outcome acceptance criteria for FR-014, FR-018 and FR-023 and the corresponding parts of §14, §16.1, §20 UC-004, §27 and §31.3/31.10 with this interim criterion.

> For the supported league and an active player publication, return exact and round-level rookie pick value, optionally show defensible slot scenarios, identify the method and sample, and document the lack of mature fantasy rookie outcomes. Once sufficiently mature comparable fantasy drafts are available, replace or benchmark the provisional method against them and report holdout accuracy and uncertainty.

The live draft-source audit was captured December 2, 2026 UTC. It records one 2026 rookie draft, 60 unique selections at five rounds by 12 slots, 57 mapped prospects, three unmapped prospects, zero duplicate selections and one excluded all-player startup. The current pick model was trained through 2025. All 180 first-three-season career windows for the 2026 fantasy class were right-censored at that training cutoff. Research examined the public Sleeper draft interface and the documented ADP sources. Those sources did not supply a suitable multi-year sample of comparable completed pick outcomes. [Phase 4 sources and model evaluation](phase4-draft-picks.md).

The published NFL draft-capital proxy uses completed NFL outcomes with replacement under the configured league profile. Within an NFL class, NFL draft order is a predictor of capital and eventual production. NFL order and actual fantasy slots are distinct fields. The proxy does not measure fantasy manager preferences, superflex QB inflation or undrafted player slot rates. Existing heuristic mode is a deterministic slot scenario. Published round estimates use uniform support over their documented slots. A slot-value range describes uncertainty about the selected slot. It provides no calibrated fantasy production interval.

Keep the existing valuation formulas and scoring/run linkage across draft, roster and trade views. Acceptance requires the draft selection screen, sample and methods disclosure, comparable player/pick scales and an explicit unavailable state for historical empirical outcomes. Approval record, date and conditions are pending.

## Physical storage clarification

Request approval to treat the §8 table names as conceptual entities when the application supplies equivalent validated grains through PostgreSQL views or versioned Parquet. Live public Sleeper ownership and hypothetical analysis results are retrieved or calculated on demand. Persisting hypothetical user trades and duplicating raw play/participation facts would change the current architecture; the database crosswalk identifies those gaps for instructor review.

The current release supplies position- and horizon-specific historical error indicators for season projections and a week-level outcome interval where the data supports it. Draft slot uncertainty and the historical reserve cut cohort are separately labeled. Individual season interval coverage remains a recorded limitation.
