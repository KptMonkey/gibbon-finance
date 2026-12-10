// The English text of the UI, and the shape of every other language (see de.ts). A map keyed by a
// server code `satisfies` the generated type, so a new code fails the type check.
import type {
	BenchmarkResult,
	Candidate,
	Health,
	ImportResponse,
	Projection,
	ProjectionScenario,
	StrategyOverview
} from '../generated/api-types';

export const en = {
	nav: {
		main: 'Main',
		dashboard: 'Dashboard',
		import: 'Import',
		config: 'Config'
	},
	settings: {
		title: 'Settings',
		theme: 'Theme',
		language: 'Language'
	},
	theme: {
		ariaLabel: 'Colour theme',
		light: 'Light',
		system: 'System',
		dark: 'Dark'
	},
	banner: {
		note: 'Note',
		warning: 'Warning',
		problem: 'Problem'
	},
	delta: {
		gain: 'Gain',
		loss: 'Loss'
	},
	scopePicker: {
		compare: (max: number) => `Compare (up to ${max})`,
		show: 'Show'
	},
	chart: {
		asTable: 'Show data as a table',
		name: 'Name',
		value: 'Value',
		share: 'Share',
		date: 'Date',
		legend: 'Legend',
		nothing: 'No data to chart.',
		index: 'Index',
		noPoint: 'No point selected',
		low: (label: string) => `${label}, low`,
		high: (label: string) => `${label}, high`
	},
	tabs: {
		holdings: 'Holdings',
		performance: 'Performance',
		benchmark: 'Benchmark',
		projection: 'Projection',
		strategy: 'Strategy',
		trades: 'Trades',
		dividends: 'Dividends'
	},
	// The names of the dashboard cards, for screen readers.
	cards: {
		hero: 'Depot value',
		goal: 'Goal',
		kpis: 'Key figures',
		distribution: 'Distribution',
		holdings: 'Holdings',
		performance: 'Performance',
		benchmark: 'Benchmark comparison',
		projection: 'Projection',
		strategy: 'Strategy',
		trades: 'Best and worst trades',
		dividends: 'Dividends'
	},
	dashboard: {
		pageTitle: 'Dashboard – Gibbon Finance',
		loading: 'Loading…',
		loadFailed: 'The dashboard could not be loaded',
		emptyTitle: 'No data yet',
		emptyBefore: 'Run',
		emptyAfter:
			' to read your trade PDFs, and put your depot statements (Depotauszüge) in the statements folder. Then reload this page.',
		strategiesProblem: 'data/strategies.json has a problem',
		openEditor: 'Open the strategy editor',
		ledgerProblems: (n: number) => `${n} ${n === 1 ? 'problem' : 'problems'} in the ledger check`,
		ledgerDetailBefore: (differ: number, uncovered: number, positions: number) =>
			`${differ} sells differ from ING, ${uncovered} sells have no matching buy, ${positions} statement positions differ. Run`,
		ledgerDetailAfter: ' for detail.',
		skippedTitle: (n: number) => `${n} statements left out of the chart`,
		skippedBody: 'A position on those statements has no market value.',
		views: 'Dashboard views'
	},
	hero: {
		emptyTitle: 'No value to show yet',
		emptyBody: 'A depot statement with market values is needed.',
		depotValue: 'Depot value',
		value: 'Value',
		cost: 'Cost',
		costAt: (amount: string) => `Cost ${amount}`,
		noGain: 'Gain not shown: the cost is incomplete',
		unrealised: 'unrealised',
		asOf: (date: string) => `as of ${date}`,
		priced: (
			priced: number,
			total: number,
			fromStatement: number,
			statementDate: string,
			priceDate: string | null
		) =>
			`${priced} of ${total} positions at market price` +
			(fromStatement > 0 ? `, ${fromStatement} from the statement of ${statementDate}` : '') +
			(priceDate === null ? '' : ` (oldest price from ${priceDate})`),
		unvalued: (n: number) =>
			`${n} ${n === 1 ? 'position has' : 'positions have'} no value yet and ${n === 1 ? 'is' : 'are'} not counted`,
		staleTitle: 'Prices are out of date',
		staleBefore: (date: string) => `The oldest price used is from ${date}. Run`,
		staleAfter: ' to update them.',
		chart: 'Depot value and cost over time',
		range: 'Chart range',
		ytd: 'YTD',
		oneYear: '1Y',
		threeYears: '3Y',
		max: 'Max'
	},
	holdings: {
		title: 'Holdings',
		empty: 'No holdings yet',
		position: 'Position',
		quantity: 'Quantity',
		value: 'Value',
		onStatement: 'On statement',
		cost: 'Cost',
		gain: 'Gain',
		weight: 'Weight',
		captionPriced:
			'Holdings at market price where one is cached, else at the newest depot statement',
		captionStatement: 'Holdings at the newest depot statement',
		etfs: (n: number) => `${n} ${n === 1 ? 'ETF' : 'ETFs'}`,
		priceFrom: (date: string) => `Price ${date}`,
		statementFrom: (date: string) => `Statement ${date}`
	},
	distribution: {
		views: {
			position: 'Position',
			strategy: 'Strategy',
			sector: 'Sector',
			region: 'Region',
			asset_class: 'Class',
			currency: 'Currency'
		},
		titles: {
			position: 'Distribution by position',
			strategy: 'Distribution by strategy',
			sector: 'Distribution by sector',
			region: 'Distribution by region',
			asset_class: 'Distribution by class',
			currency: 'Distribution by currency'
		},
		bars: 'Bars',
		pie: 'Pie',
		shape: 'Show the distribution as',
		by: 'Distribution by',
		empty: 'Nothing to split yet'
	},
	dividends: {
		title: 'Dividends (estimate)',
		emptyTitle: 'No dividend data yet',
		emptyBefore: 'Add tickers to',
		emptyBetween: 'and run',
		emptyAfter: '.',
		gross: 'Gross estimate. Withholding tax unknown.',
		uncertain: (n: number) =>
			`${n} ${n === 1 ? 'dividend rests' : 'dividends rest'} on an uncertain quantity (a sell has no matching buy). The total may be too low.`,
		notConverted: (n: number) =>
			`${n} ${n === 1 ? 'dividend is' : 'dividends are'} in another currency and not counted.`
	},
	goal: {
		title: 'Goal',
		unusable: 'The goal could not be used',
		emptyTitle: 'No goal yet',
		setBefore: 'Set one on',
		configLink: 'Config → Goal',
		setAfter: '.',
		missingPicture: (n: number) => `Picture ${n} is missing.`,
		pictureAlt: (n: number, of: number) => `Goal picture ${n} of ${of}`,
		progress: 'Progress',
		ofTarget: (amount: string) => `of ${amount}`,
		picture: (n: number, of: number) => `Picture ${n} of ${of}`,
		lastPicture: 'last picture',
		nextAt: (amount: string) => `next at ${amount}`,
		noPicturesBefore: 'No pictures yet. Add them on',
		noPicturesAfter: '.',
		targetDate: (date: string) => `Target date ${date}.`,
		datePassed: 'The target date has passed.',
		notReached: 'The base case does not reach it within 50 years.',
		inTime: (date: string) => `Base case reaches it on ${date}, in time.`,
		late: (date: string) => `Base case reaches it on ${date}, late.`,
		valueOf: (date: string) => `Value of ${date}.`,
		unvalued: (n: number) =>
			`${n} ${n === 1 ? 'position has' : 'positions have'} no value, so the progress is too low.`
	},
	common: {
		withDividends: 'With dividends',
		without: 'Without',
		pp: (value: string) => `${value} pp`
	},
	scopes: {
		depot: 'Whole depot',
		noStocks: 'Without single stocks',
		loading: (label: string) => `Loading ${label}…`,
		loadFailed: (label: string, error: string) => `${label} could not be loaded: ${error}`,
		unclassified: (label: string, n: number) =>
			`${label}: ${n} unclassified ${n === 1 ? 'position' : 'positions'} included.`
	},
	performance: {
		title: 'Performance',
		dividendSwitch: 'Dividends in the returns',
		year: 'Year',
		moneyWeighted: 'Money-weighted',
		timeWeighted: 'Time-weighted',
		position: 'Position',
		xirrPa: 'XIRR p.a.',
		scope: 'Scope',
		xirrWith: 'XIRR p.a., with dividends',
		xirrWithout: 'XIRR p.a., without',
		twrWith: 'TWR p.a., with dividends',
		twrWithout: 'TWR p.a., without',
		indexChart: 'Time-weighted return of each scope as an index that starts at 100',
		compareCaption: 'Returns per scope, with and without dividends',
		range: (start: string, end: string) => `${start} to ${end}`,
		indexNote: (paid: boolean) =>
			`The chart is the time-weighted return ${paid ? 'with' : 'without'} dividends: 100 at each scope's own start, so lines of different age do not cover the same time. A dash: under a year, or a statement does not match the ledger. Before tax, dividends a gross estimate.`,
		emptyTitle: 'No returns yet',
		emptyBody: 'Needs a depot statement and at least one trade.',
		emptyBodyScope: 'Needs a depot statement and at least one trade in this scope.',
		since: (start: string, asOf: string) =>
			`Since ${start}, as of ${asOf}. Before tax. Dividends are a gross estimate, withholding tax unknown.`,
		xirrTile: 'Internal rate (XIRR) p.a.',
		xirrUnknown: 'under a year of history, or the ledger does not match the statements',
		xirrHint: 'money-weighted, all money in and out',
		twrTile: 'Time-weighted (TWR)',
		twrTilePa: 'Time-weighted (TWR) p.a.',
		twrUnknown: 'a statement does not match the ledger',
		twrNotPa: (start: string) => `since ${start}, not per year: under a year of history`,
		twrSince: (percent: string, start: string) => `${percent} since ${start}`,
		effect: 'Dividend effect',
		effectNoData: 'no usable dividend data yet',
		effectTwr: 'on TWR p.a., with minus without',
		effectXirr: 'on XIRR, with minus without',
		effectBoth: (twr: string) => `on XIRR; on TWR ${twr} pp`,
		perYear: 'Per year',
		noYear: 'No full year yet',
		yearCaption: 'Return per calendar year, money-weighted and time-weighted',
		noYearEnd: 'no year-end statement',
		to: (date: string) => `to ${date}`,
		perPosition: 'Per position',
		noHoldings: 'No holdings',
		positionCaption: 'Internal rate of return per current position',
		positionNote:
			'All money in and out of that security. A dash: held under a year, or no trusted cost.',
		periods: (periods: number, days: number) =>
			`TWR is estimated between ${periods} valuation dates; the longest gap is ${days} days.`,
		missingDividends: (n: number) =>
			`${n} ${n === 1 ? 'security has' : 'securities have'} no dividend data, so "with dividends" is too low.`
	},
	benchmark: {
		title: 'Benchmark comparison',
		pick: 'Benchmark',
		dividendSwitch: 'Dividends in the comparison',
		yourDepot: 'Your depot',
		unusable: 'The benchmarks could not be used',
		reasons: {
			not_eur: 'Not quoted in EUR. No FX yet.',
			no_prices: 'No prices yet. Run just fetch-market.',
			starts_late: 'Its prices start after your first purchase. Try an older ticker.',
			ends_early: 'Prices end before the latest value date.',
			has_gap: 'Its prices have a gap of more than a week. Run just fetch-market again.'
		} satisfies Record<NonNullable<BenchmarkResult['unavailable']>, string>,
		valueColumn: 'Value on the last date',
		amount: 'Amount',
		noComparison: (label: string) => `No comparison for ${label}`,
		noComparisonBody: 'It has no returns yet: no trade and valuation date together.',
		emptyTitle: 'No benchmark yet',
		emptyBefore: 'Add',
		emptyBetween: ', then run',
		emptyAfter: '.',
		intro: (start: string, asOf: string) =>
			`Same cash flows on the same dates, since ${start}, as of ${asOf}. Before tax. Dividends are a gross estimate, withholding tax unknown.`,
		yourXirr: 'Your XIRR p.a.',
		sameFigure: 'the same figure as in Performance',
		theirXirr: (label: string) => `${label} XIRR p.a.`,
		underAYear: 'under a year of history',
		yourFlows: 'your cash flows, bought and sold in it',
		difference: 'Difference',
		needsBoth: 'needs both rates',
		differenceHint: "yours minus the benchmark's; plus means you are ahead",
		valueCaption: 'Value of your depot and of the benchmark on the last date',
		yourValue: 'Your value',
		theirValue: (label: string) => `${label} value`,
		withReceived: 'with the dividends received',
		chartDepot: 'Your depot value and the benchmark value over time',
		chart: (mine: string) => `${mine} value and the benchmark value over time`,
		chartNote: 'The lines show the value of what is held, without the dividends.',
		shownWithout: (label: string) =>
			`${label} has no usable dividend data, so it is shown without.`,
		clamped: (n: number, shortfall: string) =>
			`${n} ${n === 1 ? 'sell was' : 'sells were'} larger than the simulated holding and ${n === 1 ? 'was' : 'were'} cut down. You took out ${shortfall} more than the benchmark could, and the difference in totals includes it.`
	},
	projection: {
		title: 'Projection',
		nominal: 'Nominal',
		real: "Today's money",
		viewSwitch: "Nominal or today's money",
		names: {
			pessimistic: 'Pessimistic',
			base: 'Base',
			optimistic: 'Optimistic'
		} satisfies Record<ProjectionScenario['name'], string>,
		reasons: {
			few_years:
				'The projection needs two full calendar years of your returns (a statement in the last week of December at both ends).'
		} satisfies Record<NonNullable<Projection['unavailable']>, string>,
		caseColumn: 'Case',
		reachColumn: 'Reaches the goal',
		valueOn: (date: string) => `Value on ${date}`,
		unusableTitle: 'No projection',
		unusableBody: 'The goal could not be used. The goal card says what is wrong.',
		emptyTitle: 'No projection yet',
		setBefore: 'Set a goal on',
		setAfter: ' to project the depot value.',
		pessimisticPa: 'Pessimistic p.a.',
		basePa: 'Base p.a.',
		optimisticPa: 'Optimistic p.a.',
		weakerHeld: (years: string) => `the base rate: your weaker years ${years} did better`,
		weaker: (years: string) => `average of your weaker years ${years}`,
		typedRate: 'your typed rate',
		fullYears: (n: number) => `average of your ${n} full years`,
		strongerHeld: (years: string) => `the base rate: your stronger years ${years} did worse`,
		stronger: (years: string) => `average of your stronger years ${years}`,
		baseCase: 'Base case',
		band: 'Pessimistic to optimistic',
		chart: 'Projected depot value, with a band and the goal',
		chartReal: "Projected depot value in today's money, with a band and the goal",
		reachCaption: 'When each case reaches the goal',
		notWithin: 'not within 50 years',
		inTime: 'goal in time',
		late: 'goal late',
		disclaimer: 'Extrapolation, not a forecast. Before tax.',
		inflation: (rate: string) => `In today's money, with ${rate} inflation a year.`,
		monthly: (amount: string) => `Monthly contribution: ${amount}.`,
		noMonthly: 'No monthly contribution set.',
		valueOf: (date: string, amount: string) => `Value of ${date}: ${amount}.`,
		rates: 'Rates are compound averages of your yearly time-weighted returns, without dividends.',
		scopeOnly: (label: string, share: string) =>
			`${label} only. Monthly contribution scaled to this scope's share (${share} of the depot). The goal line is the whole depot's goal.`
	},
	trades: {
		title: 'Best and worst trades',
		rankBy: 'Rank trades by',
		priceOnly: 'Price only',
		countDividends: 'Count dividends',
		why: {
			absolute: '',
			pct: 'the cost is zero',
			annualised: 'held under a year'
		},
		unverified: 'unverified',
		soldHeld: (date: string, days: number) =>
			`sold ${date} · ${days} ${days === 1 ? 'day' : 'days'} held`,
		valuedHeld: (date: string, days: number) =>
			`valued ${date} · ${days} ${days === 1 ? 'day' : 'days'} held`,
		gains: (price: string, dividends: string) => `Price gain ${price} · Dividends ${dividends}`,
		best: 'Best',
		worst: 'Worst',
		unranked: (n: number, why: string) =>
			`${n} ${n === 1 ? 'trade is' : 'trades are'} not ranked here: ${why}.`,
		withoutDividendData: (n: number) =>
			`${n} ${n === 1 ? 'trade counts its' : 'trades count their'} price gain only (Dividends –): no dividend data, a payout in another currency, or an unmatched sell.`,
		emptyTitle: 'No trades to rank yet',
		emptyBody:
			'Sells appear here once the ledger has them. Open positions need a value and a trusted cost.',
		note: 'FIFO lots. Before tax, after fees. % p.a. only for holdings of at least a year.',
		grossNote: 'Dividends: gross estimate, withholding tax unknown.',
		realised: 'Realised (sold)',
		uncovered: (n: number) =>
			`${n} ${n === 1 ? 'sell has' : 'sells have'} no matching buy and ${n === 1 ? 'is' : 'are'} not listed.`,
		open: 'Open positions (unrealised)'
	},
	strategy: {
		title: 'Strategy',
		emptyTitle: 'No strategy yet',
		emptyBefore: 'Bundle ETFs with target weights on the',
		configPage: 'Config page',
		buyOnly: 'Buy only',
		buySell: 'Buy & sell',
		reasons: {
			no_value:
				'A member is held but has no value for its current quantity, so its share is unknown. This happens after a trade until a price or a newer statement is there.',
			empty: 'None of its ETFs is held.'
		} satisfies Record<NonNullable<StrategyOverview['unavailable']>, string>,
		etf: 'ETF',
		value: 'Value',
		target: 'Target',
		actual: 'Actual',
		offTarget: 'Off target',
		trade: 'Trade',
		after: 'After',
		realisedGain: 'Est. realised gain',
		noCheck: 'No rebalancing check',
		outsideTitle: (band: string) => `Outside the ±${band} pts band`,
		furthest: (name: string, points: string) => `${name} is ${points} pts from its target.`,
		insideTitle: (band: string) => `Inside the ±${band} pts band`,
		nothingToDo: 'Nothing needs to change.',
		how: 'How to rebalance',
		amountBuy: 'Amount to invest, € (empty: calculate)',
		amountSell: 'New money, € (optional)',
		badAmount: 'Type a positive amount with at most two decimals.',
		backInside: (band: string) => `Back inside ±${band} pts`,
		exact: 'Exact targets',
		caption: (name: string) =>
			`Each ETF of ${name}: value, target, actual share and the planned trade`,
		points: (value: string) => `${value} pts`,
		outsideBand: 'outside the band',
		buy: (amount: string) => `Buy ${amount}`,
		sell: (amount: string) => `Sell ${amount}`,
		unknown: 'unknown',
		planFailed: (error: string) => `The plan could not be loaded: ${error}`,
		calculating: 'Calculating…',
		invests: (amount: string) => `Invests ${amount}.`,
		buysSells: (buys: string, sells: string) => `Buys ${buys}, sells ${sells}.`,
		beforeFeesTax: 'Before fees and tax. The gain is an estimate from your oldest lots.',
		beforeFees: 'Before fees.',
		valuedFrom: (date: string) => `Today's quantities, at values from ${date} or later.`,
		inHoldings: (value: string, share: string) =>
			`In the holdings: ${value}, ${share} of the depot. Change targets on the`,
		where: 'Where the value is',
		exposureProblem: 'data/exposure.json has a problem',
		countries: 'Countries',
		sectors: 'Sectors',
		noCountries: 'No country data yet. Enter it on the',
		noSectors: 'No sector data yet. Enter it on the',
		countriesOf: (name: string) => `Countries of ${name}`,
		sectorsOf: (name: string) => `Sectors of ${name}`,
		asOf: (date: string) => `As of ${date} ·`,
		enteredInConfig: 'entered in Config',
		withoutData: (n: number) => `${n} ${n === 1 ? 'holding' : 'holdings'} without data.`
	},
	api: {
		unreachable: 'The backend is not reachable. Is `just dev` running?',
		unexpected: (status: number) => `Unexpected response from the backend (HTTP ${status}).`
	},
	importPage: {
		title: 'Import',
		folder:
			'Put the PDFs from the ING postbox into data/raw/ing/. Subfolders such as kauf/ and verkauf/ are fine. Depotauszüge go into data/raw/ing/auszug/.',
		formats:
			'Read: Wertpapierabrechnung Kauf, Kauf aus Sparplan and Verkauf, in EUR. File names must end in .pdf (lower case).',
		stepTrades:
			'New trades are added to data/events.csv. If one file fails, nothing is written and no prices are fetched.',
		stepSecurities:
			'New securities get a row in data/securities.csv. Fill in the ticker there, then press Import again.',
		stepPrices: 'Prices and dividends are fetched from Yahoo.',
		internet: 'This uses the internet.',
		sent: 'Only ticker symbols and a date range are sent, never an ISIN, name, quantity or amount.',
		statements: 'Depotauszüge add no trades; the dashboard reads them from their folder.',
		start: 'Import',
		running: 'Importing and fetching prices… this can take a minute',
		requestFailed: 'The import did not finish',
		noPdfs: 'No PDFs found in data/raw/ing/',
		imported: (added: number, unchanged: number, files: number) =>
			`${added} ${added === 1 ? 'trade' : 'trades'} added, ${unchanged} already there (${files} ${files === 1 ? 'file' : 'files'})`,
		nothingImported: (failed: number, files: number) =>
			`Nothing was imported: ${failed} of ${files} ${files === 1 ? 'file' : 'files'} failed`,
		rowsAdded: (n: number) => `${n} ${n === 1 ? 'row' : 'rows'} added to securities.csv`,
		withoutTicker: (n: number) =>
			n === 1
				? '1 row in securities.csv has no ticker; it gets no prices.'
				: `${n} rows in securities.csv have no ticker; they get no prices.`,
		securitiesFailed: 'securities.csv was not updated',
		pricesFetched: (n: number) => `Prices fetched for ${n} ${n === 1 ? 'ticker' : 'tickers'}`,
		tickersFailed: (tickers: string) => `Failed, old prices kept: ${tickers}`,
		skipped: {
			import_failed: 'No prices fetched: the import failed',
			no_events: 'No prices fetched: there are no trades yet',
			disabled: 'No prices fetched: demo mode'
		} satisfies Record<Exclude<ImportResponse['prices_status'], 'fetched' | 'error'>, string>,
		pricesFailed: 'Prices were not fetched',
		openDashboard: 'Open the dashboard'
	},
	slices: {
		unclassified: 'Unclassified',
		noData: 'No data',
		other: 'Other',
		otherCount: (n: number) => `Other (${n})`
	},
	kpi: {
		empty: 'No figures yet',
		cost: 'Cost',
		costIncomplete: 'incomplete: see the checks',
		realised: 'Realised gain',
		noMatchingBuy: 'a sell has no matching buy',
		beforeTax: 'before tax',
		positions: 'Positions',
		checks: 'Checks',
		passed: 'Passed',
		failed: 'Failed',
		notChecked: 'Not checked',
		allMatch: (matched: number, unverified: number) =>
			`All ${matched} sells match ING` + (unverified > 0 ? `, ${unverified} unverified` : ''),
		problemsFound: (n: number) => `${n} ${n === 1 ? 'problem' : 'problems'} found`,
		reasons: {
			no_events: 'no events',
			no_statements: 'no statements',
			no_positions_compared: 'no statement positions compared',
			no_ing_figure: 'no sell has an ING figure'
		} satisfies Record<NonNullable<Health['reason']>, string>,
		nothingCompared: 'nothing was compared'
	},
	config: {
		pageTitle: 'Config – Gibbon Finance',
		sections: 'Configuration',
		tabs: {
			strategies: 'Strategies',
			exposure: 'Country & sector data',
			goal: 'Goal'
		}
	},
	// What the three editors on /config have in common.
	editor: {
		loading: 'Loading…',
		fixBefore: 'Fix or remove',
		fixAfter: ', then reload.',
		save: 'Save',
		saved: 'Saved.',
		notSaved: 'Not saved',
		notHeld: '· not held'
	},
	exposureEditor: {
		loadFailed: 'The data cannot be edited',
		emptyTitle: 'No ETF to describe',
		emptyBefore: 'An ETF is held now and has',
		emptyIn: 'in',
		emptyAfter: '.',
		intro:
			'Copy the shares from each fund\'s factsheet. What you do not list counts as "Other". To remove an ETF\'s data, remove all its rows and save.',
		date: 'Date of the data',
		pickSector: 'Pick a sector',
		notEntered: 'Not entered.',
		tooMuch: (total: string) => `⚠ ${total} % entered, more than 100 %.`,
		entered: (total: string) => `${total} % entered, the rest is "Other".`,
		missingDate: (name: string) => `"${name}" needs the date of its data.`,
		countries: {
			title: 'Countries',
			input: 'Country',
			add: '+ Add country',
			shareOf: (name: string) => `Share of ${name || 'country'} in percent`,
			remove: (name: string) => `Remove ${name || 'country'}`,
			missing: {
				noName: (name: string) => `"${name}" has a country row without a name.`,
				noShare: (name: string) => `"${name}" needs a share above 0 in every country row.`,
				twice: (name: string) => `"${name}" lists a country twice.`,
				over: (name: string) => `"${name}" has countries adding up to more than 100 %.`
			}
		},
		sectors: {
			title: 'Sectors',
			input: 'Sector',
			add: '+ Add sector',
			shareOf: (name: string) => `Share of ${name || 'sector'} in percent`,
			remove: (name: string) => `Remove ${name || 'sector'}`,
			missing: {
				noName: (name: string) => `"${name}" has a sector row without a name.`,
				noShare: (name: string) => `"${name}" needs a share above 0 in every sector row.`,
				twice: (name: string) => `"${name}" lists a sector twice.`,
				over: (name: string) => `"${name}" has sectors adding up to more than 100 %.`
			}
		}
	},
	// The fixed sector list of the exposure file. The keys are the names the server knows
	// (`SECTORS` in exposure/config.py); tests/test_i18n_sectors.py checks that they match.
	sectors: {
		'Communication Services': 'Communication Services',
		'Consumer Discretionary': 'Consumer Discretionary',
		'Consumer Staples': 'Consumer Staples',
		Energy: 'Energy',
		Financials: 'Financials',
		'Health Care': 'Health Care',
		Industrials: 'Industrials',
		'Information Technology': 'Information Technology',
		Materials: 'Materials',
		'Real Estate': 'Real Estate',
		Utilities: 'Utilities',
		Other: 'Other'
	},
	goalEditor: {
		loadFailed: 'The goal cannot be edited',
		target: 'Target in €',
		targetDate: 'Target date (optional)',
		monthly: 'Added each month in €',
		rate: 'Base rate % p.a. (optional)',
		ratePlaceholder: 'from your returns',
		years: 'Years in the projection',
		inflation: 'Inflation % p.a. (optional)',
		missing: {
			target: 'The target must be above 0 and at most 1,000,000,000,000, without thousands separators.',
			monthly: 'The monthly amount must be from 0 to 10,000,000, without thousands separators.',
			rate: 'The base rate must be above -100 and at most 100.',
			years: 'The years must be a whole number from 1 to 50.',
			inflation: 'Inflation must be 0 or more and below 100.'
		},
		pictures: 'Pictures',
		picturesNote:
			'The first picture shows from the start, the last once the goal is reached, the others evenly in between. Removing one takes effect on Save.',
		noPictures: 'No pictures yet.',
		picture: (n: number) => `Picture ${n}`,
		from: (percent: number) => `from ${percent} %`,
		moveUp: (n: number) => `Move picture ${n} up`,
		moveDown: (n: number) => `Move picture ${n} down`,
		removePicture: (n: number) => `Remove picture ${n}`,
		remove: 'Remove',
		add: (max: number) => `Add pictures (PNG, JPEG or WebP, at most 5 MB each, ${max} in all)`,
		uploading: 'Uploading…',
		notUploaded: 'Not uploaded',
		tooMany: (file: string, max: number) => `${file}: at most ${max} pictures.`,
		wrongFile: (file: string) => `${file}: upload a PNG, JPEG or WebP picture of at most 5 MB.`
	},
	strategiesEditor: {
		loadFailed: 'The strategies cannot be edited',
		needsChange: 'A saved strategy needs a change',
		untick: 'Untick the ETF marked below, then save.',
		title: 'Strategies',
		unnamed: 'Unnamed',
		add: '+ New strategy',
		emptyTitle: 'No strategy yet',
		emptyBody: 'A strategy bundles ETFs with target weights. Add one with "New strategy".',
		name: 'Name',
		band: 'Band, ± percentage points (0,5 to 50)',
		noCandidates: 'No ETF to pick',
		candidateBefore: 'A candidate is held now and has',
		candidateIn: 'in',
		candidateAfter: '.',
		inStrategy: (name: string) => `· in ${name}`,
		inAnother: '· in another strategy',
		weightOf: (name: string) => `Target weight of ${name} in percent`,
		total: (total: string) => `Total ${total} %`,
		remove: 'Delete',
		confirmRemove: (name: string) => `Delete the strategy "${name}"?`,
		missing: {
			name: (name: string) => `"${name}" needs a name.`,
			band: (name: string) => `"${name}" needs a band as a number.`,
			noEtf: (name: string) => `"${name}" needs at least one ETF.`,
			weight: (name: string) => `"${name}" needs a weight above 0 for every ticked ETF.`,
			sum: (name: string) => `"${name}" needs weights that add up to 100.`
		},
		problems: {
			no_securities_row: 'no row in securities.csv',
			not_etf: 'its asset_class in securities.csv is not ETF',
			isin_changed: 'its ISIN has changed; pick the new one'
		} satisfies Record<NonNullable<Candidate['problem']>, string>
	}
};

export type Messages = typeof en;
