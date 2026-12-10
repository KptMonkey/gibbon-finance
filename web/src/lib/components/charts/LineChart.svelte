<script lang="ts">
	import { bisector, extent } from 'd3-array';
	import { scaleLinear, scaleUtc } from 'd3-scale';
	import { area, curveLinear, line } from 'd3-shape';
	import { formatAmount, formatDate } from '../../format';
	import { language, messages } from '../../i18n/i18n.svelte';

	interface Point {
		date: string; // yyyy-mm-dd
		value: string | null; // money as the API sends it; null where it is unknown
	}

	// A point of a band: always known.
	interface BandPoint {
		date: string;
		value: string;
	}

	interface Series {
		id: string;
		label: string;
		// `series-*` are for comparing several lines of equal weight; they get no end label.
		tone: 'accent' | 'context' | 'series-1' | 'series-2' | 'series-3' | 'series-4';
		points: Point[];
	}

	// A shaded area between two lines, drawn under the series. `lower` and `upper` share dates.
	interface Band {
		label: string;
		lower: BandPoint[];
		upper: BandPoint[];
	}

	// A dashed horizontal line, for a target.
	interface Reference {
		label: string;
		value: string;
	}

	interface Props {
		series: Series[];
		band?: Band;
		reference?: Reference;
		height?: number;
		ariaLabel: string;
		// The unit of the printed values; null for an index or another plain number.
		currency?: string | null;
		// Index into the first series, or null when the pointer leaves.
		onScrub?: (index: number | null) => void;
	}

	let {
		series,
		band,
		reference,
		height = 280,
		ariaLabel,
		currency = 'EUR',
		onScrub
	}: Props = $props();

	const t = $derived(messages());
	const printed = (value: string | null | undefined) => formatAmount(value, currency ?? undefined);

	// Geometry in SVG user units (not CSS). Room for the y labels on the left and the end labels.
	const margin = { top: 20, right: 24, bottom: 28, left: 56 };
	const markerRadius = 5;
	const labelGap = 12;

	let width = $state(0);
	let active = $state<number | null>(null);

	// Numbers here place marks only. Every printed value is the API's string.
	type Pt = { t: Date; v: number | null; raw: Point };
	type Known = Pt & { v: number };
	const prepared = $derived(
		series.map((s) => {
			const pts: Pt[] = s.points.map((p) => ({
				t: new Date(p.date),
				v: p.value === null ? null : Number(p.value),
				raw: p
			}));
			// `known` leaves out the dates without a value: they place no mark and no label.
			return { ...s, pts, known: pts.filter((d): d is Known => d.v !== null) };
		})
	);
	const all = $derived(prepared.flatMap((s) => s.known));
	const primary = $derived(prepared[0]?.pts ?? []);
	const bandPts = $derived(
		(band?.lower ?? []).map((p, i) => ({
			t: new Date(p.date),
			lo: Number(p.value),
			hi: Number(band?.upper[i]?.value ?? p.value)
		}))
	);
	const referenceValue = $derived(reference ? Number(reference.value) : null);

	// The domains cover the band and the reference line too.
	const xDomain = $derived(
		extent([...all.map((d) => d.t), ...bandPts.map((d) => d.t)]) as [Date, Date]
	);
	const yDomain = $derived(
		extent([
			...all.map((d) => d.v),
			...bandPts.flatMap((d) => [d.lo, d.hi]),
			...(referenceValue === null ? [] : [referenceValue])
		]) as [number, number]
	);
	const x = $derived(
		scaleUtc()
			.domain(xDomain[0] ? xDomain : [new Date(), new Date()])
			.range([margin.left, Math.max(margin.left + 1, width - margin.right)])
	);
	const y = $derived(
		scaleLinear()
			.domain(yDomain[0] !== undefined ? yDomain : [0, 1])
			.nice()
			.range([height - margin.bottom, margin.top])
	);

	// Only ticks at midnight: over a few days d3 also ticks between them, which would repeat a date.
	const xTicks = $derived(x.ticks(width < 480 ? 3 : 6).filter((tick) => tick.getUTCHours() === 0));
	// Our own x labels: d3 only knows English month names. The year on 1 January, the month on the
	// first of a month, else day and month as the dates are printed.
	const monthName = $derived(
		new Intl.DateTimeFormat(language(), { month: 'short', timeZone: 'UTC' })
	);
	const two = (value: number) => String(value).padStart(2, '0');
	function xFormat(tick: Date): string {
		if (tick.getUTCDate() !== 1) {
			return `${two(tick.getUTCDate())}.${two(tick.getUTCMonth() + 1)}.`;
		}
		return tick.getUTCMonth() === 0 ? String(tick.getUTCFullYear()) : monthName.format(tick);
	}
	const yTicks = $derived(y.ticks(4));
	// As many decimals as the step between two ticks needs (0.1 steps print 100,1), at most 2. The
	// small epsilon keeps a step of 0.0999… from counting as 0.01.
	const yDigits = $derived.by(() => {
		const step = yTicks.length < 2 ? 0 : yTicks[1] - yTicks[0];
		return step <= 0 ? 0 : Math.min(2, Math.max(0, -Math.floor(Math.log10(step) + 1e-9)));
	});
	const yLabel = $derived(
		new Intl.NumberFormat('de-DE', {
			minimumFractionDigits: yDigits,
			maximumFractionDigits: yDigits
		})
	);
	const unit = $derived(currency === null ? t.chart.index : currency === 'EUR' ? '€' : currency);

	// A date without a value breaks the line instead of joining its neighbours.
	const draw = $derived(
		line<Pt>()
			.defined((d) => d.v !== null)
			.x((d) => x(d.t))
			.y((d) => y(d.v ?? 0))
			.curve(curveLinear)
	);

	const drawBand = $derived(
		area<(typeof bandPts)[number]>()
			.x((d) => x(d.t))
			.y0((d) => y(d.lo))
			.y1((d) => y(d.hi))
			.curve(curveLinear)
	);

	// The end label of the highest line goes above its point, the others below.
	const endRank = $derived(
		[...prepared]
			.filter((s) => s.known.length > 0)
			.sort((a, b) => b.known[b.known.length - 1].v - a.known[a.known.length - 1].v)
			.map((s) => s.id)
	);

	const nearest = bisector((d: Pt) => d.t).center;

	function setActive(index: number | null) {
		if (index === active) return;
		active = index;
		onScrub?.(index);
	}

	function scrubTo(event: PointerEvent) {
		if (primary.length === 0) return;
		const box = (event.currentTarget as SVGElement).getBoundingClientRect();
		setActive(nearest(primary, x.invert(event.clientX - box.left)));
	}

	function onkeydown(event: KeyboardEvent) {
		if (primary.length === 0) return;
		const last = primary.length - 1;
		const here = active ?? last;
		let next: number | null = null;
		if (event.key === 'ArrowLeft') next = Math.max(0, here - 1);
		else if (event.key === 'ArrowRight') next = Math.min(last, here + 1);
		else if (event.key === 'Home') next = 0;
		else if (event.key === 'End') next = last;
		else if (event.key === 'Escape') next = null;
		else return;
		event.preventDefault();
		setActive(next);
	}

	const activeTime = $derived(active === null ? null : (primary[active]?.t.getTime() ?? null));
	const valueText = $derived(
		active === null || !primary[active]
			? t.chart.noPoint
			: prepared
					.map((s) => {
						const p = s.known.find((q) => q.t.getTime() === activeTime);
						return p ? `${s.label} ${printed(p.raw.value)}` : null;
					})
					.filter((text) => text !== null)
					.join(', ') + `, ${formatDate(primary[active].raw.date)}`
	);

	// The table twin: one row per date, one column per series.
	const dates = $derived(
		[
			...new Set([
				...prepared.flatMap((s) => s.pts.map((p) => p.raw.date)),
				...(band?.lower ?? []).map((p) => p.date)
			])
		].sort()
	);
	const valueByDate = $derived(
		prepared.map((s) => new Map(s.pts.map((p) => [p.raw.date, p.raw.value])))
	);
	const bandByDate = $derived(
		new Map((band?.lower ?? []).map((p, i) => [p.date, [p.value, band?.upper[i]?.value]]))
	);
</script>

<figure class="chart">
	{#if all.length === 0}
		<p class="none">{t.chart.nothing}</p>
	{:else}
		{#if prepared.length + (band ? 1 : 0) + (reference ? 1 : 0) >= 2}
			<ul class="legend" aria-label={t.chart.legend}>
				{#each prepared as s (s.id)}
					<li><span class="key {s.tone}"></span>{s.label}</li>
				{/each}
				{#if band}<li><span class="key band"></span>{band.label}</li>{/if}
				{#if reference}<li><span class="key reference"></span>{reference.label}</li>{/if}
			</ul>
		{/if}

		<!-- The selected values, in view. The hero prints its own (`onScrub`). The line is always
			there, so the plot does not jump when the pointer comes and goes. -->
		{#if !onScrub}
			<p class="readout" aria-hidden="true">{active === null ? '' : valueText}</p>
		{/if}

		<div class="plot" bind:clientWidth={width}>
			{#if width > 0}
				<!-- The slider role makes the crosshair reachable and readable with the keyboard. -->
				<svg
					{width}
					{height}
					role="slider"
					tabindex="0"
					aria-label={ariaLabel}
					aria-orientation="horizontal"
					aria-valuemin={0}
					aria-valuemax={Math.max(0, primary.length - 1)}
					aria-valuenow={active ?? Math.max(0, primary.length - 1)}
					aria-valuetext={valueText}
					onpointerdown={(event) => {
						(event.currentTarget as SVGElement).setPointerCapture(event.pointerId);
						scrubTo(event);
					}}
					onpointermove={scrubTo}
					onpointerleave={() => setActive(null)}
					onpointercancel={() => setActive(null)}
					onblur={() => setActive(null)}
					{onkeydown}
				>
					<text class="tick" x={margin.left - labelGap} y={margin.top - labelGap} text-anchor="end">
						{unit}
					</text>
					{#each yTicks as tick (tick)}
						<line class="grid" x1={margin.left} x2={width - margin.right} y1={y(tick)} y2={y(tick)} />
						<text class="tick" x={margin.left - labelGap} y={y(tick)} text-anchor="end" dy="0.32em">
							{yLabel.format(tick)}
						</text>
					{/each}
					<line
						class="base"
						x1={margin.left}
						x2={width - margin.right}
						y1={height - margin.bottom}
						y2={height - margin.bottom}
					/>
					{#each xTicks as tick (tick.getTime())}
						<text class="tick" x={x(tick)} y={height - margin.bottom + labelGap + 8} text-anchor="middle">
							{xFormat(tick)}
						</text>
					{/each}

					{#if bandPts.length >= 2}
						<path class="band" d={drawBand(bandPts) ?? ''} />
					{/if}
					{#if referenceValue !== null && reference}
						<line
							class="reference"
							x1={margin.left}
							x2={width - margin.right}
							y1={y(referenceValue)}
							y2={y(referenceValue)}
						/>
						<text
							class="reference-label"
							x={margin.left + labelGap / 2}
							y={y(referenceValue) - labelGap / 2}
						>
							{reference.label}
						</text>
					{/if}

					{#each prepared as s (s.id)}
						{#if s.known.length >= 2}
							<path class="line {s.tone}" d={draw(s.pts) ?? ''} pathLength="1" />
						{/if}
					{/each}

					<!-- The last point of every line gets a dot and a direct label. -->
					{#each prepared as s (s.id)}
						{#if s.known.length > 0}
							{@const end = s.known[s.known.length - 1]}
							<circle class="dot {s.tone}" cx={x(end.t)} cy={y(end.v)} r={markerRadius} />
							<!-- Several equal lines would print their names on top of each other. -->
							{#if s.tone === 'accent' || s.tone === 'context'}
								<text
									class="end-label {s.tone}"
									x={x(end.t)}
									y={y(end.v) + (endRank[0] === s.id ? -labelGap : labelGap + 4)}
									text-anchor="end"
								>
									{s.label}
								</text>
							{/if}
						{/if}
					{/each}

					{#if activeTime !== null}
						<line class="cross" x1={x(new Date(activeTime))} x2={x(new Date(activeTime))} y1={margin.top} y2={height - margin.bottom} />
						{#each prepared as s (s.id)}
							{@const here = s.known.find((p) => p.t.getTime() === activeTime)}
							{#if here}
								<circle class="marker {s.tone}" cx={x(here.t)} cy={y(here.v)} r={markerRadius} />
							{/if}
						{/each}
					{/if}
				</svg>
			{/if}
		</div>

		<details>
			<summary>{t.chart.asTable}</summary>
			<div class="scroll">
				<table>
					<caption class="sr-only">{ariaLabel}</caption>
					<thead>
						<tr>
							<th scope="col">{t.chart.date}</th>
							{#each prepared as s (s.id)}<th scope="col" class="end">{s.label}</th>{/each}
							{#if band}
								<th scope="col" class="end">{t.chart.low(band.label)}</th>
								<th scope="col" class="end">{t.chart.high(band.label)}</th>
							{/if}
						</tr>
					</thead>
					<tbody>
						{#each dates as date (date)}
							<tr>
								<th scope="row">{formatDate(date)}</th>
								{#each valueByDate as byDate, i (prepared[i].id)}
									<td class="end">{printed(byDate.get(date))}</td>
								{/each}
								{#if band}
									<td class="end">{printed(bandByDate.get(date)?.[0])}</td>
									<td class="end">{printed(bandByDate.get(date)?.[1])}</td>
								{/if}
							</tr>
						{/each}
					</tbody>
					{#if reference}
						<tfoot>
							<tr>
								<th scope="row">{reference.label}</th>
								<td class="end" colspan={prepared.length + (band ? 2 : 0)}>
									{printed(reference.value)}
								</td>
							</tr>
						</tfoot>
					{/if}
				</table>
			</div>
		</details>
	{/if}
</figure>

<style>
	.chart {
		margin: 0;
		min-width: 0;
	}
	.none {
		margin: 0;
		padding: var(--space-6) 0;
		text-align: center;
		color: var(--ink-3);
	}
	.legend {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-4);
		margin: 0 0 var(--space-2);
		padding: 0;
		list-style: none;
		font-size: var(--text-sm);
		color: var(--ink-2);
	}
	.legend li {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
	}
	.key {
		width: var(--space-5);
		height: var(--line-width);
		border-radius: var(--radius-pill);
	}
	.key.accent {
		background: var(--accent-line);
	}
	.key.context {
		background: var(--context-line);
	}
	.key.series-1 {
		background: var(--series-1);
	}
	.key.series-2 {
		background: var(--series-2);
	}
	.key.series-3 {
		background: var(--series-3);
	}
	.key.series-4 {
		background: var(--series-4);
	}
	.key.band {
		height: var(--space-3);
		border-radius: var(--radius-sm);
		background: var(--chart-band);
		opacity: 0.25;
	}
	.key.reference {
		height: 0;
		border-top: var(--line-width) dashed var(--chart-reference);
		background: none;
	}
	/* One line high whether or not it has text. */
	.readout {
		margin: 0 0 var(--space-2);
		min-height: 1.5em;
		font-size: var(--text-sm);
		line-height: 1.5;
		color: var(--ink-2);
		font-variant-numeric: tabular-nums;
	}
	.plot {
		width: 100%;
		--ring: var(--chart-bg, var(--page));
	}
	svg {
		display: block;
		overflow: visible;
		/* Vertical drags scroll the page; horizontal drags scrub the chart. */
		touch-action: pan-y;
		user-select: none;
		cursor: crosshair;
	}
	.grid {
		stroke: var(--line);
		stroke-width: var(--hairline);
	}
	.base {
		stroke: var(--line-strong);
		stroke-width: var(--hairline);
	}
	.tick {
		fill: var(--ink-3);
		font-size: var(--text-xs);
		font-variant-numeric: tabular-nums;
	}
	.band {
		fill: var(--chart-band);
		fill-opacity: 0.2;
		stroke: none;
	}
	.reference {
		stroke: var(--chart-reference);
		stroke-width: var(--hairline);
		stroke-dasharray: 6 4;
	}
	.reference-label {
		fill: var(--ink-2);
		font-size: var(--text-xs);
	}
	.line {
		fill: none;
		stroke-width: var(--line-width);
		stroke-linejoin: round;
		stroke-linecap: round;
		stroke-dasharray: 1;
		animation: draw var(--motion-draw) var(--ease-out) 1 both;
	}
	.line.accent {
		stroke: var(--accent-line);
	}
	.line.context {
		stroke: var(--context-line);
	}
	.line.series-1 {
		stroke: var(--series-1);
	}
	.line.series-2 {
		stroke: var(--series-2);
	}
	.line.series-3 {
		stroke: var(--series-3);
	}
	.line.series-4 {
		stroke: var(--series-4);
	}
	.dot.accent,
	.marker.accent {
		fill: var(--accent-line);
	}
	.dot.context,
	.marker.context {
		fill: var(--context-line);
	}
	.dot.series-1,
	.marker.series-1 {
		fill: var(--series-1);
	}
	.dot.series-2,
	.marker.series-2 {
		fill: var(--series-2);
	}
	.dot.series-3,
	.marker.series-3 {
		fill: var(--series-3);
	}
	.dot.series-4,
	.marker.series-4 {
		fill: var(--series-4);
	}
	/* The marker wears a ring in the background colour so it reads on top of the line. The ring
		is drawn first and the fill covers its inner half, so 2 stroke units show outside. */
	.marker {
		stroke: var(--ring);
		stroke-width: calc(2 * var(--line-width));
		paint-order: stroke;
	}
	.cross {
		stroke: var(--line-strong);
		stroke-width: var(--hairline);
	}
	.end-label {
		font-size: var(--text-xs);
		font-weight: var(--weight-medium);
	}
	.end-label.accent {
		fill: var(--accent-text);
	}
	.end-label.context {
		fill: var(--ink-3);
	}
	@keyframes draw {
		from {
			stroke-dashoffset: 1;
		}
		to {
			stroke-dashoffset: 0;
		}
	}
	details {
		margin-top: var(--space-3);
		font-size: var(--text-sm);
		color: var(--ink-2);
	}
	summary {
		cursor: pointer;
		min-height: var(--touch-min);
		display: flex;
		align-items: center;
	}
	.scroll {
		max-height: calc(var(--space-8) * 5);
		overflow: auto;
	}
	table {
		width: 100%;
		border-collapse: collapse;
		font-variant-numeric: tabular-nums;
	}
	th,
	td {
		padding: var(--space-1) var(--space-3);
		text-align: start;
		border-bottom: var(--hairline) solid var(--line);
		font-weight: var(--weight-regular);
	}
	thead th {
		position: sticky;
		top: 0;
		background: var(--surface-1);
		color: var(--ink-3);
	}
	.end {
		text-align: end;
	}
</style>
