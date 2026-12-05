import {
  StrictMode,
  useEffect,
  useState,
  type ReactNode,
  type FormEvent,
} from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Link,
  NavLink,
  Route,
  Routes,
  useParams,
  useSearchParams,
} from "react-router-dom";
import "./style.css";

type Profile = {
  player_run_id: string;
  pick_run_id: string | null;
  pick_status: string;
  scoring_settings_id: string;
  season_id: number;
  cutoff_week: number;
  published_at: string;
  league_id: string;
  teams: number;
  slots: string[];
  scoring: Record<string, number>;
  models: string[];
};
type Forecast = {
  horizon: number;
  target_season_id: number;
  projected_points: number | null;
  replacement_points: number | null;
  model_version: string;
};
type Asset = {
  asset_id: string;
  player_id: string | null;
  team_id: string | null;
  name: string;
  team: string;
  position: string;
  trade_value: number;
  overall_rank: number | null;
  position_rank: number;
  trade_eligible: boolean;
  projections: Forecast[];
};
type Pick = {
  id: string;
  draft_year: number;
  round_number: number;
  slot: number;
  estimate: string;
  trade_value: number;
  sample_count: number;
  expected_points: number | null;
  seasons_valued: number;
  method: string;
  value_range?: [number, number];
};
type OwnedPick = {
  id: string;
  year: number;
  round: number;
  slot: number | null;
  trade_value: number | null;
};
type Member = {
  source_id: string;
  asset_id: string | null;
  name: string;
  mapping: string;
  position: string | null;
  status: string;
  trade_value: number | null;
};
type Team = { id: number; name: string; division_name: string | null; members: Member[]; picks: OwnedPick[] };
type League = {
  id: string;
  name: string;
  compatible: boolean;
  differences: string[];
  teams: Team[];
  unknown_pick_ownership: number;
};
type Lineup = {
  horizon: number;
  year: number;
  points: number;
  filled: number;
  slots: number;
  league_rank?: number | null;
  ranked_teams?: number;
  starters: { slot: string; name: string | null; points: number | null }[];
};
type Report = {
  team_id: number;
  name: string;
  roster_value: number;
  unpriced_assets: number;
  priced_assets: number;
  draft_value: number | null;
  unpriced_picks: number;
  horizons: Lineup[];
  outlook: string;
  depth: {
    position: string;
    active: number;
    required: number;
    need: boolean;
    replacement_gaps: (number | null)[];
  }[];
  age_distribution: Record<string, number>;
};
type LeagueResult = {
  profile: Profile;
  league: League;
  analysis: { status: string; teams: Report[] };
};
type Page<T> = { profile: Profile; items: T[]; total: number };
type PickPage = Page<Pick> & {
  years: number[];
  rounds: number[];
  status: string;
  limitation: string;
};
type Scenario = "round" | "early" | "mid" | "late";
type Leg = {
  kind: "asset" | "pick";
  id: string;
  label: string;
  scenario?: Scenario;
};
type Trade = {
  side_a_value: number;
  side_b_value: number;
  difference: number;
  absolute_difference: number;
  imbalance: number;
  assessment: string;
  explanation: string;
  teams?: {
    before: Report;
    after: Report;
    starter_deltas: number[];
    context: string;
  }[];
};
const positions = ["QB", "RB", "WR", "TE", "K", "D/ST"];
const nav = [
  ["/", "Overview", "⌂"],
  ["/rankings", "Rankings", "☷"],
  ["/picks", "Draft picks", "◇"],
  ["/league", "League & rosters", "▦"],
  ["/trade", "Trade evaluator", "⇄"],
  ["/outlook", "Season outlook", "◷"],
  ["/settings", "Settings & sources", "⚙"],
];
const fmt = (n: number | null | undefined, d = 1) =>
  n == null
    ? "—"
    : new Intl.NumberFormat(undefined, {
        minimumFractionDigits: d,
        maximumFractionDigits: d,
      }).format(n);
const pickName = (p: Pick) =>
  [
    p.draft_year,
    p.slot
      ? p.round_number + "." + String(p.slot).padStart(2, "0")
      : "R" + p.round_number + " " + p.estimate,
  ].join(" ");
const period = (year: number, h: number) =>
  h === 0 ? "Rest of " + year : String(year + h);

async function api<T>(
  path: string,
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch("/api" + path, {
    signal,
    ...(body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {}),
  });
  const payload = await response.json();
  if (!response.ok)
    throw new Error(payload.error?.detail || "Request unavailable");
  return payload as T;
}
function useData<T>(path: string | null) {
  const [result, put] = useState<{
    path: string;
    data?: T;
    error?: string;
  } | null>(null);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    if (!path) return;
    const abort = new AbortController();
    api<T>(path, undefined, abort.signal)
      .then((data) => put({ path, data }))
      .catch((error) => {
        if (!abort.signal.aborted) put({ path, error: error.message });
      });
    return () => abort.abort();
  }, [path, attempt]);
  return {
    ...(result?.path === path ? result : {}),
    retry: () => {
      put(null);
      retry((v) => v + 1);
    },
  };
}
function State({ error, retry }: { error?: string; retry?: () => void }) {
  return (
    <div className="card state" role={error ? "alert" : "status"}>
      {error || "Loading publication…"}
      {error && retry && <button onClick={retry}>Retry</button>}
    </div>
  );
}
function Heading({
  title,
  sub,
  action,
}: {
  title: string;
  sub: string;
  action?: ReactNode;
}) {
  return (
    <header className="heading">
      <div>
        <h1>{title}</h1>
        <p>{sub}</p>
      </div>
      {action}
    </header>
  );
}
function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="card">
      <h2>{title}</h2>
      {children}
    </section>
  );
}
function Metric({
  label,
  value,
  note,
}: {
  label: string;
  value: ReactNode;
  note?: ReactNode;
}) {
  return (
    <div className="metric card">
      <div>{label}</div>
      <strong>{value}</strong>
      {note && <small>{note}</small>}
    </div>
  );
}
function Pos({ value }: { value: string | null }) {
  return (
    <span className={"position " + (value || "").replace("/", "")}>
      {value || "—"}
    </span>
  );
}
function Table({ heads, children }: { heads: string[]; children: ReactNode }) {
  return (
    <div className="table-wrap" tabIndex={0} aria-label="Scrollable table">
      <table>
        <thead>
          <tr>
            {heads.map((h) => (
              <th scope="col" key={h}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
function Chart({
  data,
  unit,
}: {
  data: { label: string; value: number | null }[];
  unit: string;
}) {
  if (!data.some((row) => row.value != null))
    return <p>No observations available.</p>;
  const high = Math.max(1, ...data.map((v) => Math.abs(v.value || 0)));
  return (
    <figure className="chart">
      <figcaption>{unit}</figcaption>
      <div className="bars">
        {data.map((v, i) => (
          <div key={i} className="bar-item">
            <span>{fmt(v.value)}</span>
            <div className="bar-track">
              <div
                className={v.value != null && v.value < 0 ? "negative" : ""}
                style={{ height: (Math.abs(v.value || 0) * 100) / high + "%" }}
              />
            </div>
            <small>{v.label}</small>
          </div>
        ))}
      </div>
    </figure>
  );
}
function ProfileLine({ profile }: { profile: Profile }) {
  return (
    <span>
      {profile.teams}-team ·{" "}
      {profile.slots.includes("SUPER_FLEX") ? "Superflex" : "1QB"} ·{" "}
      {profile.scoring.rec || 0} PPR
      {profile.scoring.bonus_rec_te ? " · TE premium" : ""}
    </span>
  );
}

function Importer({ active }: { active: string }) {
  const [mode, choose] = useState("league_id"),
    [input, set] = useState(""),
    [season, setSeason] = useState(""),
    [choices, show] = useState<{ id: string; name: string; season: string }[]>(
      [],
    );
  const [error, fail] = useState(""),
    [busy, working] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    fail("");
    show([]);
    working(true);
    try {
      const response = await api<{ items: typeof choices }>("/leagues/import", {
        [mode]: input.trim(),
        ...(mode === "username" && season ? { season: Number(season) } : {}),
      });
      show(response.items);
      if (!response.items.length)
        fail("No NFL leagues were found for that season.");
    } catch (e) {
      fail((e as Error).message);
    } finally {
      working(false);
    }
  }
  return (
    <Panel title="Connect a Sleeper league">
      <p>Import a public league for read-only roster and draft analysis.</p>
      <form className="filters" onSubmit={submit}>
        <label>
          Import by
          <select
            value={mode}
            onChange={(e) => {
              choose(e.target.value);
              set("");
            }}
          >
            <option value="league_id">League ID</option>
            <option value="username">Username</option>
          </select>
        </label>
        <label>
          {mode === "league_id" ? "League ID" : "Sleeper username"}
          <input
            required
            maxLength={32}
            value={input}
            onChange={(e) => set(e.target.value)}
          />
        </label>
        {mode === "username" && (
          <label>
            Season (optional)
            <input
              type="number"
              min="2005"
              max="2100"
              value={season}
              onChange={(e) => setSeason(e.target.value)}
            />
          </label>
        )}
        <button className="primary" disabled={busy}>
          {busy ? "Importing…" : "Find league"}
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
      {choices.map((c) => (
        <p key={c.id}>
          <Link to={"/league?id=" + c.id}>
            {c.name} · {c.season}
          </Link>
        </p>
      ))}
      <Link to={"/league?id=" + active}>Open launch league →</Link>
    </Panel>
  );
}
function Dashboard() {
  const profile = useData<{
    profile: Profile;
    counts: { assets: number; picks: number };
  }>("/profile");
  const leaders = useData<Page<Asset>>("/rankings?limit=5");
  const p = profile.data?.profile;
  const league = useData<LeagueResult>(
    p ? "/leagues/" + p.league_id + "/analysis" : null,
  );
  return (
    <>
      <Heading
        title="Dynasty overview"
        sub="Player values, rookie picks and roster outlook on one published scale."
        action={
          <Link className="button primary" to="/trade">
            Evaluate a trade →
          </Link>
        }
      />
      {!p || !profile.data ? (
        <State {...profile} />
      ) : (
        <>
          <div className="metrics">
            <Metric
              label="Player & team assets"
              value={profile.data.counts.assets}
              note="QB · RB · WR · TE · K · D/ST"
            />
            <Metric
              label="Draft estimates"
              value={profile.data.counts.picks}
              note={
                p.pick_status === "current"
                  ? "Exact and uncertain slots"
                  : p.pick_status
              }
            />
            <Metric
              label="Publication cutoff"
              value={"Week " + p.cutoff_week}
              note={<ProfileLine profile={p} />}
            />
          </div>
          <div className="grid">
            <Panel title="Top dynasty assets">
              {leaders.data ? (
                <Table heads={["Rank", "Asset", "Pos", "Value"]}>
                  {leaders.data.items.map((a) => (
                    <tr key={a.asset_id}>
                      <td>{a.overall_rank}</td>
                      <td>
                        <Link to={"/asset/" + a.asset_id}>{a.name}</Link>
                      </td>
                      <td>
                        <Pos value={a.position} />
                      </td>
                      <td className="value">{fmt(a.trade_value)}</td>
                    </tr>
                  ))}
                </Table>
              ) : (
                <State {...leaders} />
              )}
              <Link to="/rankings">View rankings →</Link>
            </Panel>
            <Panel title="Launch league outlook">
              {league.data ? (
                <>
                  <p>{league.data.league.name}</p>
                  <ul className="clean">
                    {league.data.analysis.teams
                      .slice()
                      .sort(
                        (a, b) =>
                          (a.horizons[0].league_rank ?? 99) -
                          (b.horizons[0].league_rank ?? 99),
                      )
                      .slice(0, 4)
                      .map((r) => (
                        <li key={r.team_id}>
                          <Link
                            to={
                              "/league?id=" +
                              p.league_id +
                              "&roster=" +
                              r.team_id
                            }
                          >
                            {r.name}
                          </Link>
                          <span>{fmt(r.horizons[0].points)} pts</span>
                        </li>
                      ))}
                  </ul>
                  <Link to={"/league?id=" + p.league_id}>
                    Analyze rosters →
                  </Link>
                </>
              ) : (
                <State {...league} />
              )}
            </Panel>
          </div>
          <Importer active={p.league_id} />
        </>
      )}
    </>
  );
}
function Rankings() {
  const [params, change] = useSearchParams();
  const query = params.get("search") || "",
    pos = params.get("pos") || "",
    team = params.get("team") || "",
    sort = params.get("sort") || "rank",
    offset = Number(params.get("offset") || 0),
    eligible = params.get("eligible") || "";
  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "offset") next.delete("offset");
    change(next, { replace: key === "search" });
  };
  const search = new URLSearchParams({
    search: query,
    sort,
    offset: String(offset),
    limit: "25",
    descending: String(["value", "h0", "h1", "h2", "h3"].includes(sort)),
  });
  if (pos) search.set("pos", pos);
  if (team) search.set("team", team);
  if (eligible) search.set("eligible", eligible);
  const data = useData<Page<Asset>>("/rankings?" + search);
  const teams = [
    "ARI",
    "ATL",
    "BAL",
    "BUF",
    "CAR",
    "CHI",
    "CIN",
    "CLE",
    "DAL",
    "DEN",
    "DET",
    "GB",
    "HOU",
    "IND",
    "JAX",
    "KC",
    "LAC",
    "LAR",
    "LV",
    "MIA",
    "MIN",
    "NE",
    "NO",
    "NYG",
    "NYJ",
    "PHI",
    "PIT",
    "SEA",
    "SF",
    "TB",
    "TEN",
    "WAS",
  ];
  return (
    <>
      <Heading
        title="Dynasty rankings"
        sub="Compare production and trade value across all six positions."
      />
      <Panel title="Asset rankings">
        <div className="filters">
          <label>
            Search assets
            <input
              placeholder="Player or team"
              value={query}
              onChange={(e) => set("search", e.target.value)}
            />
          </label>
          <label>
            Position
            <select
              aria-label="Position"
              value={pos}
              onChange={(e) => set("pos", e.target.value)}
            >
              <option value="">All positions</option>
              {positions.map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          </label>
          <label>
            Team
            <select value={team} onChange={(e) => set("team", e.target.value)}>
              <option value="">All teams</option>
              {teams.map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
          </label>
          <label>
            Eligibility
            <select
              value={eligible}
              onChange={(e) => set("eligible", e.target.value)}
            >
              <option value="">All assets</option>
              <option value="true">Eligible</option>
              <option value="false">Ineligible</option>
            </select>
          </label>
          <label>
            Sort by
            <select
              aria-label="Sort by"
              value={sort}
              onChange={(e) => set("sort", e.target.value)}
            >
              {[
                ["rank", "Overall rank"],
                ["value", "Trade value"],
                ["name", "Name"],
                ["position", "Position"],
                ["h0", "Rest of season"],
                ["h1", "Next season"],
                ["h2", "Year +2"],
                ["h3", "Year +3"],
              ].map(([id, label]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </div>
        {!data.data ? (
          <State {...data} />
        ) : (
          <>
            {data.data.items.length ? (
              <Table
                heads={[
                  "Rank",
                  "Asset",
                  "Position",
                  "Team",
                  "Value",
                  ...[0, 1, 2, 3].map((h) =>
                    period(data.data!.profile.season_id, h),
                  ),
                ]}
              >
                {data.data.items.map((a) => (
                  <tr key={a.asset_id}>
                    <td>{a.overall_rank ?? "—"}</td>
                    <td>
                      <Link to={"/asset/" + a.asset_id}>{a.name}</Link>
                      {!a.trade_eligible && <small>Ineligible</small>}
                    </td>
                    <td>
                      <Pos value={a.position} />
                    </td>
                    <td>{a.team || "—"}</td>
                    <td className="value">
                      {a.trade_eligible ? fmt(a.trade_value) : "—"}
                    </td>
                    {a.projections.map((p) => (
                      <td key={p.horizon}>{fmt(p.projected_points)}</td>
                    ))}
                  </tr>
                ))}
              </Table>
            ) : (
              <p>No assets match your filters.</p>
            )}
            <div className="pagination">
              <span>
                {data.data.total ? offset + 1 : 0}–
                {Math.min(offset + 25, data.data.total)} of {data.data.total}
              </span>
              <button
                disabled={!offset}
                onClick={() => set("offset", String(Math.max(0, offset - 25)))}
              >
                Previous
              </button>
              <button
                disabled={offset + 25 >= data.data.total}
                onClick={() => set("offset", String(offset + 25))}
              >
                Next
              </button>
            </div>
          </>
        )}
      </Panel>
    </>
  );
}
function AssetDetail() {
  const { id } = useParams();
  const [season, year] = useState("");
  const d = useData<{ profile: Profile; asset: Asset }>("/assets/" + id);
  const h = useData<{
    items: { week: number; calculated_points: number }[];
    total_points: number | null;
    season: number;
  }>("/assets/" + id + "/history" + (season ? "?season=" + season : ""));
  if (!d.data) return <State {...d} />;
  const a = d.data.asset,
    p = d.data.profile;
  return (
    <>
      <Link to="/rankings">← Rankings</Link>
      <Heading
        title={a.name}
        sub={[a.position, a.team, a.team_id ? "Team defense" : "Player"]
          .filter(Boolean)
          .join(" · ")}
        action={
          <Link className="button primary" to={"/trade?asset=" + a.asset_id}>
            Use in trade
          </Link>
        }
      />
      <div className="metrics">
        <Metric
          label="Trade value"
          value={a.trade_eligible ? fmt(a.trade_value) : "Ineligible"}
        />
        <Metric label="Overall rank" value={a.overall_rank ?? "—"} />
        <Metric label="Position rank" value={a.position_rank} />
      </div>
      {id && <PlayerRisk id={id} />}
      <div className="grid">
        <Panel title="Projected fantasy points">
          <Chart
            unit="Fantasy points"
            data={a.projections.map((v) => ({
              label: period(p.season_id, v.horizon),
              value: v.projected_points,
            }))}
          />
          <Table heads={["Horizon", "Points", "Replacement"]}>
            {a.projections.map((v) => (
              <tr key={v.horizon}>
                <td>{period(p.season_id, v.horizon)}</td>
                <td>{fmt(v.projected_points)}</td>
                <td>{fmt(v.replacement_points)}</td>
              </tr>
            ))}
          </Table>
          <details>
            <summary>Model lineage</summary>
            {a.projections.map((v) => (
              <p className="mono" key={v.horizon}>
                {period(p.season_id, v.horizon)} ·{" "}
                {v.model_version.slice(0, 12)}
              </p>
            ))}
          </details>
        </Panel>
        <Panel title="Historical fantasy scoring">
          <label>
            Season
            <select
              value={season || p.season_id}
              onChange={(e) => year(e.target.value)}
            >
              {Array.from(
                { length: p.season_id - 2004 },
                (_, i) => p.season_id - i,
              ).map((y) => (
                <option key={y}>{y}</option>
              ))}
            </select>
          </label>
          {h.data ? (
            <>
              <Chart
                unit="Fantasy points by recorded week"
                data={h.data.items.map((v) => ({
                  label: "W" + v.week,
                  value: Number(v.calculated_points),
                }))}
              />
              <p>
                Recorded total <strong>{fmt(h.data.total_points)}</strong>
              </p>
              <p className="muted">
                Weeks without a canonical scoring record are unavailable.
              </p>
            </>
          ) : (
            <State {...h} />
          )}
        </Panel>
      </div>
    </>
  );
}
function Picks() {
  const [year, Y] = useState(""),
    [round, R] = useState("1"),
    [estimate, E] = useState(""),
    [method, chooseMethod] = useState("published");
  const url = new URLSearchParams({ round, method });
  if (year) url.set("year", year);
  if (estimate) url.set("estimate", estimate);
  const data = useData<PickPage>("/draft-picks?" + url);
  const d = data.data;
  const chosen = year || String(d?.years[0] || "");
  const shown = d?.items.filter((p) => String(p.draft_year) === chosen) || [];
  const exact = shown.filter((p) => p.slot);
  return (
    <>
      <Heading
        title="Draft pick analyzer"
        sub="Compare exact rookie slots with uncertain round estimates."
      />
      <Panel title="Rookie capital">
        <div className="notice">
          {d?.limitation || "Unknown slots are uniform across their selected range."}
        </div>
        <div className="filters">
          <label>
            Pick valuation method
            <select value={method} onChange={(e) => chooseMethod(e.target.value)}>
              <option value="published">Published draft-capital proxy</option>
              <option value="heuristic">Heuristic rookie slot curve</option>
            </select>
          </label>
          <label>
            Draft year
            <select value={chosen} onChange={(e) => Y(e.target.value)}>
              {(d?.years || []).map((y) => (
                <option key={y}>{y}</option>
              ))}
            </select>
          </label>
          <label>
            Round
            <select value={round} onChange={(e) => R(e.target.value)}>
              {(d?.rounds || [1]).map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
          </label>
          <label>
            Estimate
            <select aria-label="Estimate" value={estimate} onChange={(e) => E(e.target.value)}>
              <option value="">All estimates</option>
              {["exact", "round", "early", "mid", "late"].map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          </label>
        </div>
        {!d ? (
          <State {...data} />
        ) : d.status !== "current" ? (
          <div role="status">
            Pick values are {d.status}. A matching publication is required.
          </div>
        ) : (
          <>
            {exact.length > 0 && (
              <Chart
                unit="Trade value by exact pick"
                data={exact.map((p) => ({
                  label: String(p.slot),
                  value: p.trade_value,
                }))}
              />
            )}
            {shown.length ? (
              <Table
                heads={[
                  "Pick",
                  "Estimate",
                  "Value",
                  ...(method === "heuristic" ? ["Slot value range"] : ["Expected points", "Seasons", "Samples"]),
                ]}
              >
                {shown.map((p) => (
                  <tr key={p.id}>
                    <td>{pickName(p)}</td>
                    <td>{p.estimate}</td>
                    <td className="value">{fmt(p.trade_value, 2)}</td>
                    {method === "heuristic" ? <td>{p.value_range?.map(value => fmt(value, 2)).join(" to ")}</td> : <>
                      <td>{fmt(p.expected_points)}</td>
                      <td>{p.seasons_valued}</td>
                      <td>{p.sample_count}</td>
                    </>}
                  </tr>
                ))}
              </Table>
            ) : (
              <p>No estimates for this selection.</p>
            )}
          </>
        )}
      </Panel>
    </>
  );
}
function LeaguePage() {
  const [params, change] = useSearchParams();
  const profile = useData<{ profile: Profile }>("/profile");
  const id = params.get("id") || profile.data?.profile.league_id;
  const data = useData<LeagueResult>(
    id ? "/leagues/" + id + "/analysis" : null,
  );
  const [h, H] = useState(0);
  const d = data.data,
    selected = Number(params.get("roster")) || d?.league.teams[0]?.id;
  const team = d?.league.teams.find((t) => t.id === selected),
    report = d?.analysis.teams.find((t) => t.team_id === selected);
  const divisions = new Map(d?.league.teams.map((t) => [t.id, t.division_name]));
  const showDivision = [...divisions.values()].some(Boolean);
  return (
    <>
      <Heading
        title="League & rosters"
        sub="Optimize starters, compare teams and review owned draft capital."
      />
      {profile.data && <Importer active={profile.data.profile.league_id} />}
      {!d ? (
        <State {...data} />
      ) : (
        <Panel title={d.league.name}>
          <div className={d.league.compatible ? "good notice" : "notice"}>
            {d.league.compatible
              ? "Compatible with the published valuation profile"
              : d.league.differences.join(" · ")}
          </div>
          <div className="filters">
            <label>
              Roster
              <select
                value={selected}
                onChange={(e) =>
                  change({ id: d.league.id, roster: e.target.value })
                }
              >
                {d.league.teams.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Forecast horizon
              <select value={h} onChange={(e) => H(Number(e.target.value))}>
                {[0, 1, 2, 3].map((i) => (
                  <option value={i} key={i}>
                    {period(d.profile.season_id, i)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {report && (
            <>
              <p>
                <Link to={"/trade?league=" + d.league.id}>
                  Evaluate a trade in this league →
                </Link>
              </p>
              <div className="metrics">
                <Metric
                  label="Priced roster value"
                  value={fmt(report.roster_value)}
                  note={report.unpriced_assets + " unavailable assets"}
                />
                <Metric
                  label="Optimized starter points"
                  value={fmt(report.horizons[h].points)}
                  note={
                    report.horizons[h].filled +
                    "/" +
                    report.horizons[h].slots +
                    " filled · " +
                    report.outlook
                  }
                />
                <Metric
                  label="Draft capital value"
                  value={fmt(report.draft_value)}
                  note={report.unpriced_picks + " unpriced picks"}
                />
              </div>
              <div className="grid">
                <Panel title="Optimized lineup">
                  <Table heads={["Slot", "Starter", "Points"]}>
                    {report.horizons[h].starters.map((s, i) => (
                      <tr key={i}>
                        <td>{s.slot}</td>
                        <td>{s.name || "Unfilled"}</td>
                        <td>{fmt(s.points)}</td>
                      </tr>
                    ))}
                  </Table>
                </Panel>
                <Panel title="League comparison">
                  <Table heads={["Roster", ...(showDivision ? ["Division"] : []), "Starter points", "Rank"]}>
                    {d.analysis.teams
                      .slice()
                      .sort(
                        (a, b) =>
                          (a.horizons[h].league_rank ?? 99) -
                          (b.horizons[h].league_rank ?? 99),
                      )
                      .map((r) => (
                        <tr key={r.team_id}>
                          <td>{r.name}</td>
                          {showDivision && <td>{divisions.get(r.team_id) || "—"}</td>}
                          <td>{fmt(r.horizons[h].points)}</td>
                          <td>{r.horizons[h].league_rank ?? "Incomplete"}</td>
                        </tr>
                      ))}
                  </Table>
                </Panel>
              </div>
              <div className="grid">
                <Panel title="Positional depth">
                  <Table
                    heads={[
                      "Position",
                      "Active",
                      "Fixed slots",
                      "Best vs. replacement",
                    ]}
                  >
                    {report.depth.map((a) => (
                      <tr key={a.position}>
                        <td>
                          <Pos value={a.position} />
                        </td>
                        <td>{a.active}</td>
                        <td>
                          {a.required}
                          {a.need ? " · need" : ""}
                        </td>
                        <td>{fmt(a.replacement_gaps[h])}</td>
                      </tr>
                    ))}
                  </Table>
                </Panel>
                <Panel title="Age distribution">
                  <Chart
                    unit="Players with known birth dates"
                    data={Object.entries(report.age_distribution).map(
                      ([label, value]) => ({ label, value }),
                    )}
                  />
                </Panel>
              </div>
            </>
          )}
          {team && (
            <div className="grid">
              <Panel title="Roster assets">
                <Table heads={["Asset", "Position", "Status", "Value"]}>
                  {team.members.map((m) => (
                    <tr key={m.source_id}>
                      <td>
                        {m.asset_id && m.mapping === "priced" ? (
                          <Link to={"/asset/" + m.asset_id}>{m.name}</Link>
                        ) : (
                          m.name
                        )}
                      </td>
                      <td>
                        <Pos value={m.position} />
                      </td>
                      <td>
                        {m.status}
                        {m.mapping !== "priced" ? " · " + m.mapping : ""}
                      </td>
                      <td>{fmt(m.trade_value)}</td>
                    </tr>
                  ))}
                </Table>
              </Panel>
              <Panel title="Owned draft picks">
                {d.league.unknown_pick_ownership > 0 && (
                  <p>Some pick ownership records could not be reconciled.</p>
                )}
                <Table heads={["Year", "Round", "Slot", "Value"]}>
                  {team.picks.map((p) => (
                    <tr key={p.id}>
                      <td>{p.year}</td>
                      <td>{p.round}</td>
                      <td>{p.slot ?? "Unknown"}</td>
                      <td>{fmt(p.trade_value)}</td>
                    </tr>
                  ))}
                </Table>
              </Panel>
            </div>
          )}
        </Panel>
      )}
    </>
  );
}
function Picker({
  side,
  team,
  add,
}: {
  side: string;
  team?: Team;
  add: (leg: Leg) => void;
}) {
  const [kind, K] = useState<"asset" | "pick">("asset"),
    [query, Q] = useState("");
  const data = useData<Page<Asset>>(
    team || kind !== "asset"
      ? null
      : "/assets?eligible=true&limit=15&search=" + encodeURIComponent(query),
  );
  const [year, Y] = useState(""),
    [round, R] = useState("1"),
    [scenario, S] = useState<Scenario>("round");
  const picks = useData<PickPage>(
    team || kind !== "pick"
      ? null
      : "/draft-picks?round=" + round + (year ? "&year=" + year : ""),
  );
  const options: Leg[] = team
    ? kind === "asset"
      ? team.members
          .filter((m) => m.asset_id && m.trade_value != null)
          .map((m) => ({
            kind,
            id: m.asset_id!,
            label: m.name + " · " + m.position,
          }))
      : team.picks
          .filter((p) => p.trade_value != null)
          .map((p) => ({
            kind,
            id: p.id,
            label:
              p.year +
              " R" +
              p.round +
              " · " +
              (p.slot ?? "unknown slot · " + scenario),
            ...(p.slot == null && scenario !== "round" ? { scenario } : {}),
          }))
    : kind === "asset"
      ? (data.data?.items || []).map((a) => ({
          kind,
          id: a.asset_id,
          label: a.name + " · " + a.position,
        }))
      : (picks.data?.items || [])
          .filter(
            (p) =>
              String(p.draft_year) === (year || String(picks.data?.years[0])),
          )
          .map((p) => ({ kind, id: p.id, label: pickName(p) }));
  const search = query.trim().toLowerCase();
  const matches = team && search
    ? options.filter((option) => option.label.toLowerCase().includes(search))
    : options;
  const loaded = Boolean(team || data.data || picks.data);
  return (
    <div className="picker">
      <div className="filters">
        <label>
          {side} asset type
          <select
            value={kind}
            onChange={(e) => K(e.target.value as Leg["kind"])}
          >
            <option value="asset">Player or defense</option>
            <option value="pick">Draft pick</option>
          </select>
        </label>
        {(kind === "asset" || team) && (
          <label>
            {side} search
            <input
              value={query}
              placeholder="Search"
              onChange={(e) => Q(e.target.value)}
            />
          </label>
        )}
        {team && kind === "pick" && (
          <label>
            {side} unknown-slot scenario
            <select
              value={scenario}
              onChange={(e) => S(e.target.value as Scenario)}
            >
              {["round", "early", "mid", "late"].map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </label>
        )}
        {!team && kind === "pick" && (
          <>
            <label>
              {side} year
              <select
                value={year || picks.data?.years[0] || ""}
                onChange={(e) => Y(e.target.value)}
              >
                {picks.data?.years.map((y) => (
                  <option key={y}>{y}</option>
                ))}
              </select>
            </label>
            <label>
              {side} round
              <select value={round} onChange={(e) => R(e.target.value)}>
                {(picks.data?.rounds || [1]).map((r) => (
                  <option key={r}>{r}</option>
                ))}
              </select>
            </label>
          </>
        )}
      </div>
      <label>
        {side} add asset
        <select
          value=""
          onChange={(e) => {
            const leg = options.find((o) => o.id === e.target.value);
            if (leg) add(leg);
          }}
        >
          <option value="">Choose an asset</option>
          {matches.map((o) => (
              <option key={o.id} value={o.id}>
                {o.label}
              </option>
            ))}
        </select>
      </label>
      {loaded && !matches.length && <p role="status">No eligible assets match.</p>}
      {(data.error || picks.error) && (
        <p role="alert">{data.error || picks.error}</p>
      )}
      {picks.data && picks.data.status !== "current" && (
        <p>Pick values are {picks.data.status}.</p>
      )}
    </div>
  );
}
function TradePage() {
  const [params] = useSearchParams();
  const profile = useData<{ profile: Profile }>("/profile");
  const p = profile.data?.profile;
  const [mode, M] = useState(Boolean(params.get("league"))),
    [leagueId, L] = useState<string | null>(params.get("league")),
    [a, A] = useState(0),
    [b, B] = useState(0),
    [band, F] = useState(10),
    [pickMethod, setPickMethod] = useState("published");
  const [left, Left] = useState<Leg[]>([]),
    [right, Right] = useState<Leg[]>([]);
  const [error, Err] = useState(""),
    [result, Result] = useState<Trade | null>(null),
    [busy, Busy] = useState(false);
  const init = useData<{ asset: Asset }>(
    params.get("asset") ? "/assets/" + params.get("asset") : null,
  );
  const currentLeague = leagueId ?? p?.league_id ?? "";
  const league = useData<LeagueResult>(
    mode && /^[0-9]{1,25}$/.test(currentLeague)
      ? "/leagues/" + currentLeague + "/analysis"
      : null,
  );
  const teams = league.data?.league.teams || [];
  const clear = () => {
    Left([]);
    Right([]);
    Result(null);
    Err("");
  };
  const add = (side: "A" | "B", leg: Leg) => {
    Result(null);
    Err("");
    if (
      [...left, ...right].some((l) => l.id === leg.id && l.kind === leg.kind)
    ) {
      Err("That asset is already selected.");
      return;
    }
    if ((side === "A" ? left : right).length >= 12) {
      Err("Each side supports up to 12 assets.");
      return;
    }
    if (side === "A") Left([...left, leg]);
    else Right([...right, leg]);
  };
  async function submit() {
    if (!p) return;
    Busy(true);
    Err("");
    Result(null);
    try {
      const out = await api<{ result: Trade }>("/trades/evaluate", {
        player_run_id: p.player_run_id,
        scoring_settings_id: p.scoring_settings_id,
        pick_run_id: p.pick_run_id,
        side_a: left.map(({ kind, id, scenario }) => ({ kind, id, scenario })),
        side_b: right.map(({ kind, id, scenario }) => ({ kind, id, scenario })),
        fairness_band: band / 100,
        pick_method: pickMethod,
        ...(mode
          ? { league_id: currentLeague, roster_a: a, roster_b: b }
          : {}),
      });
      Result(out.result);
    } catch (e) {
      Err((e as Error).message);
    } finally {
      Busy(false);
    }
  }
  return (
    <>
      <Heading
        title="Trade evaluator"
        sub="Compare packages on one valuation scale and inspect roster impact."
      />
      {!p ? (
        <State {...profile} />
      ) : (
        <>
          <Panel title="Comparison settings">
            <div className="filters">
              <label>
                Pick valuation method
                <select value={pickMethod} onChange={(e) => {
                  setPickMethod(e.target.value);
                  Result(null);
                }}>
                  <option value="published">Published draft-capital proxy</option>
                  <option value="heuristic">Heuristic rookie slot curve</option>
                </select>
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={mode}
                  onChange={(e) => {
                    M(e.target.checked);
                    clear();
                  }}
                />{" "}
                Roster-aware comparison
              </label>
              <label>
                Value band (%)
                <input
                  type="number"
                  min="0"
                  max="50"
                  value={band}
                  onChange={(e) => {
                    F(Number(e.target.value));
                    Result(null);
                  }}
                />
              </label>
              {mode && (
                <label>
                  Sleeper league ID
                  <input
                    value={currentLeague}
                    inputMode="numeric"
                    onChange={(e) => {
                      L(e.target.value);
                      A(0);
                      B(0);
                      clear();
                    }}
                  />
                </label>
              )}
            </div>
            {mode && league.error && <p role="alert">{league.error}</p>}
            {mode && league.data && !league.data.league.compatible && (
              <p role="alert">{league.data.league.differences.join(" · ")}</p>
            )}
            {init.data && !mode && (
              <button
                onClick={() =>
                  add("A", {
                    kind: "asset",
                    id: init.data!.asset.asset_id,
                    label: init.data!.asset.name,
                  })
                }
              >
                Add {init.data.asset.name} to A
              </button>
            )}
          </Panel>
          <div className="grid">
            {(["A", "B"] as const).map((side) => {
              const legs = side === "A" ? left : right,
                rid = side === "A" ? a : b;
              return (
                <Panel key={side} title={"Side " + side + " sends"}>
                  {mode && (
                    <label>
                      {side} roster
                      <select
                        value={rid}
                        onChange={(e) => {
                          (side === "A" ? A : B)(Number(e.target.value));
                          clear();
                        }}
                      >
                        <option value={0}>Choose roster</option>
                        {teams.map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.name}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                  {(!mode || (rid > 0 && league.data?.league.compatible)) && (
                    <Picker
                      side={side}
                      team={mode ? teams.find((t) => t.id === rid) : undefined}
                      add={(leg) => add(side, leg)}
                    />
                  )}
                  <ul className="clean">
                    {legs.map((leg) => (
                      <li key={leg.kind + leg.id}>
                        <span>{leg.label}</span>
                        <button
                          aria-label={"Remove " + leg.label}
                          onClick={() => {
                            (side === "A" ? Left : Right)(
                              legs.filter((l) => l !== leg),
                            );
                            Result(null);
                          }}
                        >
                          Remove
                        </button>
                      </li>
                    ))}
                  </ul>
                </Panel>
              );
            })}
          </div>
          <button
            className="primary"
            disabled={
              busy ||
              !left.length ||
              !right.length ||
              (mode && (!a || !b || a === b || !league.data?.league.compatible))
            }
            onClick={submit}
          >
            {busy ? "Evaluating…" : "Evaluate packages"}
          </button>
          {mode && a > 0 && a === b && (
            <p role="alert">Choose two different rosters.</p>
          )}
          {error && <p role="alert">{error}</p>}
          {result && (
            <Panel title={result.assessment}>
              <div className="metrics">
                <Metric
                  label="Side A sends"
                  value={fmt(result.side_a_value, 2)}
                />
                <Metric
                  label="Side B sends"
                  value={fmt(result.side_b_value, 2)}
                />
                <Metric
                  label="Difference (A − B)"
                  value={fmt(result.difference, 2)}
                  note={fmt(result.imbalance * 100) + "% relative imbalance"}
                />
              </div>
              <p>{result.explanation}</p>
              {result.teams?.map((t) => (
                <Panel
                  key={t.before.team_id}
                  title={t.before.name + " · roster impact"}
                >
                  <p>{t.context}</p>
                  <p>
                    Draft capital {fmt(t.before.draft_value)} →{" "}
                    {fmt(t.after.draft_value)}. Unpriced assets{" "}
                    {t.before.unpriced_assets} → {t.after.unpriced_assets}.
                  </p>
                  <Table
                    heads={[
                      "Horizon",
                      "Before",
                      "After",
                      "Change",
                      "Filled slots",
                    ]}
                  >
                    {t.before.horizons.map((v, i) => (
                      <tr key={i}>
                        <td>{period(p.season_id, i)}</td>
                        <td>{fmt(v.points)}</td>
                        <td>{fmt(t.after.horizons[i].points)}</td>
                        <td>{fmt(t.starter_deltas[i])}</td>
                        <td>
                          {v.filled} → {t.after.horizons[i].filled}
                        </td>
                      </tr>
                    ))}
                  </Table>
                  <details>
                    <summary>Depth and positional replacement gaps</summary>
                    <Table
                      heads={[
                        "Position",
                        "Active before",
                        "Active after",
                        "Current gap before",
                        "Current gap after",
                      ]}
                    >
                      {t.before.depth.map((v, i) => (
                        <tr key={v.position}>
                          <td>{v.position}</td>
                          <td>{v.active}</td>
                          <td>{t.after.depth[i].active}</td>
                          <td>{fmt(v.replacement_gaps[0])}</td>
                          <td>{fmt(t.after.depth[i].replacement_gaps[0])}</td>
                        </tr>
                      ))}
                    </Table>
                  </details>
                </Panel>
              ))}
            </Panel>
          )}
        </>
      )}
    </>
  );
}
const editableScoringRules = {
  pass_yd: "Passing yards",
  pass_td: "Passing touchdowns",
  pass_int: "Interceptions thrown",
  rush_yd: "Rushing yards",
  rush_td: "Rushing touchdowns",
  rec: "Receptions",
  rec_yd: "Receiving yards",
  rec_td: "Receiving touchdowns",
  fum_lost: "Fumbles lost",
  bonus_rec_te: "Tight end reception premium",
};

function ScoringSettings({ profile }: { profile: Profile }) {
  const key = `dynasty.scoring.${profile.scoring_settings_id}`;
  const [saved, setSaved] = useState<Record<string, number>>(() => {
    try {
      const stored = JSON.parse(localStorage.getItem(key) ?? "null");
      if (stored && Object.keys(editableScoringRules).every((rule) => Number.isFinite(stored[rule]))) {
        return stored;
      }
    } catch {
      // A corrupt or inaccessible browser preference falls back to the published profile.
    }
    return profile.scoring;
  });
  const [status, setStatus] = useState("");

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const rules = { ...profile.scoring };
    for (const rule of Object.keys(editableScoringRules)) {
      const value = Number(fields.get(rule));
      if (!Number.isFinite(value)) {
        setStatus("Enter a finite number for each scoring rule.");
        return;
      }
      rules[rule] = value;
    }
    try {
      localStorage.setItem(key, JSON.stringify(rules));
      setSaved(rules);
      setStatus("Scoring settings saved in this browser.");
    } catch {
      setStatus("This browser could not save the scoring settings.");
    }
  }

  return (
    <Panel title="Saved scoring settings">
      <p>Start with the published profile and save your league's point coefficients in this browser. Rankings, forecasts and trades use the warehouse publication's scoring rules.</p>
      <form className="filters" onSubmit={save}>
        {Object.entries(editableScoringRules).map(([rule, label]) => (
          <label key={rule}>
            {label}
            <input name={rule} type="number" step="any" required defaultValue={saved[rule] ?? 0} />
          </label>
        ))}
        <button className="primary">Save scoring settings</button>
      </form>
      {status && <p role="status">{status}</p>}
    </Panel>
  );
}

function Settings() {
  const d = useData<{ profile: Profile }>("/profile");
  const p = d.data?.profile;
  return (
    <>
      <Heading
        title="Settings & sources"
        sub="Publication provenance, scoring rules and model limitations."
      />
      {!p ? (
        <State {...d} />
      ) : (
        <>
          <div className="grid">
            <Panel title="Active league profile">
              <p>
                <ProfileLine profile={p} />
              </p>
              <p>Starter lineup · {p.slots.join(", ")}</p>
              <p>Pick valuations · {p.pick_status}</p>
              <p>Updated · {new Date(p.published_at).toLocaleString()}</p>
              <details>
                <summary>Canonical scoring rules</summary>
                <Table heads={["Rule", "Points"]}>
                  {Object.entries(p.scoring)
                    .sort()
                    .map(([k, v]) => (
                      <tr key={k}>
                        <td>{k}</td>
                        <td>{v}</td>
                      </tr>
                    ))}
                </Table>
              </details>
            </Panel>
            <Panel title="Publication lineage">
              <p>Player run</p>
              <p className="mono">{p.player_run_id}</p>
              <p>Pick run</p>
              <p className="mono">{p.pick_run_id || "Unavailable"}</p>
              <p>Model versions</p>
              {p.models.map((m) => (
                <p key={m} className="mono">
                  {m}
                </p>
              ))}
            </Panel>
          </div>
          <ScoringSettings key={p.scoring_settings_id} profile={p} />
          <Panel title="Methodology">
            <p>
              Player values use projected points over replacement with
              future-season discounting. Pick values use an NFL draft-capital
              proxy on the same scale. Trade values describe this model and
              scoring profile.
            </p>
            <p>
              Lineup optimization includes active starters and bench players. IR
              and taxi assets count toward priced roster value. Empty or
              unpriced slots remain visible. League ranks and contender
              heuristics use comparable complete lineups within each horizon.
            </p>
            <p>
              Sources · NFLverse, Sleeper public league data and canonical
              warehouse scoring.
            </p>
            <a href="/docs">API documentation →</a>
          </Panel>
        </>
      )}
    </>
  );
}
type Odds = { probability: number; sampling_interval: [number, number] | null };
type SeasonTeam = {
  team_id: number; name: string; expected_wins: number;
  playoffs: Odds | null; championship: Odds | null;
  record_distribution: { wins: number; losses: number; ties: number; probability: number }[];
  seed_distribution: number[]; vacant_slot_weeks: number; unknown_availability_starter_weeks: number;
};
type StrategyReport = Report & {
  classification: string; confidence: string; reasons: string[]; direction: string;
  projected_weekly_volatility: number | null; risk_sample: number;
};
type Outlook = {
  profile: Profile;
  simulation: {
    teams: SeasonTeam[]; trial_count: number; seed: number; as_of: string;
    completed_weeks: number[]; remaining_weeks: number[];
    playoff_limitation: string | null; playoff_source: string | null; assumptions: string[];
  };
  strategy: { teams: StrategyReport[] };
  provenance: { published_at: string; model_cutoff: number; input_seconds: number };
  weekly_coverage: number; request_seconds: number;
};
type RiskResult = {
  week: number; injury_status: string; availability_assumption: number | null;
  risk: {
    expected: number; median: number | null; interval_80: [number, number] | null;
    volatility: number; volatility_source: string; interval_method: string; model: string;
    recorded_games: number; segment: string; calibration_sample: number;
    baseline_validation: { sample_size: number; coverage: number | null; mae: number | null };
  } | null;
};
type PairedChange<T> = { before: T; after: T; delta: number; paired_sampling_se: number };
type Suggestion = Trade & {
  legs: { identity: string; name: string; trade_value: number; weekly_risk?: {
    expected: number; volatility: number; interval_80: [number, number] | null;
    injury_status: string; availability_assumption: number;
  } }[][];
  weekly_points_change: number[]; dynasty_value_change: number[]; strategy_fit: number[];
  paired_outcomes: { playoffs: PairedChange<Odds> | null; championship: PairedChange<Odds> | null;
    expected_wins: PairedChange<number> }[];
  trial_count: number; seed: number;
};

const percent = (n: number | null | undefined) => n == null ? "Unavailable" : fmt(100*n) + "%";
function OddsCell({ odds }: { odds: Odds | null }) {
  if (!odds) return <>Unavailable</>;
  return <>{percent(odds.probability)} {odds.sampling_interval && <small>
    ({odds.sampling_interval.map(percent).join(" to ")})
  </small>}</>;
}
function PlayerRisk({ id }: { id: string }) {
  const data = useData<RiskResult>("/assets/" + id + "/risk");
  const d = data.data;
  const risk = d?.risk;
  return <Panel title="Weekly projection and risk">
    {!d ? <State {...data} /> : !risk ? <p>No weekly scoring evidence is available.</p> : <>
      <p>Week {d.week}. Injury report {d.injury_status}. Modeled availability {percent(d.availability_assumption)}.</p>
      <Table heads={["Expected", "Median", "80% interval", "Volatility"]}>
        <tr><td>{fmt(risk.expected)}</td><td>{fmt(risk.median)}</td>
          <td>{risk.interval_80?.map(n => fmt(n)).join(" to ") || "Unavailable"}</td>
          <td>{fmt(risk.volatility)}</td></tr>
      </Table>
      <p>{risk.interval_method}. Volatility source is {risk.volatility_source}.</p>
      <p>{risk.recorded_games} observed games. {risk.calibration_sample} {risk.segment} calibration errors.
        {" "}Held-out baseline MAE {fmt(risk.baseline_validation.mae)} and coverage {percent(risk.baseline_validation.coverage)}
        {" "}across {risk.baseline_validation.sample_size} forecasts.</p>
      <details><summary>Projection model</summary><p>{risk.model}</p></details>
    </>}
  </Panel>;
}
function TradeSuggestions({ leagueId, rosterA, rosterB, bracket, seed, fairness }: {
  leagueId: string; rosterA: number; rosterB: number; bracket: string; seed: string; fairness: number;
}) {
  const params = new URLSearchParams({ roster_a: String(rosterA), roster_b: String(rosterB),
    bracket, seed, fairness: String(fairness/100) });
  const path = rosterA && rosterB && rosterA !== rosterB ? "/leagues/" + leagueId + "/trade-recommendations?" + params : null;
  const [requested, setRequested] = useState<string | null>(null);
  const data = useData<{ result: { items: Suggestion[]; evaluated: number; reason?: string } }>(
    path === requested ? path : null,
  );
  const result = data.data?.result;
  return <Panel title="Trade recommendations">
    <button type="button" disabled={!path} onClick={() => {
      if (requested === path) data.retry();
      else setRequested(path);
    }}>Find trade suggestions</button>
    {!path && <p>Select two different teams.</p>}
    {path && requested === path && (!result ? <State {...data} /> : !result.items.length ? <p>{result.reason}</p> : <>
      <p>{result.items.length} suggestions from {result.evaluated} eligible packages. Each comparison uses paired simulated
        draws. Draft picks use heuristic prices. Review both rosters before making a trade.</p>
      {result.items.map((item) => <details key={item.legs.flat().map(leg => leg.identity).join("|")}>
        <summary>{item.legs[0].map(leg => leg.name).join(" + ")} for {item.legs[1].map(leg => leg.name).join(" + ")}</summary>
        <p>Value imbalance {percent(item.imbalance)} across a {percent(fairness/100)} tolerance.
          {" "}{item.trial_count} paired trials using seed {item.seed}.</p>
        <Table heads={["Team", "Sends", "Weekly points change", "Dynasty value change", "Strategy fit",
          "Wins change", "Playoff change", "Championship change"]}>
          {item.teams?.map((team, i) => {
            const outcome = item.paired_outcomes[i];
            const chance = (change: PairedChange<Odds> | null) => change
              ? percent(change.before.probability) + " to " + percent(change.after.probability) +
                " (" + fmt(100*change.delta) + " pp, SE " + fmt(100*change.paired_sampling_se) + " pp)" : "Unavailable";
            return <tr key={team.before.team_id}>
              <th scope="row">{team.before.name}</th><td>{item.legs[i].map(leg => leg.name).join(", ")}</td>
              <td>{fmt(item.weekly_points_change[i])}</td><td>{fmt(item.dynasty_value_change[i])}</td>
              <td>{fmt(item.strategy_fit[i])}</td><td>{fmt(outcome.expected_wins.before, 2)} to{" "}
                {fmt(outcome.expected_wins.after, 2)} (SE {fmt(outcome.expected_wins.paired_sampling_se, 2)})</td>
              <td>{chance(outcome.playoffs)}</td><td>{chance(outcome.championship)}</td>
            </tr>;
          })}
        </Table>
        {item.teams?.map((team, i) => <p key={team.before.team_id}>
          {team.before.name} projected remaining-season starters {fmt(team.before.horizons[0].points)} to{" "}
          {fmt(team.after.horizons[0].points)} points. Sends {fmt(i === 0 ? item.side_a_value : item.side_b_value)} in trade value.
        </p>)}
        <ul>{item.legs.flat().map(leg => leg.weekly_risk && <li key={leg.identity}>
          {leg.name} weekly projection {fmt(leg.weekly_risk.expected)}. Availability {percent(leg.weekly_risk.availability_assumption)}
          {" "}({leg.weekly_risk.injury_status} report). Volatility {fmt(leg.weekly_risk.volatility)}.
          {" "}Lower 80% interval endpoint {fmt(leg.weekly_risk.interval_80?.[0])}.
        </li>)}</ul>
      </details>)}
    </>)}
  </Panel>;
}
function SeasonOutlook() {
  const [params] = useSearchParams();
  const profile = useData<{ profile: Profile }>("/profile");
  const [league, setLeague] = useState<string | null>(params.get("league"));
  const [trials, setTrials] = useState("5000");
  const [seed, setSeed] = useState("42");
  const [bracket, setBracket] = useState("unconfirmed");
  const [selection, setSelection] = useState<{ league: string; seed: string; bracket: string; path: string } | null>(null);
  const [order, setOrder] = useState<"expected_wins" | "playoffs" | "championship">("expected_wins");
  const [team, setTeam] = useState(0);
  const [opponent, setOpponent] = useState(0);
  const [fairness, setFairness] = useState(10);
  const data = useData<Outlook>(selection?.path || null);
  const d = data.data;
  const currentLeague = league ?? profile.data?.profile.league_id ?? "";
  const reports = d?.strategy.teams || [];
  const report = reports.find(row => row.team_id === team) || reports[0];
  const selectedOdds = d?.simulation.teams.find(row => row.team_id === report?.team_id);
  const teams = [...(d?.simulation.teams || [])].sort((a, b) => order === "expected_wins"
    ? b.expected_wins-a.expected_wins : (b[order]?.probability ?? -1)-(a[order]?.probability ?? -1));

  return <>
    <Heading title="Season outlook" sub="Simulate a league schedule, compare team strategies and explore roster trades." />
    <Panel title="Simulation settings">
      <form className="filters" onSubmit={(event) => {
        event.preventDefault();
        const path = "/leagues/" + currentLeague + "/season-outlook?" + new URLSearchParams({ trials, seed, bracket });
        if (selection?.path === path) data.retry();
        else {
          setTeam(0);
          setOpponent(0);
          setSelection({ league: currentLeague, seed, bracket, path });
        }
      }}>
        <label>Sleeper league ID<input required inputMode="numeric" pattern="[0-9]{1,25}" value={currentLeague}
          onChange={e => setLeague(e.target.value)} /></label>
        <label>Trials<input type="number" min="100" max="5000" required value={trials}
          onChange={e => setTrials(e.target.value)} /></label>
        <label>Seed<input type="number" min="0" max="4294967295" required value={seed}
          onChange={e => setSeed(e.target.value)} /></label>
        <label>Playoff bracket<select value={bracket} onChange={e => setBracket(e.target.value)}>
          <option value="unconfirmed">Rules unconfirmed</option><option value="fixed">Confirm fixed bracket</option>
          <option value="reseed">Confirm reseeding</option>
        </select></label>
        <button className="primary" type="submit">Run simulation</button>
      </form>
      <p>Confirm the bracket only for one-week playoffs using standard Sleeper seeding, byes and higher-seed tiebreaks.</p>
    </Panel>
    {!d && selection && <State {...data} />}
    {d && selection && <>
      <Panel title="Standings and probabilities">
        <p>League {selection.league}. {d.simulation.trial_count.toLocaleString()} trials, seed {d.simulation.seed}.
          {" "}Completed weeks {d.simulation.completed_weeks.join(", ") || "none"}.
          {" "}Remaining weeks {d.simulation.remaining_weeks.join(", ") || "none"}.</p>
        <p>As of {new Date(d.simulation.as_of).toLocaleString()}. Publication cutoff week {d.provenance.model_cutoff}.
          {" "}Weekly coverage {d.weekly_coverage} assets. Request {fmt(d.request_seconds, 2)} seconds.</p>
        {d.simulation.playoff_limitation ? <p className="notice">{d.simulation.playoff_limitation}</p> :
          <p>Playoff source is {d.simulation.playoff_source}. Parentheses show 95% simulation sampling intervals.</p>}
        <label>Sort teams<select value={order} onChange={e => setOrder(e.target.value as typeof order)}>
          <option value="expected_wins">Expected wins</option><option value="playoffs">Playoff chance</option>
          <option value="championship">Championship chance</option>
        </select></label>
        {teams.every(row => row.playoffs) && <Chart unit="Playoff chance (%)"
          data={teams.map(row => ({label: row.name, value: 100*(row.playoffs?.probability ?? 0)}))} />}
        <Table heads={["Team", "Expected wins", "Playoffs", "Championship", "Vacant slots", "Unknown starter availability"]}>
          {teams.map(row => <tr key={row.team_id}><th scope="row">{row.name}</th><td>{fmt(row.expected_wins, 2)}</td>
            <td><OddsCell odds={row.playoffs} /></td><td><OddsCell odds={row.championship} /></td>
            <td>{row.vacant_slot_weeks}</td><td>{row.unknown_availability_starter_weeks}</td></tr>)}
        </Table>
        <details><summary>Simulation assumptions</summary><ul>{d.simulation.assumptions.map(s => <li key={s}>{s}</li>)}</ul></details>
      </Panel>
      <Panel title="Team strategy">
        <Table heads={["Team", "Classification", "Current production", "Future production", "Draft capital", "Coverage"]}>
          {reports.map(row => <tr key={row.team_id}><th scope="row">{row.name}</th><td>{row.classification}</td>
            <td>{fmt(row.horizons[0].points)}</td><td>{fmt(row.horizons[1].points)}</td>
            <td>{fmt(row.draft_value)}</td><td>{row.confidence}</td></tr>)}
        </Table>
        <div className="filters">
          <label>Team<select value={report?.team_id || 0} onChange={e => {
            setTeam(Number(e.target.value));
            if (Number(e.target.value) === opponent) setOpponent(0);
          }}>
            {reports.map(row => <option key={row.team_id} value={row.team_id}>{row.name}</option>)}
          </select></label>
          <label>Trade partner<select value={opponent} onChange={e => setOpponent(Number(e.target.value))}>
            <option value={0}>Choose a team</option>
            {reports.filter(row => row.team_id !== report?.team_id).map(row =>
              <option key={row.team_id} value={row.team_id}>{row.name}</option>)}
          </select></label>
          <label>Fairness tolerance (%)<input type="number" min="0" max="50" value={fairness}
            onChange={e => setFairness(Number(e.target.value))} /></label>
        </div>
        {report && <>
          <p>{report.direction}</p><ul>{report.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>
          <p>Average weekly volatility {fmt(report.projected_weekly_volatility)} across {report.risk_sample} active assets.</p>
          <Table heads={["Position", "Active", "Required", "Points over replacement", "Depth"]}>
            {report.depth.map(depth => <tr key={depth.position}><th scope="row">{depth.position}</th>
              <td>{depth.active}</td><td>{depth.required}</td><td>{fmt(depth.replacement_gaps[0])}</td>
              <td>{depth.need ? "Need" : depth.replacement_gaps[0] != null && depth.replacement_gaps[0] > 0 ? "Strength" : "Review"}</td>
            </tr>)}
          </Table>
        </>}
        {selectedOdds && <details><summary>Final record and seed distributions</summary>
          <Table heads={["Record", "Probability"]}>{selectedOdds.record_distribution.map(row =>
            <tr key={row.wins + "-" + row.losses + "-" + row.ties}><th scope="row">{row.wins}-{row.losses}-{row.ties}</th>
              <td>{percent(row.probability)}</td></tr>)}</Table>
          <Table heads={["Seed", "Probability"]}>{selectedOdds.seed_distribution.map((p, i) =>
            <tr key={i}><th scope="row">{i+1}</th><td>{percent(p)}</td></tr>)}</Table>
        </details>}
      </Panel>
      <TradeSuggestions leagueId={selection.league} rosterA={report?.team_id || 0} rosterB={opponent}
        bracket={selection.bracket} seed={selection.seed} fairness={fairness} />
    </>}
  </>;
}

function App() {
  const d = useData<{ profile: Profile }>("/profile");
  const p = d.data?.profile;
  return (
    <div className="shell">
      <a className="skip" href="#main">
        Skip to content
      </a>
      <aside>
        <Link className="brand" to="/">
          <span className="logo">D</span>
          <span>
            DYNASTY<strong>Decision Engine</strong>
          </span>
        </Link>
        <nav aria-label="Primary navigation">
          {nav.map(([url, label, icon]) => (
            <NavLink key={url} to={url} end={url === "/"}>
              <span aria-hidden>{icon}</span>
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="aside-foot">DYNASTY FOOTBALL</div>
      </aside>
      <div className="frame">
        <div className="top">
          <span>
            {p ? (
              <ProfileLine profile={p} />
            ) : d.error ? (
              "Publication unavailable"
            ) : (
              "Loading profile…"
            )}
          </span>
          {p && (
            <span className="live">
              <i /> {p.season_id} · Week {p.cutoff_week}
            </span>
          )}
        </div>
        <main id="main">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/rankings" element={<Rankings />} />
            <Route path="/asset/:id" element={<AssetDetail />} />
            <Route path="/picks" element={<Picks />} />
            <Route path="/league" element={<LeaguePage />} />
            <Route path="/trade" element={<TradePage />} />
            <Route path="/outlook" element={<SeasonOutlook />} />
            <Route path="/settings" element={<Settings />} />
            <Route
              path="*"
              element={
                <Heading
                  title="Page unavailable"
                  sub="Choose a destination from the navigation."
                />
              }
            />
          </Routes>
        </main>
      </div>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
