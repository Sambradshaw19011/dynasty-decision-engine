# Demo script

Use the [README startup commands](../../README.md). Run the real server with approved warehouse credentials for a live demonstration. Use the synthetic Playwright captures when live upstream services are unavailable.

1. Open `/` and use **Connect a Sleeper league**. In the fixture use ID `100`. Select a league from the import results and point out the distinction between the selected Sleeper league and the active analytical publication.
2. Expand **Simulation settings**. Run 100 trials for a quick demonstration, keep seed 42, and select a bracket only when it matches the league. Show actual records, projected wins, postseason uncertainty, league comparison and team strategy.
3. Open `/roster`, choose a roster and a forecast horizon. Review the optimized lineup, depth, age distribution, player links and draft capital.
4. Open `/trade`. Use either search field to show players, defenses and picks from the publication. Choose **Your team** and **Trade partner** to narrow the opposite receiving panel to each sending roster. Select search results to add them and click **Analyze trade impact**. Show model values, four-horizon starter impact, depth, age and capital. Expand **Final record and seed distributions** and generate recommendations. Load a suggested package into the builder when one is available.
5. Open `/rankings`, filter by position or player name, and inspect a player profile. Then open `/picks` and compare the heuristic and published estimates.
6. Open `/settings` and inspect canonical scoring rules and model lineage. Show an incompatible league warning if an authorized alternate league is available.

[Desktop and mobile captures](ui-refinement.md#screenshots) · [Acceptance evidence](completion-report.md)
