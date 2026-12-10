# web

## Purpose
The SvelteKit frontend. It shows the dashboard (`/`): depot value, value against cost over time,
key figures, distribution, holdings and strategies. It also keeps the config page (`/config`), the
import page (`/import`) and a style guide (`/styleguide`). It is the display layer only.

It is not responsible for finance logic. Parsing, checks, totals, percentages and money
arithmetic happen in Python. The UI never recalculates a total, a fee, a gain or a check.

## Interface
- `src/routes/+page.svelte`: the dashboard. Loads `getDashboard()` once and holds one state
  (loading, empty, error, ready). Shows banners for a failed check, then the `top` cards, the
  sub-tabs and the cards of the active tab. It knows no card by name.
- `src/routes/config/+page.svelte`: `Tabs` with "Strategies", "Country & sector data" and "Goal"
  over `src/lib/config/StrategiesEditor.svelte`, `ExposureEditor.svelte` and `GoalEditor.svelte`.
  `?tab=exposure` or `?tab=goal` opens that one. A visited editor stays mounted, so unsaved input
  survives a tab change. `config/percent.ts` reads and adds the typed percentages for the first
  two. The editors are not dashboard cards.
- `src/routes/import/+page.svelte`: the import page. A `Card` says where the PDFs go and what the
  one button does, including that it goes online. The button calls `runImport()`; while it runs
  it is disabled and a spinner shows (still under `prefers-reduced-motion`). Then one `Banner`
  per step (import, securities, prices): `info` for success or a skipped step, `warn` for failed
  tickers or a securities error, `critical` for a failed import, fetch or request. The securities
  banner is left out when that step did not run. A dashboard link shows when no file failed.
  There is no file picker and no upload. Leaving the page does not stop a run.
- `src/routes/styleguide/+page.svelte`: every token, component and chart in each state, with the
  theme toggle. Local only, shows no personal data.
- `src/routes/+layout.svelte`: top bar (brand, Dashboard, Import and Config links, the settings
  menu) and the two style imports. `src/routes/+layout.ts` sets `ssr = false`.
- `src/lib/api.ts`: `runImport()`, `getDashboard()`, `getScope(id)`, `getStrategies()`,
  `saveStrategies(body)`, `getPlan(id, mode, amount, target)`, `getExposure()`,
  `saveExposure(body)`, `getGoal()`, `saveGoal(body)`, `uploadGoalImage(file)`,
  `goalImageUrl(name)`, `ApiFailure` (an `Error` that carries the `ApiError`) and
  `errorMessage(error)`, the text the editors show for a failed call. All calls go through one
  `request` helper.
- `src/lib/scopes.svelte.ts`: `scopeStates(data, ids)` gives a card the figures of each picked
  scope, with `figures: null` while loading and `error` after a failure. `DEPOT` uses the loaded
  dashboard. Answers are cached per loaded dashboard object; a failure is not cached.
- `src/lib/i18n/`: the UI text. `en.ts` (`en`, and `type Messages = typeof en`), `de.ts`
  (`de: Messages`, so a missing or extra key fails `svelte-check`) and `i18n.svelte.ts`
  (`Language`, `languages`, `language()`, `messages()`, `setLanguage()`). A message is a string,
  or a function when it has a number, a name or a plural. `labels.ts` translates what the server
  sends as text for its own rows: `sliceLabel(row, t, { sector })`, `sectorLabel(name, t)`,
  `scopeLabel(scope, t)` and `scopeChoices(scopes, t)` for `ScopePicker`. The user's own text is shown as sent.
- `src/lib/format.ts`: `formatAmount`, `formatDate`, `formatSigned`, `formatPercent`,
  `formatQuantity`, `direction`, `tone` (the colour class of a signed figure, empty for a missing
  one). All for de-DE display.
- `src/lib/cards/`: `registry.ts` (`cards: { id, component, span, tab }[]`, `tabs: TabId[]`;
  their names are the `cards` and `tabs` messages under the same ids), `HeroCard`,
  `KpiRow`, `DistributionCard`, `HoldingsCard`, `PerformanceCard`, `BenchmarkCard`,
  `GoalCard`, `ProjectionCard`, `StrategyCard`, `TradesCard`, `DividendsCard`. Each card takes
  `{ data: DashboardResponse }`.
- `src/lib/components/ui/`: `Card`, `StatTile`, `Delta`, `SegmentedControl`, `Tabs`, `Banner`,
  `EmptyState`, `ThemeToggle`, `SettingsMenu`, `DataTable`, `ScopePicker`. No route knowledge. `ScopePicker`
  takes `scopes: { id, label }[]`, a bindable `selected: string[]`, `multiple` and `max` (4); it
  is native radios or checkboxes, and at least one stays picked. `Tabs` takes
  `tabs: { id, label }[]`, a bindable `value`, `ariaLabel`, `panelId` and `onchange`.
- `src/lib/components/charts/`: `LineChart` (series, scrubbing, table twin, an optional `band`
  and `reference` line; tones `series-1..4` for comparisons, which get no label at the line's end;
  `currency` defaults to EUR and is `null` for an index; a point's `value` is `null` where it is
  unknown, which breaks the line there and prints `–` in the table), `PieChart` (`rows: { label, kind, value,
  weight_pct }[]`, `ariaLabel`; a donut with the largest or hovered slice in the centre, a legend
  with every share and a table twin), `RankedBars`, `BarsPie` (`rows` as for `RankedBars` plus a
  share and a `kind`, `shape: 'bars' | 'pie'`; the change between them is animated; `at`, 0 to 1, holds it
  still).
  `charts/morph.ts` has the shapes of that animation, `charts/tones.ts` the colour of a part for
  both pie charts, as a class that `styles/base.css` turns into `--tone`.
- `src/lib/styles/tokens.css`, `base.css`: all design values, and the reset.
  `base.css` also holds the classes of the three `/config` editors: `pill-button` (with
  `primary`), `editor-actions` and `editor-note`. They are global, so an editor never styles a
  button by element name and the rules cannot leak into a child component.
- `src/lib/generated/api-types.ts`: generated from the Python models. Import types from here only.

## How it works
1. The page calls `GET /api/dashboard` on a **relative** URL. In dev, Vite forwards `/api` to
   `127.0.0.1:8000` (see `vite.config.ts`). The backend reads the folder in `GIBBON_FINANCE_DATA_DIR`.
2. A non-2xx response is parsed as `ApiError` and thrown as `ApiFailure`, only when the body has
   a string `message`. A network error, a non-JSON body (the host check's plain-text 400, a
   proxy's page) or JSON of another shape (FastAPI's `detail`) becomes an `ApiFailure` with kind
   `parse_error` and the status.
3. `data.empty` shows an empty state with the next step. Otherwise the cards render from the same
   `data`. A card with missing data shows its own `EmptyState`. Cards with `tab: 'top'` (depot
   value, goal) are always shown; below them `Tabs` picks one of `tabs` (Holdings, Performance,
   Benchmark, Projection, Strategy, Trades, Dividends). A tab's cards are mounted on its first visit
   and only hidden after that. All grids use the same column rules. The tab is read from `?tab=` and written with
   `goto('?tab=…', { replace: true, reset: false })`: a reload keeps it, Back does not walk
   through tabs, and scroll and focus stay. A missing or unknown value shows `holdings`.
   `Tabs` is an ARIA tab list: one tab stop, arrow keys, Home and End select; it scrolls sideways
   when it does not fit.
4. `HeroCard` shows the newest value, its gain, the as-of date and how the value was made ("N of M
   positions at market price, K from the statement of …", "N positions have no value yet"). A
   warning `Banner` appears when the oldest price used is over a week old. Moving over the chart (or
   dragging, or the arrow keys) swaps in that point's value, cost and date, using the strings the
   API sent. Leaving restores the newest. The range pills (YTD, 1Y, 3Y, Max; each offered only with
   two points) sit above the chart and only crop the x-axis. YTD starts on 1 January of the newest
   point's year.
5. `BenchmarkCard` (after `PerformanceCard`) compares the user's depot with one benchmark at a
   time: tiles for the user's XIRR, the benchmark's and the difference, a value table, and a
   `LineChart` of both values (yours `accent`, the benchmark `context`). A benchmark selector
   shows when two or more could be simulated; the dividends switch when one has dividend data. A
   benchmark that could not be simulated is listed with its reason. Without `benchmarks.csv` the
   card shows an `EmptyState`. With `benchmark_error` (a broken `benchmarks.csv`, or a broken cache
   file of a benchmark) it shows a warn `Banner` with the text, like the goal card; the rest of the
   dashboard is unaffected.
6. `LineChart` places marks with `d3-scale` and `d3-shape` and draws plain SVG. Without an
   `onScrub` it prints the selected values and date in a line above the plot (`aria-hidden`; the
   slider's `aria-valuetext` carries them for screen readers); the line keeps its height when
   empty. The y labels have as many decimals as the tick step needs (at most 2) and a unit above
   them: `€`, the currency code, or "Index" for `currency: null`. The table twin
   below it holds the same values as text. The optional `band` (`label`, `lower`, `upper`) is an
   area under the lines (`--chart-band` at low opacity); the optional `reference` (`label`,
   `value`) is a dashed horizontal line (`--chart-reference`). Both widen the domains and appear
   in the table twin (two columns, and a footer row).
   `GoalCard` (after `HeroCard`, `side`) shows the user's picture of the current value (the API
   names it; it swaps at its threshold, without a transition), the progress as a bare
   percentage and, with a target date, when the base case reaches the goal, without saying whether
   that is in time. Title (as large as the number), number and that sentence are centred;
   neither the target date nor the valuation date is printed. The picture is shown
   whole at card width, at most 24rem high; one that does not load is replaced by a note. Without
   pictures a note links to Config → Goal.
   `ProjectionCard` (after `BenchmarkCard`) shows the three rates with their source years, a
   `LineChart` (base as the line, pessimistic to optimistic as the band, the target as the
   reference), a table of when each case reaches the goal, and a "Nominal / Today's money"
   switch only when `inflation_pct` is set. Without a goal, or (projection) with fewer than two
   full years, the card shows an `EmptyState` with the reason. With `goal_error` (a broken
   `goal.json`, or a leftover `goal.toml`) the goal card shows it in a warning `Banner`, and the
   projection card points there.
   A case with `held_at_base` is described as the base rate, not as an average of its years.
7. **Scopes.** Performance (several), Benchmark and Projection (one) have a `ScopePicker` over
   `data.scopes` when there is more than the depot. The depot is the default and needs no request.
   With two or more scopes the performance card draws each one's `twr_index` and a table of XIRR
   and TWR with and without dividends, and says that each line starts at 100 on its own first
   date. "Without single stocks" says how many unclassified positions it includes. The projection
   of a scope says that the monthly contribution is scaled to its share of the depot.
8. **Strategies in Holdings.** The table has one row per strategy (totals from `data.strategies`)
   that expands to its members, then the other positions. The distribution gets a "Strategy" view.
   With `data.strategies_error` the page shows a warning `Banner` with a link to `/config`.
9. **`StrategyCard`** picks a strategy, warns when a member is outside the band (naming the one
   furthest off) and shows value, target, actual, deviation, trade and share after. "Buy only"
   without an amount offers two tiles, back inside the band and exact targets; an amount, or
   "Buy & sell", changes the plan. Every trade comes from `getPlan`, 300 ms after the last change,
   and a plan that no longer matches the choices is not shown; a late answer to an earlier choice is
   dropped. The card names the date of the oldest value the plan rests on. "Buy & sell" adds the estimated
   realised gain and "Before fees and tax". Without a strategy: an `EmptyState` linking to
   `/config`. A strategy that cannot be checked says why and offers no plan.
10. **Strategy editor.** Both editors are `inert` while a save is pending, because the answer
    replaces the drafts. It loads `getStrategies()`. An unreadable file shows a `Banner` and no
    editor, so it is never overwritten. Candidates have a checkbox and a weight; an ETF in another
    strategy is disabled with "in <name>". Save sends all strategies and stays disabled until each
    has a name, an ETF and weights of exactly 100 (a comma is accepted). Delete of a saved
    strategy asks first and saves at once. A new id is a slug of the name; an id never changes on
    a rename.
11. **Exposure.** `StrategyCard` ends with two `PieChart`s, countries and sectors, with the
    oldest factsheet date and how many holdings have no data. Without any data of a kind it says
    so and links to the editor. `data.exposure_error` shows a warning `Banner` there. The editor
    has per ETF a date and rows of country (free text, suggesting names already used) or sector
    (a list from the server) with a share, and says how much is entered. Save sends every ETF
    that has rows; it is disabled while one is incomplete or adds up to more than 100.
    **Goal editor.** `GoalEditor` has the target, target date, monthly amount, base rate, years
    and inflation, and the ordered pictures: a thumbnail, "from X %" (the same rule as the
    server's, for display only), up, down and Remove. Chosen files are uploaded one after the
    other and appended; a wrong type or size is refused before sending, because the server answers
    a wrong type with its general "forbidden". Nothing is part of the goal until Save, which stays
    disabled while a value is invalid or an upload runs. Amounts take at most two decimals, so a
    thousands separator is refused rather than misread. A file that cannot be read shows a
    `Banner` and no form.
12. **Distribution.** The card has its own full-width row (the pie is at most 220 px wide, so
    nothing needs capping). `DistributionCard` has "Bars / Pie" beside its title; bars are the default
    and the choice is kept in `localStorage` (`gibbon-finance-distribution-shape`). `BarsPie` draws one
    path per row over a list that holds every label, value and share as text. Switching, each bar
    turns and bends into its slice, the rows move below the ring as its legend, and the one bar
    colour fades into the slice colours. It takes `--motion-draw`, and is instant under
    `prefers-reduced-motion`.
13. **Settings.** The gear in the top bar opens `SettingsMenu`, a native `popover` (Escape and a
    click outside close it) with the theme and the language, one compact row each. Both use
    `SegmentedControl` with `plain` (text only, the choice underlined like the current page; user,
    2026-12-08); `ThemeToggle` passes `plain` on. The theme is `system` by default.
    `ThemeToggle` stores `light` or `dark` in `localStorage` (`gibbon-finance-theme`) and sets
    `data-theme` on `<html>`. An inline script in `app.html` sets it before the first paint. The
    language is English by default, stored as `gibbon-finance-language`; the layout sets `<html lang>`.
    It changes at once, without a reload, so unsaved input stays. No script in `app.html` is
    needed for it: with `ssr = false` nothing is painted before the app runs.

## Decisions and reasons
- **Own typed dictionaries, not a library** (2026-12-08). Two languages with one plural rule
  (one, other): a missing key fails `svelte-check`, and a function handles numbers. Rejected:
  svelte-i18n and Paraglide (a dependency and a build step), JSON files (no types, no functions).
- **Formats stay German in every language** (user). They match the bank's documents. The one
  translated part of a number or date is the month name on a chart's x-axis, which is why
  `LineChart` formats its own ticks. It keeps only ticks at midnight, so no date shows twice.
- **The UI branches on codes, never on server text.** Rows have `kind`, scopes have `kind`,
  reasons and problems are codes. A label that is the user's own text is never translated.
- **Types come from Python.** `just types` regenerates `generated/api-types.ts` from the
  Pydantic models. Never edit that file by hand. A stale file fails `just types-check`.
- **One exception to "no arithmetic": the editors add the typed percentages** to show the total
  and enable Save. They use whole millionths (`BigInt`), and the server checks the sum again.
- **Money is a string and the UI does no arithmetic.** Totals, percentages, weights and the
  "Other" row come from Python, already rounded to cents by the API. Sign comes from the string
  (`direction`). `Number(value)` is used only to place marks (bar widths, chart positions).
  Rejected: summing or subtracting in TS, which would hide rounding.
- **Decimal places come from the value.** `formatAmount` keeps the printed places (at least 2), so
  the API must round before it sends. A quantity uses `formatQuantity` (its own places).
- **Relative `/api` URLs only.** The page cannot call another origin, even by accident.
  `just privacy-check` also rejects absolute URLs in `src`. So do not write `xmlns="http://…"`
  on an inline `<svg>`; Svelte does not need it.
- **CSP is set in `vite.config.ts`.** SvelteKit 3 no longer reads `svelte.config.js`. The
  directives are `connect-src 'self'`, `img-src 'self' data:`, `font-src 'self'`,
  `form-action 'self'` and `frame-ancestors 'none'`. There is no `script-src`, so the inline theme script is allowed.
- **The dev server sends no CORS headers and forbids framing.** `server.cors: false` in
  `vite.config.ts`: Vite's default CORS lets a page on another local port read `/api` through the
  proxy. The CSP has `frame-ancestors 'none'`. Not `server.headers`: Vite does not add those to the
  pages SvelteKit serves. The CSP is a real header in dev; in a `<meta>` tag browsers would ignore
  `frame-ancestors`. Vite logs the URL of a failed proxy request; a `customLogger` in
  `vite.config.ts` cuts the query string from that line, because the plan request carries the
  amount in it. Vite's default host check (only `localhost` and IP hosts) stays on. The write
  guard in the API needs port 5173: see the API doc.
- **Plain CSS, no UI library, no web fonts.** `system-ui` is the font. Nothing loads from outside.
- **Design tokens hold every colour, size and duration.** `src/lib/styles/tokens.css` is the only
  file with hex, pixel or duration values. Light is the default; dark is declared twice (system
  setting and `data-theme="dark"`) with equal values. `tests/test_design_tokens.py` checks the
  WCAG contrast of the text, accent and mark pairs and that the two dark blocks match. The one
  exception to "no pixel outside tokens" is a media query, which cannot read a variable: the
  breakpoints 640px and 1024px are written out there. The chart's geometry (margins in SVG user
  units) is in the component, because it is coordinates, not CSS. `BarsPie` is the widest case:
  its row, bar and key sizes are pixel constants and its list has a pixel line height, because the
  drawing must place itself against that text. `KEY` there equals `--space-3`.
- **Orange is the brand and never means direction.** Gain is green, loss crimson, always with a
  sign and an arrow (`Delta`). The value line does not change colour with direction.
- **Categorical `--series-1..4` passed the `dataviz` validator (2026-11-06)** in both themes
  (`--mode light --surface "#FFF8F1"`, `--mode dark --surface "#15100C"`): lightness band, chroma
  floor, CVD separation, normal-vision floor, contrast. The first draft failed the chroma floor
  (teal) and the dark lightness band, so teal became blue and the order is orange, blue, gold,
  purple. The scope comparison uses them.
- **`--series-5..7` and `--series-other` passed the `dataviz` validator (2026-12-08)** with
  `--series-1..4` as one set of seven, in both themes with the same flags as above: lightness
  band, chroma floor, CVD separation (worst neighbours 18.5 light, 11.9 dark), normal-vision
  floor, contrast. The grey for "Other" is not a categorical hue, so it was checked on its own:
  at least 3:1 on page and card, and a CVD distance of at least 8 to each of the seven.
- **A pie has at most seven colours, a grey and a gap.** Slot colours are never reused. "No data"
  is hollow with a dashed edge, so a gap does not look like a country. Slices are separated by a
  stroke in the card's colour and named in the legend, so colour is never the only sign. That
  matters when a pie closes with slot 3 (gold) next to slot 1 (orange), which are close for some
  colour-blind readers.
- **Charts are our own SVG on `d3-scale`, `d3-shape`, `d3-array`.** This replaces the earlier
  "ECharts" note. The signature interaction is pointer scrubbing. ECharts' event for it
  (`updateAxisPointer`) is undocumented and its touch behaviour could not be confirmed. Native
  pointer events cover mouse and touch. CSS tokens apply to SVG directly, so a theme switch needs
  no JS bridge. Cost: about 250 lines of ours and no zoom. Revisit if iteration 6 or 7 needs more
  than lines and bands.
- **Straight segments, no smoothing.** Statement points are sparse; a curve would invent a path.
- **Unknown is "–", never a guess.** `cost`, `gain` and `realised` can be `null`. The hero then
  says the gain is not shown, the tiles show "–" with the reason, and the cost line breaks at
  those points (the hero passes every point; a null cost is left out of scale, labels and
  markers).
- **Ranked bars by default, a donut on request** (user, 2026-12-07). One hue, top 7 plus
  "Other (n)" from Python. Bars on one baseline compare better than slices, so they stay the
  default; the pie shows the same rows, one colour each, which is why there are at most seven.
- **The morph blends shape properties, not outline points** (position, turn, length, thickness,
  bend, round or flat ends; `morph.ts`). Blending 64 points of a bar into 64 points of a slice
  twisted every slice in the lower half of the ring into a sliver half-way. The turn takes the
  shorter way round.
- **The animation is Svelte's `Tween` with `quintOut`,** the same curve as `--ease-out`. It
  handles a switch back half-way. No own frame loop and no new dependency.
- **The distribution has five views, offered only when they say something.** Position is always
  there. Sector, Region, Class and Currency appear only if some row is not `Unclassified`, so a
  folder without a securities map shows no control and looks like before.
- **The holdings table shows the statement value beside a price.** Only when some holding is
  valued at a price. A wrong ticker then shows as a large gap. Each value says whether it is a
  price or a statement value, and its date.
- **The dividends card is labelled an estimate.** "Gross estimate. Withholding tax unknown." It
  says how many dividends in another currency were left out, and how many rest on an uncertain
  quantity. Its bars are scaled to the largest
  year; that division is for the bar length only.
- **The performance card shows "–" with a reason, never a made-up number.** A With/Without
  dividends control appears only when the cache holds dividends. Percentages arrive rounded and
  ranked; the card compares nothing. It says "Before tax", that TWR is estimated between N
  valuation dates, and how many securities have no dividend data.
- **The trades card ranks in Python.** A €, % and % p.a. control picks one of three rankings the
  API already sorted. Open positions are listed apart, as unrealised, and a sell whose gain does
  not match ING is tagged "unverified". With dividend data a "With dividends / Price only"
  control shows, with dividends first; each opened row then names its dividends ("–" when
  unknown), the card calls them a gross estimate and says how many rows count the price gain only.
  Each row shows only the name, the headline figure and an "unverified" tag when present; a click
  opens the date, days held, the other two measures and, with dividends, the price gain and the
  dividends (user, 2026-12-08).
- **Numbers do not count up.** Money never animates through intermediate values. The only motion
  is the line drawing once on load, the bars-to-pie morph, hover and press states, and the theme
  fade. All of it is off under `prefers-reduced-motion`.
- **A tooltip never gates a value.** Every chart has a `<details>` table twin and keyboard access
  (the chart is a `slider`: arrows, Home, End, Escape).
- **`ssr = false`.** A local app with one client; charts need the DOM.
- **At most four compared scopes.** There are four validated series colours.
- **Card registry.** A new feature adds one function, one API field and one card to `registry.ts`.
- **A visited tab stays mounted, hidden.** So a card keeps its switches when the tab changes. A
  tab that was never opened is not mounted. A hidden chart has width 0 and draws nothing; it
  redraws when shown. A reload still resets the switches.
- **Svelte 5 runes and snippets.** `$state` holds the page state. Snippets are used for cell
  rendering in `DataTable` and for `StatTile` values.

## Invariants and gotchas
- Never add an absolute URL to `src` (including comments). `just privacy-check` fails on it.
- The 5173 dev server must be running with the backend on 8000, or the page shows
  "backend is not reachable". `just dev-demo` runs both on the synthetic demo data.
- **The dashboard shows real numbers.** An agent never opens `just dev` with real data, calls
  `/api/dashboard`, or screenshots a page then. Agent checks use `just dev-demo` only.
- **The Import button goes online** under `just dev`. An agent never presses it there; under
  `just dev-demo` it only imports.
- Keep `formatAmount` for display only. Do not compare money strings in TS.
- Import a `.ts` module from a component with a relative path (`../format`); the `#lib/` alias is
  used for `.svelte` and `.css` files.
- A one-column grid needs `grid-template-columns: minmax(0, 1fr)`. With an auto track a long label
  widens the whole list past its card (seen in `RankedBars`); the ellipsis only works inside a
  track that cannot grow.
- `RankedBars` and `BarsPie` key their rows by position. Two securities can share a name, so a
  label is not unique.
- `BarsPie` places its drawing by fixed row heights in pixels. The list's line height is fixed to
  match; changing one means changing the other.
- `touch-action: pan-y` on the chart keeps vertical page scroll working while a horizontal drag scrubs.
- Read text in a component as `const t = $derived(messages())`. A plain `const` that holds text
  (column lists, options) must be `$derived`, or it keeps the old language.
- Do not read `messages()` in an `$effect` that fetches: a language change would fetch again.
- Keep state as codes, not sentences, so it follows the language. Server messages already stored
  (a failed load, a failed save) stay as they were.
- One key per sentence. Do not join translated pieces or change their case. A sentence around a
  link or `<code>` has a key before and after it; the `After` string carries its own leading space.
- A function in `de.ts` can ignore an argument and still type-check.
- `PieChart` keys rows by kind and label: the user's text can equal a translated "Other".

## How to extend
- **A new card:** write `src/lib/cards/<Name>Card.svelte` taking `{ data: DashboardResponse }`
  (handle missing data with `EmptyState`), add its name to `cards` in the dictionaries, and add
  one line to `cards` in `registry.ts` with a `span` and a `tab` (`top`, or a `TabId`). The page
  does not change.
- **A new tab:** add its name to `tabs` in the dictionaries and its id to `tabs` in
  `registry.ts`.
- **A new API field:** change the Python model, run `just types`, then use the new field. The
  type checker (`pnpm --dir web check`) shows every place that needs it.
- **A new pie:** pass `PieChart` rows from the API, at most seven besides "Other" and "No data".
- **A new config section:** add a tab on `routes/config/+page.svelte` and a component in
  `src/lib/config/`.
- **A new page:** add `src/routes/<name>/+page.svelte` and a link in `+layout.svelte`. Call the
  API only through a function in `src/lib/api.ts`.
- **A new colour or size:** add a token in `tokens.css` (both dark blocks), then use `var(--name)`.
  `tests/test_design_tokens.py` shows whether the contrast still holds.
- **A new shared component:** put it in `src/lib/components/ui/` and show it in `/styleguide`.
- **A new string:** add it to `src/lib/i18n/en.ts`, then to `de.ts` (`svelte-check` fails until
  both have it). German finance words follow the bank's terms (glossary in `OVERVIEW.md`).
- **A new language:** write `src/lib/i18n/<code>.ts` as `Messages`, then add it to `Language`,
  `languages` and `dictionaries` in `i18n.svelte.ts`, and to `read()` there. Add it to the list
  in `tests/test_i18n_sectors.py`.
- **A new server code:** add it to the Python `Literal`, run `just types`, then to its map in
  `en.ts` (it `satisfies` the generated type, so the check fails until it is there) and `de.ts`.
- **A new sector:** add it to `SECTORS` and to `sectors` in both dictionaries.

## Known gaps
- No frontend unit tests. `svelte-check`, `vite build` and the review gate are the checks.
- **Not checked in a browser by the agent** (the sandbox cannot start a dev server). To check at
  the review gate: both themes, widths 390, 820 and 1280 px, label collisions and overflow, mouse
  and touch scrubbing, and whether the Vite dev WebSocket (HMR) works with `connect-src 'self'`.
  If HMR is blocked, add the dev WebSocket origin to the CSP and log it as a deviation.
- No `default-src` CSP. Left out on purpose; Vite's dev inline styles and HMR need care.
- The value chart has one point per statement (about 26), so it looks sparser than a daily chart.
  Daily history needs split handling that iteration 5 must solve.
- The market views (price values, stale banner, five distribution views, side-by-side values,
  dividends card) were checked with `svelte-check` and `vite build` only. The agent could not
  start a dev server, so they were not seen in a browser on the demo data.
- The goal and projection cards and the band were checked with `svelte-check` and `vite build`
  only; the band is on the styleguide. The user's picture in the card (tall and wide ones), the
  band and the 390 px layout are for the review gate.
- The performance and trades cards were checked with `svelte-check` and `vite build` only. Two
  tables and ranked lists at 390 px are for the review gate (past `DataTable` overflow bugs).
  The collapsed trade rows were checked with `svelte-check` and `vite build` only; opening,
  keyboard use and 390 px are for the review gate.
- The config page, the strategy card, the scope pickers and the holdings groups were checked
  with `svelte-check` and `vite build` only. Saving, the plan table and 390 px are for the review
  gate.
- The bars-to-pie morph was checked with `svelte-check`, `vite build` and drawn frames of its
  shapes, not in a browser. The style guide holds it at 0, 0.5 and 1; compare those after a change
  to `morph.ts`, which no test covers. The distribution bars no longer glide to a new length when the view
  changes.
- The pies and the exposure editor were checked with `svelte-check` and `vite build` only; the
  pie is on the styleguide. Layout, colours and 390 px are for the review gate.
- `just dev-demo` serves the committed demo folder, so saving there changes
  `tests/fixtures/demo/strategies.json`, `exposure.json`, `goal.json` or `goal-images/`. Restore
  them with `git checkout` (and `git clean` for new pictures) before `just check`.
- The goal editor was checked with `svelte-check` and `vite build` only. Uploading, reordering,
  saving and 390 px are for the review gate.
- A holding without a value shows "–" and is left out of the distribution. Only a count says so.
- The import page was checked with `svelte-check` and `vite build` only. The spinner, the result
  banners, both themes, 390 px and its German wording are for the review gate.
- **Stays English in German:** Python error messages (broken data files, PDF parse errors, API
  errors, `problems` of saved strategies), CLI output, check names and formulas, and the style
  guide. Countries, security, strategy and benchmark names and the values of `securities.csv`
  are the user's text and shown as typed.
- The languages and the settings menu were checked with `svelte-check` and `vite build` only.
  Not seen in a browser: the menu's position at 390, 820 and 1280 px, Escape and outside click,
  switching on every page, and overflow from longer German text. The German wording was written
  by the agent and wants a reader.
