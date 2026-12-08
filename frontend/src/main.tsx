import {
  StrictMode,
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
  type FormEvent,
} from "react";
import { createRoot } from "react-dom/client";
import { createPortal } from "react-dom";
import {
  BrowserRouter,
  Link,
  NavLink,
  Navigate,
  Route,
  Routes,
  useParams,
  useLocation,
  useSearchParams,
} from "react-router-dom";
import "./style.css";

type Profile = {
  player_run_id: string;
  pick_run_id: string | null;
  pick_valuation_version?: string;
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
  birth_date?: string | null;
  trade_value: number;
  overall_rank: number | null;
  position_rank: number;
  trade_eligible: boolean;
  projections: Forecast[];
  cut_return?: Member["cut_return"];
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
  valuation_id?: string | null;
  original_roster_id?: number;
};
type Member = {
  source_id: string;
  asset_id: string | null;
  name: string;
  mapping: string;
  coverage_reason?: string | null;
  cut_return?: { cut_week: number | null; cohort_kind?: "cut" | "off_roster" | "on_roster"; scenario: {
    expected_trade_scale_value: number;
    historical_value_range_80: [number, number];
    historical_return_rate: number;
    historical_positive_value_count?: number;
    sample_size: number;
  } | null } | null;
  position: string | null;
  status: string;
  trade_value: number | null;
  team?: string | null;
  birth_date?: string | null;
};
type Capacity = { used: number | null; total: number | null };
type RosterLayout = {
  starting_positions: string[];
  starters: (string | null)[] | null;
  bench: string[];
  ir: string[];
  taxi: string[];
  capacity: Record<"active" | "bench" | "ir" | "taxi", Capacity> & { starting?: Capacity };
};
type Team = { id: number; name: string; division_name: string | null; sleeper_record?: { wins: number; losses: number; ties: number } | null; members: Member[]; picks: OwnedPick[]; sleeper_points_for?: number | null; layout?: RosterLayout };
type League = {
  id: string;
  name: string;
  season: number;
  scoring_settings?: Record<string, number>;
  roster_positions?: string[];
  compatible: boolean;
  playoff_rules?: { mode: string | null; single_week: boolean; qualification_reason: string | null };
  differences: string[];
  teams: Team[];
  unknown_pick_ownership: number;
  configuration: { teams: number; bench_slots: number; ir_slots: number | null; taxi_slots: number | null };
};
type Lineup = {
  horizon: number;
  year: number;
  points: number;
  complete: boolean;
  missing_projections: number;
  filled: number;
  slots: number;
  league_rank?: number | null;
  ranked_teams?: number;
  starters: { slot: string; name: string | null; points: number | null; points_per_game?: number | null }[];
};
type StrategyAxis = { score: number | null; coverage: number; limitation: string | null;
  factors: Record<string, { value: number | null; weight: number; contribution: number | null }> };
type Report = {
  team_id: number;
  name: string;
  roster_value: number | null;
  unpriced_assets: number;
  priced_assets: number;
  draft_value: number | null;
  unpriced_picks: number;
  horizons: Lineup[];
  classification?: string; confidence?: string; reasons?: string[]; direction?: string;
  current?: StrategyAxis; future?: StrategyAxis;
  depth: {
    position: string;
    active: number;
    projected: number;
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
  value?: number | null;
  valuationId?: string;
  scenario?: Scenario;
  searchText?: string;
  draftRound?: number;
};
type Trade = {
  side_a_value: number;
  side_b_value: number;
  difference: number;
  absolute_difference: number;
  imbalance: number;
  assessment: string;
  explanation: string;
  legs?: { identity: string; kind: Leg["kind"]; name: string; trade_value: number; slot_value_range?: [number, number] | null }[][];
  teams?: {
    before: Report;
    after: Report;
    starter_deltas: (number | null)[];
    context: string;
    strategy?: { before: StrategySummary; after: StrategySummary };
  }[];
};
type StrategySummary = { classification: string; current: StrategyAxis; future: StrategyAxis };
const positions = ["QB", "RB", "WR", "TE", "K", "D/ST"];
const nav = [
  ["/", "League Overview", "⌂"],
  ["/rankings", "Rankings", "☷"],
  ["/roster", "Roster", "▦"],
  ["/picks", "Draft Picks", "◇"],
  ["/trade", "Trade Analyzer", "⇄"],
  ["/settings", "Settings & Sources", "⚙"],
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
  String(year + h);
const ageLabel = (birth: string | null | undefined, season: number) => {
  if (!birth || !/^\d{4}-\d{2}-\d{2}$/.test(birth)) return "";
  const age = season - Number(birth.slice(0, 4)) - Number(birth.slice(5) > "09-01");
  return age > 0 && age < 100 ? `Age ${age}` : "";
};
const starterPoints = (lineup: Lineup) =>
  !lineup.complete && !lineup.filled ? "Unavailable" : fmt(lineup.points) + (lineup.complete ? "" : " (partial)");
const coverageLabels: Record<string, string> = {
  ambiguous_mapping: "Identity mapping needs review",
  ambiguous_ownership: "Ownership needs review",
  directory_unavailable: "Player directory unavailable",
  unknown_id: "ID missing from Sleeper directory",
  mapping_unavailable: "No validated NFL mapping",
  no_publication: "No published projection or valuation",
  valuation_unavailable: "No valuation for this format",
  league_incompatible: "League format differs from publication",
};
const scoringPreference = "dde-scoring-profile";

async function api<T>(
  path: string,
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const selectedProfile = path === "/scoring-profiles" ? null : localStorage.getItem(scoringPreference);
  const response = await fetch("/api" + path, {
    signal,
    headers: {
      ...(selectedProfile ? { "X-Scoring-Profile": selectedProfile } : {}),
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    ...(body
      ? {
          method: "POST",
          body: JSON.stringify(body),
        }
      : {}),
  });
  const payload = await response.json();
  if (!response.ok)
    throw new Error(payload.error?.detail || "Request unavailable");
  return payload as T;
}
function useData<T>(path: string | null, read = api<T>) {
  const [result, put] = useState<{
    path: string;
    data?: T;
    error?: string;
  } | null>(null);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    if (!path) return;
    const abort = new AbortController();
    read(path, undefined, abort.signal)
      .then((data) => {
        if (!abort.signal.aborted) put({ path, data });
      })
      .catch((error) => {
        if (!abort.signal.aborted) put({ path, error: error.message });
      });
    return () => abort.abort();
  }, [path, attempt, read]);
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
type Sort = { column: number; descending: boolean };
type TableSort = { value: Sort | null; choose: (column: number) => void; columns?: number[] };
const nextSort = (current: Sort | null, column: number, descending = false): Sort =>
  ({ column, descending: current?.column === column ? !current.descending : descending });

function sortedRows<T>(rows: T[], order: Sort | null, values: (row: T) => (string | number | null | undefined)[]) {
  if (!order) return rows;
  return rows.map(row => ({ row, value: values(row)[order.column] })).sort((a, b) => {
    if (a.value == null) return b.value == null ? 0 : 1;
    if (b.value == null) return -1;
    const difference = typeof a.value === "number" && typeof b.value === "number"
      ? a.value - b.value : String(a.value).localeCompare(String(b.value), undefined, { numeric: true });
    return order.descending ? -difference : difference;
  }).map(item => item.row);
}

function Table({ heads, children, sort }: { heads: string[]; children: ReactNode; sort?: TableSort }) {
  return (
    <div className="table-wrap" tabIndex={0} aria-label="Scrollable table">
      <table>
        <thead>
          <tr>
            {heads.map((h, i) => (
              <th scope="col" key={h} aria-sort={sort?.value?.column === i ? (sort.value.descending ? "descending" : "ascending") : undefined}>
                {sort && (!sort.columns || sort.columns.includes(i)) ?
                  <button type="button" className="sort-header" onClick={() => sort.choose(i)}>
                    {h} <span aria-hidden>{sort.value?.column !== i ? "↕" : sort.value.descending ? "↓" : "↑"}</span>
                  </button> : h}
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

const leagueIdPattern = /^[0-9]{1,25}$/;
const defaultSimulation = { trials: "5000", seed: "42", bracket: "auto" };
type Publication = { profile: Profile; counts: { assets: number; picks: number };
  draft_coverage?: { years: number[]; rounds: number[]; exact: boolean; estimated: boolean } };

function useLeagueState() {
  const profile = useData<Publication>("/profile");
  const publication = profile.data?.profile;
  const [saved, setSaved] = useState<string | null | undefined>(() => {
    try {
      const value = localStorage.getItem("dde.selected-league");
      return value === "disconnected" ? null : value && leagueIdPattern.test(value) ? value : undefined;
    } catch {
      return undefined;
    }
  });
  const id = saved === undefined ? publication?.league_id : saved;
  const scope = id && publication ? id + ":" + publication.player_run_id + ":" + publication.pick_run_id : null;
  const league = useData<LeagueResult>(scope ? `/leagues/${id}/analysis?publication=${encodeURIComponent(scope)}` : null);
  const [chosenRoster, selectRoster] = useState<{ league: string; id: number } | null>(() => {
    try {
      const stored = JSON.parse(localStorage.getItem("dde.selected-roster") ?? "null");
      return stored && typeof stored.league === "string" && leagueIdPattern.test(stored.league) && Number.isInteger(stored.id) ? stored : null;
    } catch {
      return null;
    }
  });
  const roster = (chosenRoster && chosenRoster.league === id && league.data?.league.teams.some(t => t.id === chosenRoster.id)
    ? chosenRoster.id : league.data?.league.teams[0]?.id) ?? 0;
  function saveRoster(value: typeof chosenRoster) {
    selectRoster(value);
    try { localStorage.setItem("dde.selected-roster", JSON.stringify(value)); } catch { /* Storage is optional. */ }
  }
  const setRoster = (rosterId: number) => { if (id) saveRoster({ league: id, id: rosterId }); };
  const [controls, setControls] = useState(defaultSimulation);
  const [simulationRequest, setSimulationRequest] = useState<{ scope: string; path: string; bracket: string; seed: string } | null>(null);
  const simulationSelection = simulationRequest?.scope === scope && league.data?.league.compatible ? simulationRequest : null;
  const simulation = useData<Outlook>(simulationSelection?.path ?? null);

  function select(id: string | null, rosterId?: number) {
    if (id !== null && !leagueIdPattern.test(id)) return;
    if (id !== (saved === undefined ? publication?.league_id : saved)) {
      saveRoster(null);
      setSimulationRequest(null);
      setControls(defaultSimulation);
    }
    if (id && rosterId && Number.isInteger(rosterId)) saveRoster({ league: id, id: rosterId });
    setSaved(id);
    try { localStorage.setItem("dde.selected-league", id ?? "disconnected"); } catch { /* Storage is optional. */ }
  }
  function runSimulation() {
    if (!scope || !league.data?.league.compatible) return;
    const query = new URLSearchParams({ trials: controls.trials, seed: controls.seed, publication: scope });
    if (controls.bracket !== "auto") query.set("bracket", controls.bracket);
    const path = `/leagues/${id}/season-outlook?${query}`;
    if (simulationSelection?.path === path) simulation.retry();
    else setSimulationRequest({ scope, path, bracket: controls.bracket, seed: controls.seed });
  }
  return { profile, publication, id, scope, league, roster, setRoster, select, controls, setControls,
    simulation, simulationSelection, runSimulation };
}

const LeagueContext = createContext<ReturnType<typeof useLeagueState> | null>(null);
function useLeague() {
  const context = useContext(LeagueContext);
  if (!context) throw new Error("League context is unavailable");
  return context;
}

function Importer() {
  const { id, publication, league, select } = useLeague();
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
          <button type="button" onClick={() => { select(c.id); show([]); }}>
            Select {c.name} · {c.season}
          </button>
        </p>
      ))}
      {id && <p>Selected league: <strong>{league.data?.league.name ?? id}</strong>{" "}
        <button type="button" onClick={() => { select(null); show([]); fail(""); }}>Disconnect league</button>
      </p>}
      {publication && id !== publication.league_id && <button type="button"
        onClick={() => { select(publication.league_id); show([]); fail(""); }}>Connect publication league</button>}
    </Panel>
  );
}
function Compatibility({ league }: { league: League }) {
  return <div className={league.compatible ? "good notice" : "notice"}>
    <strong>{league.name} · {league.season}</strong>
    <p>{league.compatible ? "Compatible with the published valuation profile" : league.differences.join(" · ")}</p>
    {!league.compatible && <details><summary>Imported Sleeper scoring rules</summary>
      {league.roster_positions?.length ? <p>Imported lineup slots: {league.roster_positions.join(", ")}</p> : null}
      <Table heads={["Rule", "Sleeper points"]}>
        {Object.entries(league.scoring_settings ?? {}).sort().map(([rule, value]) =>
          <tr key={rule}><td>{rule}</td><td>{value}</td></tr>)}
      </Table>
      <p><Link to="/settings">View the active analytical scoring rules</Link></p>
    </details>}
  </div>;
}

function LeagueComparison({ data }: { data: LeagueResult }) {
  const { simulation } = useLeague();
  const [horizon, setHorizon] = useState(0);
  const [order, setOrder] = useState<Sort | null>(null);
  const classifications = new Map((simulation.data?.strategy.teams ?? data.analysis.teams)
    .map(row => [row.team_id, row.classification]));
  const divisions = new Map(data.league.teams.map(t => [t.id, t.division_name]));
  const showDivision = [...divisions.values()].some(Boolean);
  const defaultOrder = { column: showDivision ? 3 : 2, descending: false };
  const currentOrder = order ?? defaultOrder;
  const ranked = sortedRows(data.analysis.teams, currentOrder, report => {
    const lineup = report.horizons[horizon];
    return [report.name, ...(showDivision ? [divisions.get(report.team_id)] : []),
      lineup.points, lineup.league_rank, lineup.filled, report.roster_value, report.draft_value,
      strategyLabel(classifications.get(report.team_id) ?? "Unavailable")];
  });
  return <Panel title="League comparison">
    <label>Year<select value={data.profile.season_id + horizon} onChange={e => setHorizon(Number(e.target.value) - data.profile.season_id)}>
      {[0, 1, 2, 3].map(i => <option value={data.profile.season_id + i} key={i}>{period(data.profile.season_id, i)}</option>)}
    </select></label>
    <p>Rest-of-season points cover the remaining schedule. Rankings compare teams with all starter slots filled. Forecast gaps are shown beside the rank.</p>
    <Table heads={["Roster", ...(showDivision ? ["Division"] : []), "Starter points", "Rank", "Slots filled", "Roster value", "Draft capital", "Classification"]}
      sort={{ value: currentOrder, choose: column => setOrder(nextSort(currentOrder, column)) }}>
      {ranked.map(r => <tr key={r.team_id}>
        <th scope="row">{r.name}</th>
        {showDivision && <td>{divisions.get(r.team_id) || "?"}</td>}
        <td>{fmt(r.horizons[horizon].points)}</td>
        <td>{r.horizons[horizon].league_rank ?? (r.horizons[horizon].filled < r.horizons[horizon].slots
          ? "Unfilled lineup" : "Rank unavailable")}
          {r.horizons[horizon].missing_projections > 0 && <small>
            {r.horizons[horizon].missing_projections} active assets without projections
          </small>}</td>
        <td>{r.horizons[horizon].filled}/{r.horizons[horizon].slots}</td>
        <td>{fmt(r.roster_value)}</td><td>{fmt(r.draft_value)}</td>
        <td>{strategyLabel(classifications.get(r.team_id) ?? "Unavailable")}</td>
      </tr>)}
    </Table>
  </Panel>;
}

function coverageRange(values: number[]) {
  return values.length > 1 && values.every((value, index) => value === values[0] + index)
    ? `${values[0]}–${values[values.length - 1]}` : values.join(", ");
}

function NoticeToast({ label, children, success = false }: { label: string; children: ReactNode; success?: boolean }) {
  const [visible, setVisible] = useState(true);
  const [hover, setHover] = useState(false);
  const [focus, setFocus] = useState(false);
  const remaining = useRef(5000);
  useEffect(() => {
    if (!visible || hover || focus) return;
    const started = performance.now();
    const timer = window.setTimeout(() => setVisible(false), remaining.current);
    return () => {
      window.clearTimeout(timer);
      remaining.current = Math.max(0, remaining.current - (performance.now() - started));
    };
  }, [visible, hover, focus]);
  if (!visible) return null;
  const notification = <div className={"toast" + (success ? " toast-success" : "")}
    onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}
    onFocus={() => setFocus(true)} onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) setFocus(false); }}>
    <div role="status" aria-label={label}>{children}</div>
    <button type="button" aria-label={"Dismiss " + label.toLowerCase()} onClick={() => setVisible(false)}>×</button>
  </div>;
  const container = document.getElementById("app-toasts");
  return container ? createPortal(notification, container) : notification;
}

function PublicationCoverage({ data }: { data: Publication }) {
  return <div className="publication-summary">
      <span><strong>Published fantasy assets</strong> {data.counts.assets} (QB · RB · WR · TE · K · D/ST)</span>
      <span><strong>Published draft coverage</strong> {data.profile.pick_status !== "current" ? data.profile.pick_status :
        data.draft_coverage?.years.length ? <>
          {coverageRange(data.draft_coverage.years)}; rounds {coverageRange(data.draft_coverage.rounds)}.
          {" "}{[data.draft_coverage.exact && "Exact slots", data.draft_coverage.estimated && "estimated slots"].filter(Boolean).join(" and ")}.
        </> : "Unavailable"}</span>
  </div>;
}

function Dashboard() {
  const { profile, publication, id, league, scope } = useLeague();
  const { hash } = useLocation();
  useEffect(() => {
    if (hash === "#connect-league") document.getElementById("connect-league")?.scrollIntoView();
  }, [hash]);
  return <>
    <Heading title="League Overview" sub="Connect a Sleeper league to compare rosters and project the rest of its season." />
    <div id="connect-league"><Importer /></div>
    {!publication || !profile.data ? <State {...profile} /> :
      <NoticeToast key={publication.player_run_id + ":" + publication.pick_run_id} label="Publication summary">
        <PublicationCoverage data={profile.data} />
      </NoticeToast>}
    {!id ? <p>Connect a league to see its rosters and season outlook.</p> :
      !league.data ? <State {...league} /> : <>
        {!league.data.league.compatible && <Compatibility league={league.data.league} />}
        {league.data.league.compatible && <>
          <OverviewSimulation key={scope} />
          <LeagueComparison data={league.data} />
          <OverviewStrategy />
        </>}
      </>}
  </>;
}
function Rankings() {
  const [params, change] = useSearchParams();
  const query = params.get("search") || "",
    pos = params.get("pos") || "",
    team = params.get("team") || "",
    sort = params.get("sort") || "rank",
    offset = Number(params.get("offset") || 0),
    eligible = params.get("eligible") || "true";
  const sortKeys = ["rank", "name", "position", "", "value", "h0", "h1", "h2", "h3"];
  const descending = params.has("descending") ? params.get("descending") === "true" : ["value", "h0", "h1", "h2", "h3"].includes(sort);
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
    descending: String(descending),
  });
  if (pos) search.set("pos", pos);
  if (team) search.set("team", team);
  if (eligible !== "all") search.set("eligible", eligible);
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
        </div>
        <details><summary>Advanced filters</summary>
          <label>Eligibility<select value={eligible} onChange={e => set("eligible", e.target.value)}>
            <option value="true">Trade eligible</option><option value="all">All assets</option><option value="false">Ineligible</option>
          </select></label>
          <p>Eligibility follows the publication's scoring and lineup positions. Injury status and zero model value are separate.</p>
        </details>
        <p>Rank is the published overall rank. Trade value is on the published scale. Rest-of-season points cover remaining games.</p>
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
                sort={{ value: { column: sortKeys.indexOf(sort), descending }, columns: [0, 1, 2, 4, 5, 6, 7, 8],
                  choose: column => {
                    const next = new URLSearchParams(params);
                    const order = nextSort({ column: sortKeys.indexOf(sort), descending }, column, column >= 4);
                    next.set("sort", sortKeys[column]);
                    next.set("descending", String(order.descending));
                    next.delete("offset");
                    change(next);
                  } }}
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
  const evaluation = useData<{items: { horizon: number; mae: number | null; rmse: number | null;
    algorithm: string | null; training_through: number | null }[]}>(d.data ? "/assets/" + id + "/projection-evaluation" : null);
  const h = useData<{
    items: { week: number; calculated_points: number }[];
    total_points: number | null;
    season: number;
  }>("/assets/" + id + "/history" + (season ? "?season=" + season : ""));
  const usage = useData<{
    items: { week: number; attempts: number | null; targets: number | null; carries: number | null }[];
    efficiency: Record<string, number | null>;
    source: string;
  }>(d.data?.asset.player_id ? "/assets/" + id + "/usage" + (season ? "?season=" + season : "") : null);
  if (!d.data) return <State {...d} />;
  const a = d.data.asset,
    p = d.data.profile;
  const age = a.birth_date ? p.season_id - Number(a.birth_date.slice(0, 4)) -
    Number(a.birth_date.slice(5) > "09-01") : null;
  return (
    <>
      <Link to="/rankings">← Rankings</Link>
      <Heading
        title={a.name}
        sub={[a.position, a.team, age === null ? null : "Age " + age, a.team_id ? "Team defense" : "Player"]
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
      <p>Trade value combines positive points above positional replacement across the four horizons,
        discounts future seasons, and scales the highest published value to 100. Replacement uses the published league lineup.</p>
      {a.cut_return?.scenario && <details>
        <summary>{a.cut_return.cohort_kind === "on_roster" ? "Comparable rostered player outcomes" :
          a.cut_return.cohort_kind === "off_roster" ? "Comparable unassigned player outcomes" : "Comparable free-agent outcomes"}</summary>
        <p>Trade value and projected points use outcomes for players in comparable roster situations and with similar prior production.
          {" "}{percent(a.cut_return.scenario.historical_return_rate)} of {a.cut_return.scenario.sample_size}
          {" "}comparable players recorded NFL stats again over three seasons.
          Historical trade-value range (10th–90th percentile){" "}
          {a.cut_return.scenario.historical_value_range_80.map(n => fmt(n, 2)).join(" to ")}.</p>
      </details>}
      {id && <PlayerRisk id={id} />}
      {a.player_id && <Panel title="Usage and efficiency">
        {!usage.data ? <State {...usage} /> : !usage.data.items.length ? <p>Usage data unavailable for this season.</p> : <>
          <p>{usage.data.source}. Regular season by recorded game.</p>
          <div className="grid">
            {(["attempts", "targets", "carries"] as const).map(metric => (
              <Chart key={metric} unit={metric[0].toUpperCase() + metric.slice(1) + " per game"}
                data={usage.data!.items.map(v => ({ label: "W" + v.week, value: v[metric] }))} />
            ))}
          </div>
          <Table heads={["Yards per pass attempt", "Yards per carry", "Yards per target"]}>
            <tr><td>{fmt(usage.data.efficiency.yards_per_attempt, 2)}</td>
              <td>{fmt(usage.data.efficiency.yards_per_carry, 2)}</td>
              <td>{fmt(usage.data.efficiency.yards_per_target, 2)}</td></tr>
          </Table>
        </>}
      </Panel>}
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
          <details>
            <summary>Historical forecast error</summary>
            <p>Holdout error is measured in fantasy points for the published model, position and horizon.
              It describes past performance. Individual season prediction intervals are unavailable.</p>
            {!evaluation.data ? <State {...evaluation} /> : <Table heads={["Horizon", "Model", "Trained through", "MAE", "RMSE"]}>
              {evaluation.data.items.map(row => <tr key={row.horizon}><td>{period(p.season_id, row.horizon)}</td>
                <td>{row.algorithm || "Unavailable"}</td><td>{row.training_through ?? "Unavailable"}</td>
                <td>{fmt(row.mae)}</td><td>{fmt(row.rmse)}</td></tr>)}
            </Table>}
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
    [round, R] = useState("1");
  const url = new URLSearchParams({ round });
  if (year) url.set("year", year);
  const data = useData<PickPage>("/draft-picks?" + url);
  const d = data.data;
  const chosen = year || String(d?.years[0] || "");
  const estimateOrder = ["round", "early", "mid", "late", "exact"];
  const shown = (d?.items.filter(pick => String(pick.draft_year) === chosen) ?? []).sort((a, b) =>
    estimateOrder.indexOf(a.estimate) - estimateOrder.indexOf(b.estimate) || a.slot - b.slot);
  const exact = shown.filter((p) => p.slot);
  return (
    <>
      <Heading
        title="Draft pick analyzer"
        sub="Compare exact rookie slots with uncertain round estimates."
      />
      <Panel title="Rookie capital">
        <div className="notice">
          {d?.limitation}
          <p>The formula applies a slot-value curve and future-year discount. Historical fantasy rookie selections have not been used to validate it.</p>
        </div>
        <div className="filters">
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
                  "Slot value range",
                ]}
              >
                {shown.map((p) => (
                  <tr key={p.id}>
                    <td>{pickName(p)}</td>
                    <td>{{ round: "Round average", early: "Early", mid: "Middle", late: "Late", exact: "Exact slot" }[p.estimate] ?? p.estimate}</td>
                    <td className="value">{fmt(p.trade_value, 2)}</td>
                    <td>{p.value_range?.map(value => fmt(value, 2)).join(" to ")}</td>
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
function startingCapacity(layout: RosterLayout): Capacity {
  if (layout.capacity.starting) return layout.capacity.starting;
  const total = layout.starting_positions.length;
  if (!layout.starters || layout.starters.length < total) return { used: null, total };
  const inactive = new Set([...layout.ir, ...layout.taxi]);
  const assigned = new Set(layout.starters.filter(id => id && id !== "0" && !inactive.has(id)));
  return { used: assigned.size, total };
}

function capacityLabel(capacity: Capacity) {
  if (capacity.used == null) return "Usage unavailable; " + (capacity.total == null ? "capacity unavailable" : capacity.total + " slots");
  if (capacity.total == null) return capacity.used + " used; capacity unavailable";
  const remaining = capacity.total - capacity.used;
  return capacity.used + "/" + capacity.total + " used; " +
    (remaining < 0 ? -remaining + " over capacity" : remaining + " available");
}

type RosterRow = { key: string; slot: string; member?: Member; name: string; status: string };
function actualRosterRows(team: Team): RosterRow[] {
  const layout = team.layout;
  const members = new Map(team.members.map(member => [member.source_id, member]));
  const shown = new Set<string>();
  const rows: RosterRow[] = [];
  function add(slot: string, key: string, id: string, status: string) {
    if (shown.has(id)) return;
    shown.add(id);
    const member = members.get(id);
    rows.push({ key, slot, member, name: member?.name ?? id,
      status: member ? status + (member.mapping === "priced" ? "" : " / " + member.mapping) : status + " / unmapped" });
  }
  if (!layout) {
    team.members.forEach(m => add(m.position ?? "", m.source_id, m.source_id, m.status));
    return rows;
  }
  const unavailable = layout.starters == null || layout.starters.length !== layout.starting_positions.length;
  const inactive = new Set([...layout.ir, ...layout.taxi]);
  layout.starters?.forEach((id, i) => {
    if (id && !inactive.has(id)) add(layout.starting_positions[i] ?? "", "starter-" + i, id, "Starter");
  });
  const groups = [
    { slot: "BN", ids: layout.bench, label: unavailable ? "Assignment unconfirmed" : "Bench" },
    { slot: "IR", ids: layout.ir, label: "IR" },
    { slot: "TX", ids: layout.taxi, label: "Taxi" },
  ];
  for (const group of groups) {
    group.ids.forEach((id, i) => add(group.slot, group.slot + "-" + i, id, group.label));
  }
  return rows;
}

function RosterAssets({ team }: { team: Team }) {
  const [order, setOrder] = useState<Sort | null>(null);
  const occupied = actualRosterRows(team);
  const assigned = (team.layout?.starters ?? []).filter(Boolean);
  const inactive = new Set([...(team.layout?.ir ?? []), ...(team.layout?.taxi ?? [])]);
  const conflictingAssignments = new Set(assigned).size !== assigned.length || assigned.some(id => id && inactive.has(id));
  const groups = [
    ["Active Roster", occupied.filter(row => row.key.startsWith("starter-") || (!team.layout && row.member?.status === "Starter"))],
    ["Bench", occupied.filter(row => row.slot === "BN" || (!team.layout && row.member?.status === "Bench"))],
    ["IR", occupied.filter(row => row.slot === "IR" || (!team.layout && row.member?.status === "IR"))],
    ["Taxi", occupied.filter(row => row.slot === "TX" || (!team.layout && row.member?.status === "Taxi"))],
  ] as const;
  return <>
    {team.layout?.starters?.length !== team.layout?.starting_positions.length &&
      <p role="status">Sleeper did not supply a matching starter array. Unconfirmed assignments are marked below.</p>}
    {conflictingAssignments && <p>Some Sleeper starter assignments are duplicated or on IR or Taxi. Each owned asset is listed once.</p>}
    {occupied.some(row => row.member?.trade_value == null) && <p>Some roster assets have no published value. Their identities remain listed.</p>}
    {order && <button onClick={() => setOrder(null)}>Reset to league order</button>}
    {groups.map(([label, entries]) => {
      if (!entries.length) return null;
      const rows = sortedRows(entries, order, r => [r.slot || null, r.name, r.member?.position, r.status, r.member?.trade_value]);
      return <section key={label}><h3>{label}</h3>
    <Table heads={["Lineup slot", "Asset", "Position", "Status", "Value"]}
      sort={{ value: order, choose: column => setOrder(nextSort(order, column)), columns: [1, 2, 3, 4] }}>
      {rows.map(r => <tr key={r.key}>
        <td>{r.slot || "Unavailable"}</td>
        <td>{r.member?.asset_id && r.member.mapping === "priced" ? <Link to={"/asset/" + r.member.asset_id}>{r.name}</Link> : r.name}</td>
        <td><Pos value={r.member?.position ?? null} /></td>
        <td>{r.status}{r.member?.coverage_reason && <small>{" · " + coverageLabels[r.member.coverage_reason]}</small>}</td>
        <td>{fmt(r.member?.trade_value)}</td>
      </tr>)}
    </Table>
      </section>;
    })}
  </>;
}

const strategyLabel = (value: string) => ({
  "middle / retool": "Retooling", contender: "Contender", "contender — win now": "Contender — Win Now",
  rebuilder: "Rebuilder", "insufficient coverage": "Insufficient coverage",
}[value] ?? value);

function StrategyScores({ report }: { report: Report }) {
  return <>
    <ul>{report.reasons?.map(reason => <li key={reason}>{reason}</li>)}</ul>
    {(report.current || report.future) && <details><summary>Competitiveness factors</summary>
      {([["Current", report.current], ["Future", report.future]] as const).map(([label, axis]) => axis &&
        <section key={label}><h3>{label}</h3>
          <p>Score {percent(axis.score)} · Input coverage {percent(axis.coverage)}</p>
          <Table heads={["Factor", "Weight", "Normalized value", "Contribution"]}>
            {Object.entries(axis.factors).map(([key, factor]) => <tr key={key}>
              <th scope="row">{key.replaceAll("_", " ")}</th><td>{percent(factor.weight)}</td>
              <td>{percent(factor.value)}</td><td>{percent(factor.contribution)}</td>
            </tr>)}
          </Table>
        </section>)}
    </details>}
  </>;
}

function strategyReason(report: Report) {
  switch (report.classification) {
    case "contender": return "Strong outlook this season and in future seasons.";
    case "contender — win now": return "Strong outlook this season. The future outlook is weaker.";
    case "rebuilder": return "Current and future projections trail most of the league.";
    case "middle / retool": return report.current?.score == null
      ? "Future projections support retooling. The current-season outlook is unavailable."
      : "The current and future outlooks point to targeted roster upgrades.";
    case "insufficient coverage": return "Available projections are too limited to classify this roster.";
    default: return "Strategy analysis is unavailable.";
  }
}

function StrategyExplanation({ report }: { report: Report }) {
  const missing = Math.max(...report.horizons.map(horizon => horizon.missing_projections ?? 0), 0);
  return <>{strategyReason(report)}
    {missing > 0 && <small>{missing} active {missing === 1 ? "player lacks" : "players lack"} a forecast.</small>}
    {report.unpriced_picks > 0 && <small>Draft capital excludes {report.unpriced_picks} unpriced {report.unpriced_picks === 1 ? "pick" : "picks"}.</small>}
  </>;
}

function LeaguePage() {
  const { id, league: data, roster: selected, setRoster, simulation } = useLeague();
  const [h, setHorizon] = useState(0);
  const d = data.data;
  const team = d?.league.teams.find(t => t.id === selected);
  const layout = team?.layout;
  const report = d?.analysis.teams.find(t => t.team_id === selected);
  const strategy = simulation.data?.strategy.teams.find(t => t.team_id === selected) ?? report;
  const lineup = report?.horizons[h];
  const queues = new Map<string, Lineup["starters"]>();
  for (const row of lineup?.starters ?? []) queues.set(row.slot, [...(queues.get(row.slot) ?? []), row]);
  const ordered = team?.layout?.starting_positions.map(slot => {
    const canonical = ["DEF", "DST"].includes(slot) ? "D/ST" : slot;
    return { ...queues.get(canonical)?.shift(), slot };
  }) ?? lineup?.starters ?? [];
  const unpriced = team?.members.filter(m => m.trade_value == null) ?? [];
  const missingBirthdates = team?.members.filter(m => m.mapping === "priced" && m.position !== "D/ST" && !m.birth_date).length ?? 0;
  return <>
    <Heading title="Roster" sub="Review your Sleeper lineup, projected starters, depth and draft capital." />
    {!id ? <p><Link to="/">Connect a Sleeper league</Link> to view rosters.</p> : !d ? <State {...data} /> :
      <Panel title={d.league.name}>
        {!d.league.compatible && <Compatibility league={d.league} />}
        <div className="filters">
          <label>Roster<select value={selected} onChange={e => setRoster(Number(e.target.value))}>
            {d.league.teams.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select></label>
          {report && <label>Year<select value={d.profile.season_id + h} onChange={e => setHorizon(Number(e.target.value) - d.profile.season_id)}>
            {[0, 1, 2, 3].map(i => <option value={d.profile.season_id + i} key={i}>{period(d.profile.season_id, i)}</option>)}
          </select></label>}
        </div>
        {layout && <ul className="capacity-summary">
          <li><strong>Active roster</strong> {capacityLabel(startingCapacity(layout))}</li>
          {([["bench", "Bench"], ["ir", "IR"], ["taxi", "Taxi"]] as const).map(([key, label]) =>
            <li key={key}><strong>{label}</strong> {capacityLabel(layout.capacity[key])}</li>)}
        </ul>}
        {report && lineup && <>
          <p><Link to="/trade?mode=rosters">Analyze a trade for this roster</Link></p>
          <div className="metrics">
            <Metric label={unpriced.length ? "Known roster value" : "Total roster value"} value={fmt(report.priced_assets ? report.roster_value : null)}
              note={unpriced.length ? <details><summary>{unpriced.length} unpriced assets</summary>
                <ul>{unpriced.map(m => <li key={m.source_id}>{m.name} ({m.mapping})</li>)}</ul></details> : undefined} />
            <Metric label="Optimized starter points" value={starterPoints(lineup)}
              note={lineup.filled + "/" + lineup.slots + " projected starter slots filled"
                + (lineup.missing_projections ? " · " + lineup.missing_projections + " active assets without projections" : "")} />
            <Metric label="Draft capital value" value={fmt(report.draft_value)}
              note={<>Formula-based valuation
                {report.unpriced_picks > 0 && <><br />{report.unpriced_picks} unpriced picks</>}</>} />
          </div>
          <div className="grid">
          <Panel title="Team strategy">
            {strategy?.classification ? <>
              <p><strong>{strategyLabel(strategy.classification)}</strong>. {strategy.direction}</p>
              <p><StrategyExplanation report={strategy} /></p>
            </> : <p>Advanced strategy is unavailable. <Link to="/">Run the league simulation</Link> to calculate it.</p>}
          </Panel>
            <Panel title="Positional depth">
              <p>Depth includes valued starters and bench players outside IR and taxi. Best player above replacement compares projected points for the selected horizon.</p>
              <Table heads={["Position", "Eligible active players", "Best player above replacement"]}>
                {report.depth.map(r => <tr key={r.position}><td><Pos value={r.position} /></td>
                  <td>{r.active}</td><td>{fmt(r.replacement_gaps[h])}</td></tr>)}
              </Table>
            </Panel>
          </div>
            <Panel title="Optimized lineup">
              <p>{period(d.profile.season_id, h)} projected points. The current-season projection covers remaining games.</p>
              <p>Points per game requires a published rate or projected games for that year. A dash means the publication provides no supported denominator.</p>
              <Table heads={["Position", "Starter", "Projected points", "Points per game"]}>
                {ordered.map((r, i) => <tr key={i}><td>{r.slot}</td><td>{r.name ?? "Unfilled"}</td><td>{fmt(r.points)}</td><td>{fmt(r.points_per_game)}</td></tr>)}
              </Table>
            </Panel>
          <Panel title="Roster age distribution">
            {missingBirthdates > 0 && <p>{missingBirthdates} valued players have no usable birth date.</p>}
            <Chart unit="Player count" data={Object.entries(report.age_distribution).map(([label, value]) => ({ label, value }))} />
          </Panel>
        </>}
        {team && <Panel title="Team Assets">
          <RosterAssets key={team.id} team={team} />
          <section><h3>Draft Picks</h3>
            {d.league.unknown_pick_ownership > 0 && <p>{d.league.unknown_pick_ownership} pick ownership records could not be reconciled.</p>}
            {team.picks.some(pick => pick.trade_value == null) && <p>
              {d.profile.pick_status !== "current" ? "Pick publication is " + d.profile.pick_status + "." :
                !d.league.compatible ? "Pick values are unavailable for this league's settings." : "Some picks have no matching published value."}
            </p>}
            {team.picks.length > 0 ? <Table heads={["Year", "Round", "Slot", "Original roster", "Value"]}>
              {team.picks.map(pick => <tr key={pick.id}>
                <td>{pick.year}</td><td>{pick.round}</td><td>{pick.slot ?? "Undetermined"}</td>
                <td>{d.league.teams.find(owner => owner.id === pick.original_roster_id)?.name ??
                  (pick.original_roster_id == null ? "Undetermined" : "Roster " + pick.original_roster_id)}</td>
                <td>{fmt(pick.trade_value)}</td>
              </tr>)}
            </Table> : <p>No owned picks were reported.</p>}
          </section>
        </Panel>}
      </Panel>}
  </>;
}
async function readTradePicks(path: string, _body?: unknown, signal?: AbortSignal) {
  const first = await api<PickPage>(path, undefined, signal);
  const offsets = Array.from({ length: Math.ceil(first.total / 100) - 1 }, (_, i) => (i + 1) * 100);
  const pages = await Promise.all(offsets.map(offset =>
    api<PickPage>(path + (path.includes("?") ? "&" : "?") + "offset=" + offset, undefined, signal)));
  if (pages.some(page => page.profile.pick_run_id !== first.profile.pick_run_id ||
    page.profile.pick_valuation_version !== first.profile.pick_valuation_version || page.status !== first.status)) {
    throw new Error("The pick publication changed. Retry the pick search.");
  }
  return { ...first, items: [first, ...pages].flatMap(page => page.items) };
}

function matchesTradeSearch(label: string, query: string) {
  const words = (value: string) => value.toLowerCase().replace(/d\/st/g, "dst")
    .replace(/(\d+)(st|nd|rd|th)\b/g, "$1").split(/[^a-z0-9]+/).filter(Boolean);
  const terms = words(label);
  return words(query).every(word => terms.some(term => /^\d+$/.test(word) ? term === word : term.startsWith(word)));
}

function Picker({ side, team, teams, add, season, picks }: {
  side: string; team?: Team; add: (leg: Leg) => void; season: number;
  teams: Team[];
  picks: ReturnType<typeof useData<PickPage>>;
}) {
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(query.trim()), 180);
    return () => window.clearTimeout(timer);
  }, [query]);
  const defense = /^(dst|d\/st|defense|def)$/i.test(debounced);
  const data = useData<Page<Asset>>(team || !open ? null : "/assets?eligible=true&limit=10&" +
    (defense ? "pos=DST" : "search=" + encodeURIComponent(debounced)));
  const current = debounced === query.trim();
  const players: Leg[] = team ? team.members.flatMap<Leg>(member => member.asset_id && member.trade_value != null ? [{
    kind: "asset", id: member.asset_id, value: member.trade_value,
    label: [member.name, member.position, member.team, ageLabel(member.birth_date, season)].filter(Boolean).join(" · "),
  }] : []).filter(leg => matchesTradeSearch(leg.label + (leg.label.includes("D/ST") ? " defense" : ""), query)) :
    current ? (data.data?.items ?? []).map(asset => ({
      kind: "asset", id: asset.asset_id, value: asset.trade_value,
      label: [asset.name, asset.position, asset.team, ageLabel(asset.birth_date, season)].filter(Boolean).join(" · "),
    })) : [];
  const tier = query.toLowerCase().match(/\b(early|mid|late)\b/)?.[1] as Scenario | undefined;
  const round = query.toLowerCase().match(/\b(\d+)(?:st|nd|rd|th)\b/)?.[1];
  const pickOptions: Leg[] = team ? team.picks.flatMap(pick => {
    const scenario = pick.slot == null ? tier : undefined;
    const valuationId = scenario ? `${pick.year}-${pick.round}-0-${scenario}` : pick.valuation_id ?? undefined;
    const value = scenario ? picks.data?.items.find(row => row.id === valuationId)?.trade_value : pick.trade_value;
    return value == null ? [] : [{
      kind: "pick", id: pick.id, value, scenario, valuationId, draftRound: pick.round,
      label: [pick.year + " R" + pick.round, pick.slot ? "Slot " + pick.slot : scenario || "Unknown slot",
        teams.find(owner => owner.id === pick.original_roster_id)?.name].filter(Boolean).join(" · "),
    }];
  }) : (picks.data?.items ?? []).map(pick => ({
    kind: "pick", id: pick.id, value: pick.trade_value, draftRound: pick.round_number, searchText: pickName(pick),
    label: pickName(pick) + (pick.value_range ? " · " + pick.value_range.map(v => fmt(v)).join("–") : ""),
  }));
  const matches = pickOptions.filter(leg => (!round || leg.draftRound === Number(round)) && matchesTradeSearch(
    (leg.searchText ?? leg.label).replace(/\bR(\d+)/g, "R$1 round $1").replace(/\b(\d+)\.(\d+)\b/g, "$1.$2 round $1 slot $2") + " draft pick", query,
  ));
  const loading = team ? Boolean(tier && !picks.data && !picks.error) : (!current || (!data.data && !data.error) || (!picks.data && !picks.error));
  const error = team ? tier && picks.error : data.error || picks.error;
  const options = loading ? [] : [...players.slice(0, query.trim() ? 8 : 3), ...matches.slice(0, 8)];
  const listId = "trade-options-" + side;
  function choose(leg: Leg) {
    add(leg);
    setQuery("");
    setOpen(false);
    setActive(-1);
  }
  return <div className="picker trade-search">
    <input type="search" role="combobox" aria-label={side + " search"} aria-autocomplete="list"
      aria-expanded={open} aria-controls={open ? listId : undefined}
      aria-activedescendant={open && options[active] ? listId + "-" + active : undefined}
      placeholder="Add player, D/ST, or pick" value={query} maxLength={80}
      onFocus={() => setOpen(true)} onClick={() => setOpen(true)}
      onBlur={() => { setOpen(false); setActive(-1); }}
      onChange={e => { setQuery(e.target.value); setOpen(true); setActive(-1); }}
      onKeyDown={e => {
        if (e.key === "Escape") { setOpen(false); setActive(-1); }
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          setOpen(true);
          if (options.length) {
            const next = active < 0 ? (e.key === "ArrowDown" ? 0 : options.length - 1)
              : (active + (e.key === "ArrowDown" ? 1 : -1) + options.length) % options.length;
            setActive(next);
            requestAnimationFrame(() => document.getElementById(listId + "-" + next)?.scrollIntoView({ block: "nearest" }));
          }
        }
        if (e.key === "Enter" && open && options[active]) { e.preventDefault(); choose(options[active]); }
      }} />
    {open && <div className="trade-dropdown">
      <ul role="listbox" id={listId} aria-label={side + " search results"}>
        {options.map((leg, i) => <li role="option" aria-selected={active === i} id={listId + "-" + i}
          key={leg.kind + leg.id} data-asset-id={leg.id} onMouseDown={e => e.preventDefault()} onClick={() => choose(leg)}>
          <span>{leg.label}</span><small>{leg.kind === "pick" ? "Pick" : "Player / D/ST"} · {leg.value == null ? "Priced on analysis" : fmt(leg.value, 2)}</small>
        </li>)}
      </ul>
      {loading && <p role="status">Searching…</p>}
      {!options.length && !loading && !error && <p role="status">No eligible assets match.</p>}
      {error && <p role="alert">{error}</p>}
    </div>}
  </div>;
}
function valueVerdict(left: number, right: number, band: number, leftName: string, rightName: string) {
  const scale = Math.max(left, right);
  if (!scale) return "No positive model value on either side.";
  const difference = Math.abs(left - right);
  if (difference / scale <= band / 100) return "Within the selected value tolerance.";
  return `${left > right ? leftName : rightName} receives ${fmt(difference, 2)} more model value.`;
}

function TradePage() {
  const [params] = useSearchParams();
  const { profile, publication: p, id, league, roster, setRoster, scope,
    simulationSelection, simulation, controls } = useLeague();
  const [selectedA, setSelectedA] = useState<number | null>(params.get("mode") === "rosters" ? null : 0);
  const a = league.data?.league.compatible ? selectedA ?? roster : 0;
  const [b, setPartner] = useState(0);
  const [fairness, setFairness] = useState("10");
  const band = Number(fairness);
  const validBand = fairness !== "" && Number.isFinite(band) && band >= 0 && band <= 50;
  const [left, setLeft] = useState<Leg[]>([]);
  const [right, setRight] = useState<Leg[]>([]);
  const [error, setError] = useState("");
  const [result, setResult] = useState<Trade | null>(null);
  const [suggestion, setSuggestion] = useState<Suggestion | null>(null);
  const [busy, setBusy] = useState(false);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  const init = useData<{ asset: Asset }>(params.has("asset") ? "/assets/" + params.get("asset") : null);
  const teams = league.data?.league.teams ?? [];
  const teamA = teams.find(t => t.id === a);
  const teamB = teams.find(t => t.id === b);
  const compatible = Boolean(league.data?.league.compatible);
  const pair = Boolean(compatible && teamA && teamB && a !== b);
  const pickPool = useData<PickPage>(p ? "/draft-picks" : null, readTradePicks);
  const leftName = teamA?.name ?? "Team A";
  const rightName = teamB?.name ?? "Team B";

  function invalidate() {
    request.current?.abort();
    setBusy(false);
    setResult(null);
    setSuggestion(null);
    setError("");
  }
  function reset() {
    invalidate();
    setLeft([]);
    setRight([]);
  }
  function add(side: "left" | "right", leg: Leg) {
    invalidate();
    if ([...left, ...right].some(l => l.id === leg.id && l.kind === leg.kind)) {
      setError("That asset is already selected.");
      return;
    }
    const list = side === "left" ? left : right;
    if (list.length >= 12) {
      setError("Each side supports up to 12 assets.");
      return;
    }
    (side === "left" ? setLeft : setRight)([...list, leg]);
  }
  async function submit(incomingA = left, incomingB = right, selected: Suggestion | null = null) {
    if (!p || !validBand || !incomingA.length || !incomingB.length) return;
    invalidate();
    setSuggestion(selected);
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    const serialize = ({ kind, id, scenario, valuationId }: Leg) =>
      pair ? { kind, id, scenario } : { kind, id: valuationId ?? id };
    try {
      const out = await api<{ result: Trade }>("/trades/evaluate", {
        player_run_id: p.player_run_id,
        scoring_settings_id: p.scoring_settings_id,
        pick_run_id: p.pick_run_id,
        side_a: incomingB.map(serialize),
        side_b: incomingA.map(serialize),
        fairness_band: band / 100,
        ...(pair ? { league_id: id, roster_a: a, roster_b: b } : {}),
      }, controller.signal);
      if (!controller.signal.aborted) setResult(out.result);
    } catch (e) {
      if (!controller.signal.aborted) setError((e as Error).message);
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  function loadSuggestion(item: Suggestion) {
    if (!pair || !teamA || !teamB) return;
    if (suggestion && suggestionKey(suggestion) === suggestionKey(item) && (busy || result)) return;
    const owned = (team: Team, leg: Suggestion["legs"][number][number]) =>
      leg.kind === "asset" ? team.members.some(m => m.asset_id === leg.identity && m.trade_value != null)
        : leg.kind === "pick" && team.picks.some(pick => pick.id === leg.identity && pick.trade_value != null);
    if (!item.legs[0].every(leg => owned(teamA, leg)) || !item.legs[1].every(leg => owned(teamB, leg))) {
      setError("This package no longer matches the selected rosters.");
      return;
    }
    const mapLeg = (team: Team, leg: Suggestion["legs"][number][number]): Leg =>
      ({ id: leg.identity, kind: leg.kind, label: leg.name, value: leg.trade_value,
        valuationId: leg.kind === "pick" ? team.picks.find(pick => pick.id === leg.identity)?.valuation_id ?? undefined : undefined });
    const incomingA = item.legs[1].map(leg => mapLeg(teamB, leg));
    const incomingB = item.legs[0].map(leg => mapLeg(teamA, leg));
    setLeft(incomingA);
    setRight(incomingB);
    void submit(incomingA, incomingB, item);
  }
  const price = (leg: Leg) => leg.value ?? null;
  const sum = (legs: Leg[]) => legs.some(leg => price(leg) == null)
    ? null : legs.reduce((total, leg) => total + (price(leg) ?? 0), 0);
  const leftTotal = sum(left), rightTotal = sum(right);
  const total = (leftTotal ?? 0) + (rightTotal ?? 0);
  const previewAvailable = leftTotal != null && rightTotal != null;

  return <>
    <Heading title="Trade Analyzer" sub="Build a package for each team and compare its value and roster impact." />
    {!p ? <State {...profile} /> : <>
      <div className="trade-team-selectors">
        <label>Your team<select value={a} disabled={!compatible} onChange={e => {
          const next = Number(e.target.value);
          setSelectedA(next);
          if (next) setRoster(next);
          setRight([]);
          invalidate();
        }}>
          <option value={0}>Team A</option>
          {teams.filter(t => t.id !== b).map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
        </select></label>
        <label>Trade partner<select value={b} disabled={!compatible} onChange={e => {
          setPartner(Number(e.target.value));
          setLeft([]);
          invalidate();
        }}>
          <option value={0}>Team B</option>
          {teams.filter(t => t.id !== a).map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
        </select></label>
      </div>
      <details className="trade-settings"><summary>Trade settings</summary>
      <div className="filters trade-controls">
        <label>Fairness tolerance (%)<input type="number" min="0" max="50" step="any" value={fairness}
          aria-invalid={!validBand} aria-describedby="fairness-help"
          onChange={e => { setFairness(e.target.value); invalidate(); }} /></label>
      </div>
      <p className="trade-help" id="fairness-help">Tolerance sets the maximum relative value difference for the selected band and recommendations.</p>
      </details>
      {!validBand && <p role="alert">Enter a fairness tolerance between 0% and 50%.</p>}
      {id && !league.data && <State {...league} />}
      {league.data && !compatible && <Compatibility league={league.data.league} />}
      {!pair && <p className="trade-help">Choose both rosters to include roster impact. Each selected roster limits what the other team can receive.</p>}
      <h2 id="trade-builder-heading" className="trade-builder-heading" tabIndex={-1}>Trade builder</h2>
      {init.data && !teamB && <button onClick={() => add("left", {
        kind: "asset", id: init.data!.asset.asset_id, label: init.data!.asset.name, value: init.data!.asset.trade_value,
      })}>Add {init.data.asset.name} to {leftName}</button>}
      {pair && id && validBand && <TradeSuggestions
        key={`${scope}:${a}:${b}:${band}:${simulationSelection?.path}:${simulationSelection?.seed ?? controls.seed}:${simulation.data?.simulation.as_of}`}
        leagueId={id} rosterA={a} rosterB={b} bracket={simulationSelection?.bracket ?? "auto"}
        seed={simulationSelection?.seed ?? (controls.seed || "42")} strategyTrials={simulation.data?.simulation.trial_count} fairness={band} load={loadSuggestion} selected={suggestion} />}
      <div className="grid trade-builder">
        {([{ side: "left", name: leftName, code: "A", legs: left, owner: teamB, total: leftTotal, update: setLeft },
           { side: "right", name: rightName, code: "B", legs: right, owner: teamA, total: rightTotal, update: setRight }] as const).map(side =>
          <Panel key={side.side} title={side.name + " receives"}>
            <Picker key={side.owner?.id ?? "generic"} side={side.code} team={side.owner} teams={teams}
              add={leg => add(side.side, leg)} season={p.season_id} picks={pickPool} />
            {!side.legs.length && <p className="trade-help">No assets added.</p>}
            <ul className="clean trade-assets">
              {side.legs.map(leg => <li key={leg.kind + leg.id}>
                <span>{leg.label}</span><strong>{price(leg) == null ? "Priced on analysis" : fmt(price(leg), 2)}</strong>
                <button aria-label={"Remove " + leg.label} onClick={() => { side.update(side.legs.filter(l => l !== leg)); invalidate(); }}>Remove</button>
              </li>)}
            </ul>
            <div className="trade-total"><span>{side.legs.length} {side.legs.length === 1 ? "asset" : "assets"}</span>
              <strong>{!side.legs.length ? "No preview" : side.total == null ? "Analyze for total" : fmt(side.total, 2) + " preview"}</strong></div>

          </Panel>)}
      </div>
      <div className="trade-balance">
        <p><strong>Published-value preview</strong> · Formula-based valuation</p>
        {previewAvailable && left.length > 0 && right.length > 0 && total > 0 && <>
          <div className="trade-balance-labels">
            <span>{leftName} · {percent(leftTotal / total)}</span>
            <span>{rightName} · {percent(rightTotal / total)}</span>
          </div>
          <meter aria-label={leftName + " share of preview value"}
            min={0} max={100} value={100 * leftTotal / total} />
        </>}
        <p aria-live="polite">{!left.length || !right.length ? "Add assets to both sides to compare a package." :
          !previewAvailable ? "Analyze to price the selected pick scenarios and compare both sides." :
          validBand ? valueVerdict(leftTotal, rightTotal, band, leftName, rightName) : "Enter a valid tolerance to compare values."}</p>
        <div className="filters">
          <button className="primary" disabled={busy || !left.length || !right.length || !validBand}
            onClick={() => void submit(left, right, suggestion)}>{busy ? "Analyzing…" : "Analyze trade impact"}</button>
          <button disabled={!left.length && !right.length} onClick={reset}>Reset package</button>
        </div>
      </div>
      {error && <div role="alert">{error} {suggestion && <button onClick={() => void submit(left, right, suggestion)}>Retry analysis</button>}</div>}
      {busy && <p role="status">Analyzing the selected package...</p>}
          {result && (
            <Panel title={pair ? "Before and after analysis" : result.assessment}>
              <div className="metrics">
                <Metric
                  label={leftName + " receives"}
                  value={fmt(result.side_b_value, 2)}
                />
                <Metric
                  label={rightName + " receives"}
                  value={fmt(result.side_a_value, 2)}
                />
                <Metric
                  label="Absolute value difference"
                  value={fmt(result.absolute_difference, 2)}
                  note={fmt(result.imbalance * 100) + "% relative imbalance"}
                />
              </div>
              <p>{valueVerdict(result.side_b_value, result.side_a_value, band, leftName, rightName)}</p>
              <p>{result.explanation}</p>
              {result.legs?.flat().filter(leg => leg.slot_value_range).map(leg => (
                <p key={leg.name}>{leg.name} slot scenario range {leg.slot_value_range!.map(n => fmt(n)).join(" to ")}
                  {" "}trade-value points.</p>
              ))}
              <p>Starter changes use the published point estimates. Season-level trade outcome intervals are unavailable.</p>
              {suggestion && <RecommendationImpact item={suggestion} fairness={band} />}
              {result.teams?.map((t, i) => {
                const projected = suggestion?.teams?.[i]?.strategy ?? t.strategy;
                return (
                <Panel
                  key={t.before.team_id}
                  title={t.before.name + " · roster impact"}
                >
                  <p>{t.context}</p>
                  <p>
                    Roster value {fmt(t.before.roster_value)} → {fmt(t.after.roster_value)}. Draft capital {fmt(t.before.draft_value)} →{" "}
                    {fmt(t.after.draft_value)}. Unpriced assets{" "}
                    {t.before.unpriced_assets} → {t.after.unpriced_assets}.
                  </p>
                  {projected && <details>
                    <summary>Competitiveness before and after</summary>
                    {!(suggestion?.teams?.[i]?.strategy && simulationSelection) &&
                      <p>This comparison uses projection and draft evidence. Run the season simulation and generate recommendations to include probability estimates in the competitiveness comparison.</p>}
                    <Table heads={["Measure", "Before", "After"]}>
                      <tr><th scope="row">Strategy</th><td>{strategyLabel(projected.before.classification)}</td><td>{strategyLabel(projected.after.classification)}</td></tr>
                      <tr><th scope="row">Current score</th><td>{percent(projected.before.current.score)}</td><td>{percent(projected.after.current.score)}</td></tr>
                      <tr><th scope="row">Future score</th><td>{percent(projected.before.future.score)}</td><td>{percent(projected.after.future.score)}</td></tr>
                    </Table>
                  </details>}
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
                        <td>{starterPoints(v)}</td>
                        <td>{starterPoints(t.after.horizons[i])}</td>
                        <td>{fmt(t.starter_deltas[i])}</td>
                        <td>
                          {v.filled} → {t.after.horizons[i].filled}
                        </td>
                      </tr>
                    ))}
                  </Table>
                  <details>
                    <summary>Age profile</summary>
                    <Table heads={["Age", "Before", "After"]}>
                      {Object.entries(t.before.age_distribution).map(([age, count]) =>
                        <tr key={age}><td>{age}</td><td>{count}</td><td>{t.after.age_distribution[age]}</td></tr>)}
                    </Table>
                  </details>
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
              );
              })}
            </Panel>
          )}
      {pair ? <div className="grid trade-context"><TradeContext teamId={a} /><TradeContext teamId={b} /></div> :
        result && <p>Select both teams to see their roster context.</p>}
    </>}
  </>;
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
  const { profile: d, publication: p, league, simulation, roster } = useLeague();
  const [strategyTeam, selectStrategyTeam] = useState<number>();
  const reports = simulation.data?.strategy.teams ?? league.data?.analysis.teams ?? [];
  const strategy = reports.find(row => row.team_id === (strategyTeam ?? roster)) ?? reports[0];
  const { hash } = useLocation();
  useEffect(() => {
    if (hash === "#strategy-model") document.getElementById("strategy-model")?.scrollIntoView();
  }, [hash]);
  const imported = league.data?.league;
  const profiles = useData<{ items: {
    scoring_settings_id: string; teams: number; league_id: string;
    scoring: Record<string, number>; roster_positions: string[];
  }[] }>("/scoring-profiles");
  const [choice, setChoice] = useState(() => localStorage.getItem(scoringPreference) || "");
  const option = profiles.data?.items.find(row => row.scoring_settings_id === choice);
  return (
    <>
      <Heading
        title="Settings & sources"
        sub="Publication provenance, scoring rules and model limitations."
      />
      <section id="strategy-model">
        <Panel title="Strategy model details">
          <p>Current and future scores combine weighted comparisons against the league. Input coverage measures the share of model weights with available inputs. It does not measure forecast accuracy.</p>
          <p>A score of 65% marks a strong outlook and 25% or less marks a low outlook. Before simulation, the current score uses roster inputs. Simulations add available playoff and championship probabilities.</p>
          {strategy ? <>
            <label>Team breakdown<select value={strategy.team_id} onChange={event => selectStrategyTeam(Number(event.target.value))}>
              {reports.map(row => <option key={row.team_id} value={row.team_id}>{row.name}</option>)}
            </select></label>
            <StrategyScores report={strategy} />
          </> : <p>Connect a supported league to inspect team scores and model inputs.</p>}
        </Panel>
      </section>
      <Panel title="League scoring configuration">
        {!profiles.data ? <State {...profiles} /> : (
          <form className="filters" onSubmit={event => {
            event.preventDefault();
            if (option) localStorage.setItem(scoringPreference, option.scoring_settings_id);
            else localStorage.removeItem(scoringPreference);
            window.location.reload();
          }}>
            <label>Published scoring profile
              <select value={choice} onChange={event => setChoice(event.target.value)}>
                <option value="">Server default</option>
                {profiles.data.items.map(row => <option key={row.scoring_settings_id} value={row.scoring_settings_id}>
                  {row.teams}-team · {row.scoring.rec || 0} PPR · league {row.league_id}
                  {row.scoring.bonus_rec_te ? " · TE premium" : ""}
                </option>)}
                {choice && !option && <option value={choice} disabled>Saved profile unavailable</option>}
              </select>
            </label>
            <button type="submit" className="primary" disabled={!!choice && !option}>Save scoring profile</button>
          </form>
        )}
        <p>Settings are saved in this browser. Each profile uses its own scoring rules, roster slots and model publication.</p>
        {option && <p>Roster slots · {option.roster_positions.join(", ")}</p>}
      </Panel>
      {!p ? (
        <State {...d} />
      ) : (
        <>
          <div className="grid">
            <Panel title="Active analytical publication">
              {d.data && <PublicationCoverage data={d.data} />}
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
          <Panel title="Imported Sleeper league">
            {imported ? <>
              <p>{imported.name} · {imported.season}</p>
              <p>These are the connected league’s settings. Analysis uses the active publication above.</p>
              {!imported.compatible && <p role="status">{imported.differences.join(" · ")}</p>}
              <details><summary>Imported scoring and lineup</summary>
                {imported.roster_positions?.length ? <p>{imported.roster_positions.join(", ")}</p> : null}
                <Table heads={["Rule", "Sleeper points"]}>
                  {Object.entries(imported.scoring_settings ?? {}).sort().map(([rule, value]) =>
                    <tr key={rule}><td>{rule}</td><td>{value}</td></tr>)}
                </Table>
              </details>
            </> : <p><Link to="/#connect-league">Connect or review a Sleeper league</Link></p>}
          </Panel>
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
  active_assets_without_weekly_projection: number;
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
    projection_coverage_complete: boolean;
    playoff_limitation: string | null; qualification_limitation?: string | null; championship_limitation?: string | null; playoff_source: string | null; assumptions: string[];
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
  legs: { identity: string; kind: Leg["kind"]; name: string; trade_value: number; weekly_risk?: {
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
      {risk.interval_80 && <Chart unit="Weekly fantasy points · 80% interval"
        data={[
          { label: "Lower", value: risk.interval_80[0] },
          { label: "Expected", value: risk.expected },
          { label: "Upper", value: risk.interval_80[1] },
        ]} />}
      <p>{risk.interval_method}. Volatility source is {risk.volatility_source}.</p>
      <p>{risk.recorded_games} observed games. {risk.calibration_sample} {risk.segment} calibration errors.
        {" "}Held-out baseline MAE {fmt(risk.baseline_validation.mae)} and coverage {percent(risk.baseline_validation.coverage)}
        {" "}across {risk.baseline_validation.sample_size} forecasts.</p>
      <details><summary>Projection model</summary><p>{risk.model}</p></details>
    </>}
  </Panel>;
}
const suggestionKey = (item: Suggestion) => item.legs.map(side => side.map(leg => leg.identity).join("+")).join("|");

function TradeSuggestions({ leagueId, rosterA, rosterB, bracket, seed, strategyTrials, fairness, load, selected }: {
  leagueId: string; rosterA: number; rosterB: number; bracket: string; seed: string; strategyTrials?: number; fairness: number;
  load: (item: Suggestion) => void; selected: Suggestion | null;
}) {
  const params = new URLSearchParams({ roster_a: String(rosterA), roster_b: String(rosterB),
    seed, fairness: String(fairness / 100) });
  if (bracket !== "auto") params.set("bracket", bracket);
  if (strategyTrials) params.set("strategy_trials", String(strategyTrials));
  const path = "/leagues/" + leagueId + "/trade-recommendations?" + params;
  const [requested, setRequested] = useState(false);
  const data = useData<{ result: { items: Suggestion[]; evaluated: number; reason?: string } }>(requested ? path : null);
  const result = data.data?.result;
  return <Panel title="Trade recommendations">
    <button type="button" disabled={requested && !result && !data.error} onClick={() => {
      if (requested) data.retry();
      else setRequested(true);
    }}>{result ? "Refresh recommendations" : "Generate recommendations"}</button>
    {requested && (!result ? <State {...data} /> : !result.items.length ? <p>{result.reason}</p> : <>
      <p>{result.items.length} suggestions from {result.evaluated} eligible packages. Suggestions use formula-based pick values and paired simulation draws.</p>
      <ul className="recommendation-list">
        {result.items.map(item => <li key={suggestionKey(item)}>
          <button type="button" aria-pressed={selected !== null && suggestionKey(selected) === suggestionKey(item)}
            onClick={() => load(item)}>
            {item.legs[0].map(leg => leg.name).join(" + ")} for {item.legs[1].map(leg => leg.name).join(" + ")}
          </button>
        </li>)}
      </ul>
    </>)}
  </Panel>;
}

function RecommendationImpact({ item, fairness }: { item: Suggestion; fairness: number }) {
  return <details><summary>Paired outcomes and asset risk</summary>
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
          {team.before.name} projected remaining-season starters {starterPoints(team.before.horizons[0])} to{" "}
          {starterPoints(team.after.horizons[0])} points. Sends {fmt(i === 0 ? item.side_a_value : item.side_b_value)} in trade value.
        </p>)}
        <ul>{item.legs.flat().map(leg => leg.weekly_risk && <li key={leg.identity}>
          {leg.name} weekly projection {fmt(leg.weekly_risk.expected)}. Availability {percent(leg.weekly_risk.availability_assumption)}
          {" "}({leg.weekly_risk.injury_status} report). Volatility {fmt(leg.weekly_risk.volatility)}.
          {" "}Lower 80% interval endpoint {fmt(leg.weekly_risk.interval_80?.[0])}.
        </li>)}</ul>
  </details>;
}
function RecordDistributions({ rows }: { rows: SeasonTeam[] }) {
  const { roster, setRoster } = useLeague();
  const selected = rows.find(row => row.team_id === roster) ?? rows[0];
  if (!selected) return null;
  return <details><summary>Final record and seed distributions</summary>
    <label>Distribution team<select value={selected.team_id} onChange={e => setRoster(Number(e.target.value))}>
      {rows.map(row => <option key={row.team_id} value={row.team_id}>{row.name}</option>)}
    </select></label>
    <Table heads={["Record", "Probability"]}>{selected.record_distribution.map(row =>
      <tr key={[row.wins, row.losses, row.ties].join("-")}><th scope="row">{row.wins}-{row.losses}-{row.ties}</th>
        <td>{percent(row.probability)}</td></tr>)}</Table>
    <Table heads={["Seed", "Probability"]}>{selected.seed_distribution.map((p, i) =>
      <tr key={i}><th scope="row">{i + 1}</th><td>{percent(p)}</td></tr>)}</Table>
  </details>;
}

function OverviewSimulation() {
  const { league, controls, setControls, simulation: data, simulationSelection: selection, runSimulation } = useLeague();
  const d = data.data;
  const [order, setOrder] = useState<Sort>({ column: 2, descending: true });
  const rules = league.data?.league.playoff_rules;
  const observed = new Map(league.data?.league.teams.map(t => [t.id, t.sleeper_record]));
  const teams = sortedRows(d?.simulation.teams ?? [], order, row => {
    const record = observed.get(row.team_id);
    return [row.name, record ? record.wins + record.ties / 2 : null, row.expected_wins,
      row.playoffs?.probability, row.championship?.probability, row.vacant_slot_weeks];
  });
  const running = Boolean(selection && !d && !data.error);
  return <>
    <Panel title="Season simulation">
      <form onSubmit={event => { event.preventDefault(); runSimulation(); }}>
        <div className="filters">
          <button className="primary" type="submit" disabled={running}>
            {running ? "Simulating..." : d ? "Refresh simulation" : "Run simulation"}
          </button>
          {rules && !rules.mode && rules.single_week && !rules.qualification_reason &&
            <label>Playoff bracket confirmation<select value={controls.bracket} onChange={e => setControls({ ...controls, bracket: e.target.value })}>
              <option value="auto">Use qualification rules only</option><option value="fixed">Confirm fixed bracket</option>
              <option value="reseed">Confirm reseeding</option>
            </select></label>}
        </div>
        <details><summary>Advanced simulation settings</summary>
          <div className="filters">
            <label>Trials<input type="number" min="100" max="5000" required value={controls.trials}
              onChange={e => setControls({ ...controls, trials: e.target.value })} /></label>
            <label>Seed<input type="number" min="0" max="4294967295" required value={controls.seed}
              onChange={e => setControls({ ...controls, seed: e.target.value })} /></label>
          </div>
        </details>
      </form>
      {!rules ? <p>Restart the API to import Sleeper playoff settings automatically. Regular-season simulations are available.</p> :
        rules.mode ? <p>Sleeper playoff seeding: {rules.mode === "fixed" ? "Default (fixed bracket)" : "Re-seed"}.</p> :
        <p>Sleeper's seeding mode is unresolved. Qualification and championship availability are reported separately.</p>}
    </Panel>
    {selection && (!d ? <State {...data} /> :
      <Panel title="Standings and probabilities">
        {d.simulation.projection_coverage_complete === false && <p className="notice">
          Partial simulation coverage. {d.simulation.teams.reduce((count, team) =>
            count + (team.active_assets_without_weekly_projection ?? 0), 0)} active roster assets have no weekly projection.
        </p>}
        {d.simulation.qualification_limitation && <p className="notice">Qualification: {d.simulation.qualification_limitation}</p>}
        {d.simulation.championship_limitation && <p className="notice">Championship: {d.simulation.championship_limitation}</p>}
        {!rules && d.simulation.playoff_limitation && <p className="notice">{d.simulation.playoff_limitation}</p>}
        <p>{d.simulation.playoff_source && <>Playoff source: {d.simulation.playoff_source}. </>}Parentheses show 95% simulation sampling intervals.</p>
        {teams.length > 0 && teams.every(row => row.playoffs) && <Chart unit="Playoff chance (%)"
          data={teams.map(row => ({ label: row.name, value: 100 * (row.playoffs?.probability ?? 0) }))} />}
        <Table heads={["Team", "Actual record", "Expected wins", "Playoffs", "Championship", "Projected lineup gaps"]}
          sort={{ value: order, choose: column => setOrder(nextSort(order, column, column >= 1 && column <= 4)) }}>
          {teams.map(row => {
            const record = observed.get(row.team_id);
            return <tr key={row.team_id}><th scope="row">{row.name}</th>
              <td>{record ? [record.wins, record.losses, record.ties].join("-") : "Unavailable"}</td>
              <td>{fmt(row.expected_wins, 2)}</td><td><OddsCell odds={row.playoffs} /></td>
              <td><OddsCell odds={row.championship} /></td><td>{row.vacant_slot_weeks}</td></tr>;
          })}
        </Table>
        <p>Projected lineup gaps count empty starter slots across simulated weeks. One open slot across two weeks counts as two.</p>
        <details><summary>Simulation methodology</summary>
          <p>{d.simulation.trial_count.toLocaleString()} trials, seed {d.simulation.seed}.
            Completed weeks {d.simulation.completed_weeks.join(", ") || "none"}.
            Remaining weeks {d.simulation.remaining_weeks.join(", ") || "none"}.</p>
          <p>Run at {new Date(d.simulation.as_of).toLocaleString()}. Publication cutoff week {d.provenance.model_cutoff}.
            Weekly coverage {d.weekly_coverage} assets. Request {fmt(d.request_seconds, 2)} seconds.</p>
          <ul>{d.simulation.assumptions.map(assumption => <li key={assumption}>{assumption}</li>)}</ul>
          <Table heads={["Team", "Starter-slot weeks without a known injury status"]}>
            {teams.map(row => <tr key={row.team_id}><th scope="row">{row.name}</th>
              <td>{row.unknown_availability_starter_weeks}</td></tr>)}
          </Table>
          <p>An unknown availability count means the injury-status entry was missing.</p>
        </details>
        <RecordDistributions rows={d.simulation.teams} />
      </Panel>
    )}
  </>;
}

function OverviewStrategy() {
  const { simulation, publication, league } = useLeague();
  const [order, setOrder] = useState<Sort | null>(null);
  const reports = simulation.data?.strategy.teams ?? league.data?.analysis.teams ?? [];
  if (!reports.length || !publication) return null;
  const ranked = sortedRows(reports, order, row =>
    [row.name, strategyLabel(row.classification ?? ""), row.horizons[0].points, row.horizons[1].points, row.draft_value, strategyReason(row)]);
  return <Panel title="Team strategy">
    <p>{simulation.data ? "Classifications include available playoff odds." :
      "Classifications use roster projections. Run a simulation to include playoff odds."}{" "}
      <Link to="/settings#strategy-model">Strategy model details</Link> are in Settings &amp; Sources.</p>
    <Table heads={["Team", "Classification", period(publication.season_id, 0), period(publication.season_id, 1), "Draft capital", "Why this classification?"]}
      sort={{ value: order, choose: column => setOrder(nextSort(order, column, column >= 2 && column <= 4)) }}>
      {ranked.map(row => <tr key={row.team_id}><th scope="row">{row.name}</th><td>{strategyLabel(row.classification ?? "Unavailable")}</td>
        <td>{starterPoints(row.horizons[0])}</td><td>{starterPoints(row.horizons[1])}</td>
        <td>{fmt(row.draft_value)}</td><td><StrategyExplanation report={row} /></td></tr>)}
    </Table>
    <p>Rest-of-season points cover remaining games.</p>
  </Panel>;
}

function TradeContext({ teamId }: { teamId: number }) {
  const { simulation, league } = useLeague();
  const report = simulation.data?.strategy.teams.find(row => row.team_id === teamId);
  const roster = league.data?.analysis.teams.find(row => row.team_id === teamId);
  return <Panel title={(roster?.name ?? "Team") + " context"}>
    {!roster ? <p>Select a team to inspect its roster.</p> : <>
      <p><strong>{roster.name}</strong> · {(report?.classification ?? roster.classification) ? strategyLabel(report?.classification ?? roster.classification ?? "") : "Strategy unavailable"}</p>
      {!report && <><p>Starter rank this season: {roster.horizons[0].league_rank ?? "Unavailable"}.
        {" "}Next season: {roster.horizons[1].league_rank ?? "Unavailable"}.
        {" "}Filled starters: {roster.horizons[0].filled}/{roster.horizons[0].slots}.</p>
      <p><StrategyExplanation report={roster} /></p>
      <p><Link to="/">Run the league simulation</Link> for volatility and strategy factors.</p></>}
        {report && <>
          <p>{report.direction} <StrategyExplanation report={report} /></p>
          <p>Average weekly volatility {fmt(report.projected_weekly_volatility)} across {report.risk_sample} active assets.</p>
          <DepthTable report={report} />
        </>}
      {!report && <DepthTable report={roster} />}
    </>}
  </Panel>;
}

function DepthTable({ report }: { report: Report }) {
  return <Table heads={["Position", "Active", "Required", "Points over replacement", "Depth"]}>
    {report.depth.map(depth => <tr key={depth.position}><th scope="row">{depth.position}</th>
      <td>{depth.active}</td><td>{depth.required}</td><td>{fmt(depth.replacement_gaps[0])}</td>
      <td>{depth.need ? "Need" : depth.replacement_gaps[0] != null && depth.replacement_gaps[0] > 0 ? "Strength" : "Review"}</td>
    </tr>)}
  </Table>;
}

function LegacyLeagueRoute({ destination }: { destination: string }) {
  const [params] = useSearchParams();
  const { select } = useLeague();
  const requested = params.get("id") ?? params.get("league");
  const rosterId = Number(params.get("roster"));
  const ready = useRef(false);
  useEffect(() => {
    if (!ready.current && requested && leagueIdPattern.test(requested)) {
      ready.current = true;
      select(requested, rosterId);
    }
  }, [requested, rosterId, select]);
  return <Navigate to={destination} replace />;
}

function TradeEntry() {
  const [params] = useSearchParams();
  const { scope } = useLeague();
  if (params.has("league")) {
    const next = new URLSearchParams(params);
    next.delete("league");
    next.set("mode", "rosters");
    return <LegacyLeagueRoute destination={"/trade?" + next} />;
  }
  return <TradePage key={scope} />;
}

function App() {
  const context = useLeagueState();
  const { profile: d, publication: p, league, scope } = context;
  return (
    <LeagueContext.Provider value={context}>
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
              <>Publication · <ProfileLine profile={p} /></>
            ) : d.error ? (
              "Publication unavailable"
            ) : (
              "Loading profile…"
            )}
          </span>
          <Link to="/#connect-league">{league.data?.league.name ?? (context.id ? "Change league" : "Connect league")}</Link>
          {p && (
            <span className="live">
              {p.season_id} · Cutoff week {p.cutoff_week} · Published{" "}
              <time dateTime={p.published_at}>{new Date(p.published_at).toLocaleString()}</time>
            </span>
          )}
        </div>
        <div id="app-toasts" />
        <main id="main">
          {league.data?.league.compatible && <NoticeToast key={scope} label="League compatibility" success>
            <strong>{league.data.league.name} · {league.data.league.season}</strong>
            <div>Compatible with the published valuation profile</div>
          </NoticeToast>}
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/rankings" element={<Rankings />} />
            <Route path="/asset/:id" element={<AssetDetail />} />
            <Route path="/picks" element={<Picks />} />
            <Route path="/roster" element={<LeaguePage key={scope} />} />
            <Route path="/league" element={<LegacyLeagueRoute destination="/roster" />} />
            <Route path="/trade" element={<TradeEntry />} />
            <Route path="/outlook" element={<LegacyLeagueRoute destination="/" />} />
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
    </LeagueContext.Provider>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
