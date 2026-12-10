import type { Messages } from './en';

export const de: Messages = {
	nav: {
		main: 'Hauptnavigation',
		dashboard: 'Übersicht',
		import: 'Import',
		config: 'Konfiguration'
	},
	settings: {
		title: 'Einstellungen',
		theme: 'Darstellung',
		language: 'Sprache'
	},
	theme: {
		ariaLabel: 'Farbschema',
		light: 'Hell',
		system: 'System',
		dark: 'Dunkel'
	},
	banner: {
		note: 'Hinweis',
		warning: 'Warnung',
		problem: 'Problem'
	},
	delta: {
		gain: 'Gewinn',
		loss: 'Verlust'
	},
	scopePicker: {
		compare: (max: number) => `Vergleichen (bis zu ${max})`,
		show: 'Anzeigen'
	},
	chart: {
		asTable: 'Daten als Tabelle anzeigen',
		name: 'Name',
		value: 'Wert',
		share: 'Anteil',
		date: 'Datum',
		legend: 'Legende',
		nothing: 'Keine Daten für das Diagramm.',
		index: 'Index',
		noPoint: 'Kein Punkt ausgewählt',
		low: (label: string) => `${label}, unten`,
		high: (label: string) => `${label}, oben`
	},
	tabs: {
		holdings: 'Bestand',
		performance: 'Rendite',
		benchmark: 'Benchmark',
		projection: 'Prognose',
		strategy: 'Strategie',
		trades: 'Trades',
		dividends: 'Dividenden'
	},
	cards: {
		hero: 'Depotwert',
		goal: 'Ziel',
		kpis: 'Kennzahlen',
		distribution: 'Verteilung',
		holdings: 'Bestand',
		performance: 'Rendite',
		benchmark: 'Benchmark-Vergleich',
		projection: 'Prognose',
		strategy: 'Strategie',
		trades: 'Beste und schlechteste Trades',
		dividends: 'Dividenden'
	},
	dashboard: {
		pageTitle: 'Übersicht – Gibbon Finance',
		loading: 'Wird geladen …',
		loadFailed: 'Die Übersicht konnte nicht geladen werden',
		emptyTitle: 'Noch keine Daten',
		emptyBefore: 'Führe',
		emptyAfter:
			' aus, um deine Abrechnungen (PDF) einzulesen, und lege deine Depotauszüge in den Auszugsordner. Lade dann diese Seite neu.',
		strategiesProblem: 'data/strategies.json hat ein Problem',
		openEditor: 'Strategie-Editor öffnen',
		ledgerProblems: (n: number) => `${n} ${n === 1 ? 'Problem' : 'Probleme'} in der Bestandsprüfung`,
		ledgerDetailBefore: (differ: number, uncovered: number, positions: number) =>
			`Verkäufe mit Abweichung zur ING: ${differ}, Verkäufe ohne passenden Kauf: ${uncovered}, abweichende Auszugspositionen: ${positions}. Für Details führe`,
		ledgerDetailAfter: ' aus.',
		skippedTitle: (n: number) =>
			n === 1 ? '1 Depotauszug fehlt im Diagramm' : `${n} Depotauszüge fehlen im Diagramm`,
		skippedBody: 'Eine Position darin hat keinen Kurswert.',
		views: 'Ansichten der Übersicht'
	},
	hero: {
		emptyTitle: 'Noch kein Wert vorhanden',
		emptyBody: 'Dafür ist ein Depotauszug mit Kurswerten nötig.',
		depotValue: 'Depotwert',
		value: 'Wert',
		cost: 'Einstand',
		costAt: (amount: string) => `Einstand ${amount}`,
		noGain: 'Gewinn wird nicht gezeigt: der Einstand ist unvollständig',
		unrealised: 'unrealisiert',
		asOf: (date: string) => `Stand ${date}`,
		priced: (
			priced: number,
			total: number,
			fromStatement: number,
			statementDate: string,
			priceDate: string | null
		) =>
			`${priced} von ${total} Positionen zum Marktkurs` +
			(fromStatement > 0 ? `, ${fromStatement} laut Depotauszug vom ${statementDate}` : '') +
			(priceDate === null ? '' : ` (ältester Kurs vom ${priceDate})`),
		unvalued: (n: number) =>
			n === 1
				? '1 Position hat noch keinen Wert und zählt nicht mit'
				: `${n} Positionen haben noch keinen Wert und zählen nicht mit`,
		staleTitle: 'Die Kurse sind veraltet',
		staleBefore: (date: string) =>
			`Der älteste verwendete Kurs ist vom ${date}. Zum Aktualisieren führe`,
		staleAfter: ' aus.',
		chart: 'Depotwert und Einstand im Zeitverlauf',
		range: 'Zeitraum des Diagramms',
		ytd: 'YTD',
		oneYear: '1J',
		threeYears: '3J',
		max: 'Max'
	},
	holdings: {
		title: 'Bestand',
		empty: 'Noch kein Bestand',
		position: 'Position',
		quantity: 'Stück',
		value: 'Wert',
		onStatement: 'Laut Auszug',
		cost: 'Einstand',
		gain: 'Gewinn',
		weight: 'Gewichtung',
		captionPriced:
			'Bestand zum Marktkurs, wo einer gespeichert ist, sonst laut neuestem Depotauszug',
		captionStatement: 'Bestand laut neuestem Depotauszug',
		etfs: (n: number) => `${n} ${n === 1 ? 'ETF' : 'ETFs'}`,
		priceFrom: (date: string) => `Kurs ${date}`,
		statementFrom: (date: string) => `Auszug ${date}`
	},
	distribution: {
		views: {
			position: 'Position',
			strategy: 'Strategie',
			sector: 'Sektor',
			region: 'Region',
			asset_class: 'Klasse',
			currency: 'Währung'
		},
		titles: {
			position: 'Verteilung nach Position',
			strategy: 'Verteilung nach Strategie',
			sector: 'Verteilung nach Sektor',
			region: 'Verteilung nach Region',
			asset_class: 'Verteilung nach Klasse',
			currency: 'Verteilung nach Währung'
		},
		bars: 'Balken',
		pie: 'Kreis',
		shape: 'Verteilung anzeigen als',
		by: 'Verteilung nach',
		empty: 'Noch nichts zu verteilen'
	},
	dividends: {
		title: 'Dividenden (Schätzung)',
		emptyTitle: 'Noch keine Dividendendaten',
		emptyBefore: 'Trage Ticker in',
		emptyBetween: 'ein und führe',
		emptyAfter: ' aus.',
		gross: 'Bruttoschätzung. Quellensteuer unbekannt.',
		uncertain: (n: number) =>
			`${n} ${n === 1 ? 'Dividende beruht' : 'Dividenden beruhen'} auf einer unsicheren Stückzahl (ein Verkauf hat keinen passenden Kauf). Die Summe ist eventuell zu niedrig.`,
		notConverted: (n: number) =>
			n === 1
				? '1 Dividende ist in einer anderen Währung und zählt nicht mit.'
				: `${n} Dividenden sind in einer anderen Währung und zählen nicht mit.`
	},
	goal: {
		title: 'Ziel',
		unusable: 'Das Ziel konnte nicht verwendet werden',
		emptyTitle: 'Noch kein Ziel',
		setBefore: 'Lege eines unter',
		configLink: 'Konfiguration → Ziel',
		setAfter: ' fest.',
		missingPicture: (n: number) => `Bild ${n} fehlt.`,
		pictureAlt: (n: number, of: number) => `Zielbild ${n} von ${of}`,
		progress: 'Fortschritt',
		ofTarget: (amount: string) => `von ${amount}`,
		picture: (n: number, of: number) => `Bild ${n} von ${of}`,
		lastPicture: 'letztes Bild',
		nextAt: (amount: string) => `nächstes ab ${amount}`,
		noPicturesBefore: 'Noch keine Bilder. Füge sie unter',
		noPicturesAfter: ' hinzu.',
		targetDate: (date: string) => `Zieldatum ${date}.`,
		datePassed: 'Das Zieldatum ist vorbei.',
		notReached: 'Im Basisfall wird das Ziel nicht innerhalb von 50 Jahren erreicht.',
		inTime: (date: string) => `Im Basisfall wird es am ${date} erreicht, rechtzeitig.`,
		late: (date: string) => `Im Basisfall wird es am ${date} erreicht, zu spät.`,
		valueOf: (date: string) => `Wert vom ${date}.`,
		unvalued: (n: number) =>
			n === 1
				? '1 Position hat keinen Wert, daher ist der Fortschritt zu niedrig.'
				: `${n} Positionen haben keinen Wert, daher ist der Fortschritt zu niedrig.`
	},
	common: {
		withDividends: 'Mit Dividenden',
		without: 'Ohne',
		pp: (value: string) => `${value} PP`
	},
	scopes: {
		depot: 'Gesamtes Depot',
		noStocks: 'Ohne Einzelaktien',
		loading: (label: string) => `${label} wird geladen …`,
		loadFailed: (label: string, error: string) => `${label} konnte nicht geladen werden: ${error}`,
		unclassified: (label: string, n: number) =>
			n === 1
				? `${label}: 1 nicht zugeordnete Position ist enthalten.`
				: `${label}: ${n} nicht zugeordnete Positionen sind enthalten.`
	},
	performance: {
		title: 'Rendite',
		dividendSwitch: 'Dividenden in der Rendite',
		year: 'Jahr',
		moneyWeighted: 'Geldgewichtet',
		timeWeighted: 'Zeitgewichtet',
		position: 'Position',
		xirrPa: 'XIRR p.a.',
		scope: 'Bereich',
		xirrWith: 'XIRR p.a., mit Dividenden',
		xirrWithout: 'XIRR p.a., ohne',
		twrWith: 'TWR p.a., mit Dividenden',
		twrWithout: 'TWR p.a., ohne',
		indexChart: 'Zeitgewichtete Rendite je Bereich als Index mit Start bei 100',
		compareCaption: 'Rendite je Bereich, mit und ohne Dividenden',
		range: (start: string, end: string) => `${start} bis ${end}`,
		indexNote: (paid: boolean) =>
			`Das Diagramm zeigt die zeitgewichtete Rendite ${paid ? 'mit' : 'ohne'} Dividenden: 100 am jeweils eigenen Start, daher decken unterschiedlich alte Linien nicht denselben Zeitraum ab. Ein Strich: unter einem Jahr, oder ein Depotauszug passt nicht zum berechneten Bestand. Vor Steuern, Dividenden als Bruttoschätzung.`,
		emptyTitle: 'Noch keine Rendite',
		emptyBody: 'Nötig sind ein Depotauszug und mindestens ein Trade.',
		emptyBodyScope: 'Nötig sind ein Depotauszug und mindestens ein Trade in diesem Bereich.',
		since: (start: string, asOf: string) =>
			`Seit ${start}, Stand ${asOf}. Vor Steuern. Dividenden sind eine Bruttoschätzung, Quellensteuer unbekannt.`,
		xirrTile: 'Interner Zinsfuß (XIRR) p.a.',
		xirrUnknown: 'weniger als ein Jahr Verlauf, oder der Bestand passt nicht zu den Auszügen',
		xirrHint: 'geldgewichtet, alle Ein- und Auszahlungen',
		twrTile: 'Zeitgewichtet (TWR)',
		twrTilePa: 'Zeitgewichtet (TWR) p.a.',
		twrUnknown: 'ein Depotauszug passt nicht zum berechneten Bestand',
		twrNotPa: (start: string) => `seit ${start}, nicht pro Jahr: weniger als ein Jahr Verlauf`,
		twrSince: (percent: string, start: string) => `${percent} seit ${start}`,
		effect: 'Dividendeneffekt',
		effectNoData: 'noch keine nutzbaren Dividendendaten',
		effectTwr: 'auf TWR p.a., mit minus ohne',
		effectXirr: 'auf XIRR, mit minus ohne',
		effectBoth: (twr: string) => `auf XIRR; auf TWR ${twr} PP`,
		perYear: 'Je Jahr',
		noYear: 'Noch kein volles Jahr',
		yearCaption: 'Rendite je Kalenderjahr, geldgewichtet und zeitgewichtet',
		noYearEnd: 'kein Auszug zum Jahresende',
		to: (date: string) => `bis ${date}`,
		perPosition: 'Je Position',
		noHoldings: 'Kein Bestand',
		positionCaption: 'Interner Zinsfuß je aktueller Position',
		positionNote:
			'Alle Ein- und Auszahlungen dieses Wertpapiers. Ein Strich: unter einem Jahr gehalten, oder kein verlässlicher Einstand.',
		periods: (periods: number, days: number) =>
			`TWR ist zwischen ${periods} Bewertungstagen geschätzt; die größte Lücke ist ${days} Tage.`,
		missingDividends: (n: number) =>
			n === 1
				? '1 Wertpapier hat keine Dividendendaten, daher ist „mit Dividenden“ zu niedrig.'
				: `${n} Wertpapiere haben keine Dividendendaten, daher ist „mit Dividenden“ zu niedrig.`
	},
	benchmark: {
		title: 'Benchmark-Vergleich',
		pick: 'Benchmark',
		dividendSwitch: 'Dividenden im Vergleich',
		yourDepot: 'Dein Depot',
		unusable: 'Die Benchmarks konnten nicht verwendet werden',
		reasons: {
			not_eur: 'Nicht in EUR notiert. Noch keine Währungsumrechnung.',
			no_prices: 'Noch keine Kurse. Führe just fetch-market aus.',
			starts_late:
				'Die Kurse beginnen erst nach deinem ersten Kauf. Versuche einen älteren Ticker.',
			ends_early: 'Die Kurse enden vor dem letzten Bewertungstag.',
			has_gap:
				'Die Kurse haben eine Lücke von mehr als einer Woche. Führe just fetch-market erneut aus.'
		},
		valueColumn: 'Wert am letzten Tag',
		amount: 'Betrag',
		noComparison: (label: string) => `Kein Vergleich für ${label}`,
		noComparisonBody: 'Noch keine Rendite: kein Trade zusammen mit einem Bewertungstag.',
		emptyTitle: 'Noch keine Benchmark',
		emptyBefore: 'Lege',
		emptyBetween: ' an und führe dann',
		emptyAfter: ' aus.',
		intro: (start: string, asOf: string) =>
			`Gleiche Zahlungen an denselben Tagen, seit ${start}, Stand ${asOf}. Vor Steuern. Dividenden sind eine Bruttoschätzung, Quellensteuer unbekannt.`,
		yourXirr: 'Dein XIRR p.a.',
		sameFigure: 'dieselbe Zahl wie unter Rendite',
		theirXirr: (label: string) => `${label} XIRR p.a.`,
		underAYear: 'weniger als ein Jahr Verlauf',
		yourFlows: 'deine Zahlungen, darin gekauft und verkauft',
		difference: 'Differenz',
		needsBoth: 'beide Renditen nötig',
		differenceHint: 'deine minus die der Benchmark; Plus heißt, du liegst vorn',
		valueCaption: 'Wert deines Depots und der Benchmark am letzten Tag',
		yourValue: 'Dein Wert',
		theirValue: (label: string) => `Wert ${label}`,
		withReceived: 'mit den erhaltenen Dividenden',
		chartDepot: 'Wert deines Depots und der Benchmark im Zeitverlauf',
		chart: (mine: string) => `Wert von „${mine}“ und der Benchmark im Zeitverlauf`,
		chartNote: 'Die Linien zeigen den Wert des Bestands, ohne die Dividenden.',
		shownWithout: (label: string) =>
			`${label} hat keine nutzbaren Dividendendaten und wird daher ohne gezeigt.`,
		clamped: (n: number, shortfall: string) =>
			(n === 1
				? '1 Verkauf war größer als der simulierte Bestand und wurde gekürzt.'
				: `${n} Verkäufe waren größer als der simulierte Bestand und wurden gekürzt.`) +
			` Du hast ${shortfall} mehr entnommen, als die Benchmark hergab; die Differenz der Summen enthält diesen Betrag.`
	},
	projection: {
		title: 'Prognose',
		nominal: 'Nominal',
		real: 'Heutige Kaufkraft',
		viewSwitch: 'Nominal oder in heutiger Kaufkraft',
		names: {
			pessimistic: 'Pessimistisch',
			base: 'Basis',
			optimistic: 'Optimistisch'
		},
		reasons: {
			few_years:
				'Die Prognose braucht zwei volle Kalenderjahre deiner Rendite (an beiden Enden einen Depotauszug aus der letzten Dezemberwoche).'
		},
		caseColumn: 'Fall',
		reachColumn: 'Erreicht das Ziel',
		valueOn: (date: string) => `Wert am ${date}`,
		unusableTitle: 'Keine Prognose',
		unusableBody: 'Das Ziel konnte nicht verwendet werden. Die Zielkarte sagt, was falsch ist.',
		emptyTitle: 'Noch keine Prognose',
		setBefore: 'Lege unter',
		setAfter: ' ein Ziel fest, um den Depotwert fortzuschreiben.',
		pessimisticPa: 'Pessimistisch p.a.',
		basePa: 'Basis p.a.',
		optimisticPa: 'Optimistisch p.a.',
		weakerHeld: (years: string) =>
			`die Basisrendite: deine schwächeren Jahre ${years} waren besser`,
		weaker: (years: string) => `Mittel deiner schwächeren Jahre ${years}`,
		typedRate: 'deine eingegebene Rendite',
		fullYears: (n: number) => `Mittel deiner ${n} vollen Jahre`,
		strongerHeld: (years: string) =>
			`die Basisrendite: deine stärkeren Jahre ${years} waren schlechter`,
		stronger: (years: string) => `Mittel deiner stärkeren Jahre ${years}`,
		baseCase: 'Basisfall',
		band: 'Pessimistisch bis optimistisch',
		chart: 'Prognose des Depotwerts, mit Bandbreite und Ziel',
		chartReal: 'Prognose des Depotwerts in heutiger Kaufkraft, mit Bandbreite und Ziel',
		reachCaption: 'Wann jeder Fall das Ziel erreicht',
		notWithin: 'nicht innerhalb von 50 Jahren',
		inTime: 'Ziel rechtzeitig',
		late: 'Ziel zu spät',
		disclaimer: 'Fortschreibung, keine Vorhersage. Vor Steuern.',
		inflation: (rate: string) => `In heutiger Kaufkraft, mit ${rate} Inflation pro Jahr.`,
		monthly: (amount: string) => `Monatliche Einzahlung: ${amount}.`,
		noMonthly: 'Keine monatliche Einzahlung festgelegt.',
		valueOf: (date: string, amount: string) => `Wert vom ${date}: ${amount}.`,
		rates:
			'Die Renditen sind geometrische Mittel deiner jährlichen zeitgewichteten Renditen, ohne Dividenden.',
		scopeOnly: (label: string, share: string) =>
			`Nur ${label}. Die monatliche Einzahlung ist auf den Anteil dieses Bereichs umgerechnet (${share} des Depots). Die Ziellinie ist das Ziel des gesamten Depots.`
	},
	trades: {
		title: 'Beste und schlechteste Trades',
		rankBy: 'Trades ordnen nach',
		priceOnly: 'Nur Kurs',
		countDividends: 'Dividenden mitzählen',
		why: {
			absolute: '',
			pct: 'der Einstand ist null',
			annualised: 'unter einem Jahr gehalten'
		},
		unverified: 'ungeprüft',
		soldHeld: (date: string, days: number) =>
			`verkauft ${date} · ${days} ${days === 1 ? 'Tag' : 'Tage'} gehalten`,
		valuedHeld: (date: string, days: number) =>
			`bewertet ${date} · ${days} ${days === 1 ? 'Tag' : 'Tage'} gehalten`,
		gains: (price: string, dividends: string) => `Kursgewinn ${price} · Dividenden ${dividends}`,
		best: 'Beste',
		worst: 'Schlechteste',
		unranked: (n: number, why: string) =>
			n === 1
				? `1 Trade ist hier nicht eingeordnet: ${why}.`
				: `${n} Trades sind hier nicht eingeordnet: ${why}.`,
		withoutDividendData: (n: number) =>
			(n === 1 ? '1 Trade zählt nur den Kursgewinn' : `${n} Trades zählen nur den Kursgewinn`) +
			' (Dividenden –): keine Dividendendaten, eine Zahlung in anderer Währung oder ein Verkauf ohne passenden Kauf.',
		emptyTitle: 'Noch keine Trades zum Ordnen',
		emptyBody:
			'Verkäufe erscheinen hier, sobald sie erfasst sind. Offene Positionen brauchen einen Wert und einen verlässlichen Einstand.',
		note: 'FIFO-Posten. Vor Steuern, nach Gebühren. % p.a. nur bei mindestens einem Jahr Haltedauer.',
		grossNote: 'Dividenden: Bruttoschätzung, Quellensteuer unbekannt.',
		realised: 'Realisiert (verkauft)',
		uncovered: (n: number) =>
			n === 1
				? '1 Verkauf hat keinen passenden Kauf und wird nicht aufgeführt.'
				: `${n} Verkäufe haben keinen passenden Kauf und werden nicht aufgeführt.`,
		open: 'Offene Positionen (unrealisiert)'
	},
	strategy: {
		title: 'Strategie',
		emptyTitle: 'Noch keine Strategie',
		emptyBefore: 'Bündle ETFs mit Zielgewichten auf der',
		configPage: 'Konfigurationsseite',
		buyOnly: 'Nur kaufen',
		buySell: 'Kaufen & verkaufen',
		reasons: {
			no_value:
				'Ein Bestandteil ist im Bestand, hat aber für die aktuelle Stückzahl keinen Wert, daher ist sein Anteil unbekannt. Das passiert nach einem Trade, bis ein Kurs oder ein neuerer Depotauszug da ist.',
			empty: 'Keiner ihrer ETFs ist im Bestand.'
		},
		etf: 'ETF',
		value: 'Wert',
		target: 'Ziel',
		actual: 'Ist',
		offTarget: 'Abweichung',
		trade: 'Order',
		after: 'Danach',
		realisedGain: 'Gesch. realisierter Gewinn',
		noCheck: 'Keine Prüfung zum Rebalancing',
		outsideTitle: (band: string) => `Außerhalb des Bands von ±${band} Pkt.`,
		furthest: (name: string, points: string) => `${name} liegt ${points} Pkt. neben dem Ziel.`,
		insideTitle: (band: string) => `Innerhalb des Bands von ±${band} Pkt.`,
		nothingToDo: 'Es muss nichts geändert werden.',
		how: 'Art des Rebalancings',
		amountBuy: 'Anlagebetrag, € (leer: berechnen)',
		amountSell: 'Neues Geld, € (optional)',
		badAmount: 'Gib einen positiven Betrag mit höchstens zwei Nachkommastellen ein.',
		backInside: (band: string) => `Zurück in ±${band} Pkt.`,
		exact: 'Exakte Ziele',
		caption: (name: string) => `Jeder ETF von ${name}: Wert, Ziel, Ist-Anteil und geplante Order`,
		points: (value: string) => `${value} Pkt.`,
		outsideBand: 'außerhalb des Bands',
		buy: (amount: string) => `Kauf ${amount}`,
		sell: (amount: string) => `Verkauf ${amount}`,
		unknown: 'unbekannt',
		planFailed: (error: string) => `Der Plan konnte nicht geladen werden: ${error}`,
		calculating: 'Wird berechnet …',
		invests: (amount: string) => `Legt ${amount} an.`,
		buysSells: (buys: string, sells: string) => `Kauft für ${buys}, verkauft für ${sells}.`,
		beforeFeesTax:
			'Vor Gebühren und Steuern. Der Gewinn ist eine Schätzung aus deinen ältesten Posten.',
		beforeFees: 'Vor Gebühren.',
		valuedFrom: (date: string) => `Heutige Stückzahlen, mit Werten vom ${date} oder neuer.`,
		inHoldings: (value: string, share: string) =>
			`Im Bestand: ${value}, ${share} des Depots. Ziele änderst du auf der`,
		where: 'Wo der Wert liegt',
		exposureProblem: 'data/exposure.json hat ein Problem',
		countries: 'Länder',
		sectors: 'Sektoren',
		noCountries: 'Noch keine Länderdaten. Erfasse sie auf der',
		noSectors: 'Noch keine Sektordaten. Erfasse sie auf der',
		countriesOf: (name: string) => `Länder von ${name}`,
		sectorsOf: (name: string) => `Sektoren von ${name}`,
		asOf: (date: string) => `Stand ${date} ·`,
		enteredInConfig: 'in der Konfiguration erfasst',
		withoutData: (n: number) => `${n} ${n === 1 ? 'Position' : 'Positionen'} ohne Daten.`
	},
	api: {
		unreachable: 'Das Backend ist nicht erreichbar. Läuft `just dev`?',
		unexpected: (status: number) => `Unerwartete Antwort vom Backend (HTTP ${status}).`
	},
	importPage: {
		title: 'Import',
		folder:
			'Lege die PDFs aus dem ING-Postfach in data/raw/ing/ ab. Unterordner wie kauf/ und verkauf/ sind in Ordnung. Depotauszüge gehören nach data/raw/ing/auszug/.',
		formats:
			'Gelesen werden: Wertpapierabrechnung Kauf, Kauf aus Sparplan und Verkauf, in EUR. Dateinamen müssen auf .pdf (klein geschrieben) enden.',
		stepTrades:
			'Neue Buchungen kommen in data/events.csv. Schlägt eine Datei fehl, wird nichts geschrieben und es werden keine Kurse abgerufen.',
		stepSecurities:
			'Neue Wertpapiere bekommen eine Zeile in data/securities.csv. Trage dort den Ticker ein und drücke dann erneut auf Import.',
		stepPrices: 'Kurse und Dividenden werden von Yahoo abgerufen.',
		internet: 'Dabei wird das Internet genutzt.',
		sent: 'Gesendet werden nur Ticker und ein Zeitraum, nie eine ISIN, ein Name, eine Stückzahl oder ein Betrag.',
		statements: 'Depotauszüge bringen keine Buchungen; die Übersicht liest sie aus ihrem Ordner.',
		start: 'Importieren',
		running: 'Import und Kursabruf laufen … das kann eine Minute dauern',
		requestFailed: 'Der Import wurde nicht abgeschlossen',
		noPdfs: 'Keine PDFs in data/raw/ing/ gefunden',
		imported: (added: number, unchanged: number, files: number) =>
			`${added} ${added === 1 ? 'Buchung' : 'Buchungen'} neu, ${unchanged} schon vorhanden (${files} ${files === 1 ? 'Datei' : 'Dateien'})`,
		nothingImported: (failed: number, files: number) =>
			`Nichts importiert: ${failed} von ${files} ${files === 1 ? 'Datei' : 'Dateien'} fehlgeschlagen`,
		rowsAdded: (n: number) =>
			`${n} ${n === 1 ? 'Zeile' : 'Zeilen'} in securities.csv hinzugefügt`,
		withoutTicker: (n: number) =>
			n === 1
				? '1 Zeile in securities.csv hat keinen Ticker; sie bekommt keine Kurse.'
				: `${n} Zeilen in securities.csv haben keinen Ticker; sie bekommen keine Kurse.`,
		securitiesFailed: 'securities.csv wurde nicht aktualisiert',
		pricesFetched: (n: number) => `Kurse für ${n} Ticker abgerufen`,
		tickersFailed: (tickers: string) => `Fehlgeschlagen, alte Kurse bleiben: ${tickers}`,
		skipped: {
			import_failed: 'Keine Kurse abgerufen: der Import ist fehlgeschlagen',
			no_events: 'Keine Kurse abgerufen: es gibt noch keine Buchungen',
			disabled: 'Keine Kurse abgerufen: Demo-Modus'
		},
		pricesFailed: 'Die Kurse wurden nicht abgerufen',
		openDashboard: 'Zur Übersicht'
	},
	slices: {
		unclassified: 'Nicht zugeordnet',
		noData: 'Keine Daten',
		other: 'Sonstige',
		otherCount: (n: number) => `Sonstige (${n})`
	},
	kpi: {
		empty: 'Noch keine Kennzahlen',
		cost: 'Einstand',
		costIncomplete: 'unvollständig: siehe Prüfungen',
		realised: 'Realisierter Gewinn',
		noMatchingBuy: 'ein Verkauf hat keinen passenden Kauf',
		beforeTax: 'vor Steuern',
		positions: 'Positionen',
		checks: 'Prüfungen',
		passed: 'Bestanden',
		failed: 'Fehlgeschlagen',
		notChecked: 'Nicht geprüft',
		allMatch: (matched: number, unverified: number) =>
			`Verkäufe wie bei der ING: ${matched}` +
			(unverified > 0 ? `, ungeprüft: ${unverified}` : ''),
		problemsFound: (n: number) => `${n} ${n === 1 ? 'Problem' : 'Probleme'} gefunden`,
		reasons: {
			no_events: 'keine Buchungen',
			no_statements: 'keine Depotauszüge',
			no_positions_compared: 'keine Auszugspositionen verglichen',
			no_ing_figure: 'kein Verkauf hat eine ING-Angabe'
		},
		nothingCompared: 'nichts wurde verglichen'
	},
	config: {
		pageTitle: 'Konfiguration – Gibbon Finance',
		sections: 'Konfiguration',
		tabs: {
			strategies: 'Strategien',
			exposure: 'Länder- & Sektordaten',
			goal: 'Ziel'
		}
	},
	editor: {
		loading: 'Wird geladen …',
		fixBefore: 'Korrigiere oder entferne',
		fixAfter: ' und lade dann neu.',
		save: 'Speichern',
		saved: 'Gespeichert.',
		notSaved: 'Nicht gespeichert',
		notHeld: '· nicht im Bestand'
	},
	exposureEditor: {
		loadFailed: 'Die Daten können nicht bearbeitet werden',
		emptyTitle: 'Kein ETF zu beschreiben',
		emptyBefore: 'Hier erscheint ein ETF, der im Bestand ist und',
		emptyIn: 'in',
		emptyAfter: ' hat.',
		intro:
			'Übernimm die Anteile aus dem Factsheet jedes Fonds. Was du nicht aufführst, zählt als „Sonstige“. Um die Daten eines ETF zu entfernen, lösche alle seine Zeilen und speichere.',
		date: 'Stand der Daten',
		pickSector: 'Sektor wählen',
		notEntered: 'Nicht erfasst.',
		tooMuch: (total: string) => `⚠ ${total} % erfasst, mehr als 100 %.`,
		entered: (total: string) => `${total} % erfasst, der Rest ist „Sonstige“.`,
		missingDate: (name: string) => `Bei „${name}“ fehlt der Stand der Daten.`,
		countries: {
			title: 'Länder',
			input: 'Land',
			add: '+ Land hinzufügen',
			shareOf: (name: string) => `Anteil von ${name || 'Land'} in Prozent`,
			remove: (name: string) => `${name || 'Land'} entfernen`,
			missing: {
				noName: (name: string) => `„${name}“ hat eine Länderzeile ohne Namen.`,
				noShare: (name: string) => `„${name}“ braucht in jeder Länderzeile einen Anteil über 0.`,
				twice: (name: string) => `„${name}“ führt ein Land doppelt auf.`,
				over: (name: string) => `Bei „${name}“ ergeben die Länder zusammen mehr als 100 %.`
			}
		},
		sectors: {
			title: 'Sektoren',
			input: 'Sektor',
			add: '+ Sektor hinzufügen',
			shareOf: (name: string) => `Anteil von ${name || 'Sektor'} in Prozent`,
			remove: (name: string) => `${name || 'Sektor'} entfernen`,
			missing: {
				noName: (name: string) => `„${name}“ hat eine Sektorzeile ohne Namen.`,
				noShare: (name: string) => `„${name}“ braucht in jeder Sektorzeile einen Anteil über 0.`,
				twice: (name: string) => `„${name}“ führt einen Sektor doppelt auf.`,
				over: (name: string) => `Bei „${name}“ ergeben die Sektoren zusammen mehr als 100 %.`
			}
		}
	},
	sectors: {
		'Communication Services': 'Kommunikationsdienste',
		'Consumer Discretionary': 'Nicht-Basiskonsumgüter',
		'Consumer Staples': 'Basiskonsumgüter',
		Energy: 'Energie',
		Financials: 'Finanzwesen',
		'Health Care': 'Gesundheitswesen',
		Industrials: 'Industrie',
		'Information Technology': 'Informationstechnologie',
		Materials: 'Grundstoffe',
		'Real Estate': 'Immobilien',
		Utilities: 'Versorger',
		Other: 'Sonstige'
	},
	goalEditor: {
		loadFailed: 'Das Ziel kann nicht bearbeitet werden',
		target: 'Zielbetrag in €',
		targetDate: 'Zieldatum (optional)',
		monthly: 'Monatliche Einzahlung in €',
		rate: 'Basisrendite % p.a. (optional)',
		ratePlaceholder: 'aus deiner Rendite',
		years: 'Jahre in der Prognose',
		inflation: 'Inflation % p.a. (optional)',
		missing: {
			target: 'Der Zielbetrag muss über 0 und höchstens 1.000.000.000.000 liegen, ohne Tausendertrennzeichen.',
			monthly: 'Der Monatsbetrag muss von 0 bis 10.000.000 reichen, ohne Tausendertrennzeichen.',
			rate: 'Die Basisrendite muss über -100 und höchstens 100 sein.',
			years: 'Die Jahre müssen eine ganze Zahl von 1 bis 50 sein.',
			inflation: 'Die Inflation muss 0 oder mehr und unter 100 sein.'
		},
		pictures: 'Bilder',
		picturesNote:
			'Das erste Bild erscheint von Anfang an, das letzte, sobald das Ziel erreicht ist, die anderen gleichmäßig dazwischen. Ein entferntes Bild verschwindet erst beim Speichern.',
		noPictures: 'Noch keine Bilder.',
		picture: (n: number) => `Bild ${n}`,
		from: (percent: number) => `ab ${percent} %`,
		moveUp: (n: number) => `Bild ${n} nach oben`,
		moveDown: (n: number) => `Bild ${n} nach unten`,
		removePicture: (n: number) => `Bild ${n} entfernen`,
		remove: 'Entfernen',
		add: (max: number) =>
			`Bilder hinzufügen (PNG, JPEG oder WebP, je höchstens 5 MB, insgesamt ${max})`,
		uploading: 'Wird hochgeladen …',
		notUploaded: 'Nicht hochgeladen',
		tooMany: (file: string, max: number) => `${file}: höchstens ${max} Bilder.`,
		wrongFile: (file: string) =>
			`${file}: lade ein PNG-, JPEG- oder WebP-Bild mit höchstens 5 MB hoch.`
	},
	strategiesEditor: {
		loadFailed: 'Die Strategien können nicht bearbeitet werden',
		needsChange: 'Eine gespeicherte Strategie muss geändert werden',
		untick: 'Entferne den Haken beim unten markierten ETF und speichere.',
		title: 'Strategien',
		unnamed: 'Ohne Namen',
		add: '+ Neue Strategie',
		emptyTitle: 'Noch keine Strategie',
		emptyBody:
			'Eine Strategie bündelt ETFs mit Zielgewichten. Lege eine mit „Neue Strategie“ an.',
		name: 'Name',
		band: 'Band, ± Prozentpunkte (0,5 bis 50)',
		noCandidates: 'Kein ETF zur Auswahl',
		candidateBefore: 'Zur Auswahl steht ein ETF, der im Bestand ist und',
		candidateIn: 'in',
		candidateAfter: ' hat.',
		inStrategy: (name: string) => `· in ${name}`,
		inAnother: '· in einer anderen Strategie',
		weightOf: (name: string) => `Zielgewicht von ${name} in Prozent`,
		total: (total: string) => `Summe ${total} %`,
		remove: 'Löschen',
		confirmRemove: (name: string) => `Strategie „${name}“ löschen?`,
		missing: {
			name: (name: string) => `„${name}“ braucht einen Namen.`,
			band: (name: string) => `„${name}“ braucht ein Band als Zahl.`,
			noEtf: (name: string) => `„${name}“ braucht mindestens einen ETF.`,
			weight: (name: string) => `„${name}“ braucht für jeden gewählten ETF ein Gewicht über 0.`,
			sum: (name: string) => `Bei „${name}“ müssen die Gewichte zusammen 100 ergeben.`
		},
		problems: {
			no_securities_row: 'keine Zeile in securities.csv',
			not_etf: 'die asset_class in securities.csv ist nicht ETF',
			isin_changed: 'die ISIN hat sich geändert; wähle die neue'
		}
	}
};
