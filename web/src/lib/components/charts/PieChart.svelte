<script lang="ts">
	import { arc, pie } from 'd3-shape';
	import { formatAmount, formatPercent } from '../../format';
	import { messages } from '../../i18n/i18n.svelte';
	import { tone, type SliceKind } from './tones';

	interface Row {
		label: string; // already translated
		kind: SliceKind;
		value: string;
		weight_pct: string;
	}

	// The label alone is not unique: the user's own text can equal a translated "Other".
	const key = (row: Row) => `${row.kind}:${row.label}`;

	// `rows` are shown in the order given, with at most seven besides "Other" and "No data".
	let { rows, ariaLabel }: { rows: Row[]; ariaLabel: string } = $props();

	const t = $derived(messages());

	// A donut in a square of 200 user units, centred on the origin.
	const outer = 100;
	const inner = 64;
	const path = arc<{ startAngle: number; endAngle: number }>()
		.innerRadius(inner)
		.outerRadius(outer);

	const slices = $derived(
		pie<Row>()
			.sort(null)
			.value((row) => Number(row.value))(rows)
			.map((slice, i) => ({
				row: slice.data,
				tone: tone(slice.data.kind, i),
				d: path(slice) ?? ''
			}))
	);

	// The slice under the pointer, else the largest, fills the centre.
	let active = $state<string | null>(null);
	const largest = $derived(
		rows.reduce<Row | null>(
			(best, row) => (best === null || Number(row.value) > Number(best.value) ? row : best),
			null
		)
	);
	const shown = $derived(rows.find((row) => key(row) === active) ?? largest);
	const summary = $derived(
		`${ariaLabel}: ${rows.map((row) => `${row.label} ${formatPercent(row.weight_pct)}`).join(', ')}`
	);
</script>

<div class="chart">
	<div class="ring">
		<svg viewBox="-102 -102 204 204" role="img" aria-label={summary}>
			{#each slices as slice (key(slice.row))}
				<path
					class={slice.tone}
					class:faded={active !== null && active !== key(slice.row)}
					d={slice.d}
					role="presentation"
					onpointerenter={() => (active = key(slice.row))}
					onpointerleave={() => (active = null)}
				/>
			{/each}
		</svg>
		{#if shown !== null}
			<div class="centre" aria-hidden="true">
				<strong>{formatPercent(shown.weight_pct)}</strong>
				<span>{shown.label}</span>
			</div>
		{/if}
	</div>
	<ul class="legend">
		{#each slices as slice (key(slice.row))}
			<li
				onpointerenter={() => (active = key(slice.row))}
				onpointerleave={() => (active = null)}
			>
				<span class="key {slice.tone}" aria-hidden="true"></span>
				<span class="name">{slice.row.label}</span>
				<span class="share">{formatPercent(slice.row.weight_pct)}</span>
			</li>
		{/each}
	</ul>
</div>

<details>
	<summary>{t.chart.asTable}</summary>
	<table>
		<caption class="sr-only">{ariaLabel}</caption>
		<thead>
			<tr>
				<th scope="col">{t.chart.name}</th>
				<th scope="col" class="end">{t.chart.value}</th>
				<th scope="col" class="end">{t.chart.share}</th>
			</tr>
		</thead>
		<tbody>
			{#each rows as row (key(row))}
				<tr>
					<th scope="row">{row.label}</th>
					<td class="end">{formatAmount(row.value, 'EUR')}</td>
					<td class="end">{formatPercent(row.weight_pct)}</td>
				</tr>
			{/each}
		</tbody>
	</table>
</details>

<style>
	.chart {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: center;
		gap: var(--space-4);
	}
	.ring {
		position: relative;
		width: min(100%, calc(var(--space-8) * 3.5));
		aspect-ratio: 1;
	}
	svg {
		width: 100%;
		height: 100%;
	}
	/* The gap in the card's colour keeps neighbours apart without relying on hue. */
	/* `--tone` comes from the shared classes in base.css. */
	path {
		fill: var(--tone);
		stroke: var(--surface-1);
		stroke-width: 2px;
		vector-effect: non-scaling-stroke;
	}
	path.faded {
		opacity: 0.4;
	}
	path.none {
		fill: var(--surface-1);
		stroke: var(--ink-3);
		stroke-width: var(--hairline);
		stroke-dasharray: 4 3;
	}
	.key.none {
		border: var(--hairline) dashed var(--ink-3);
	}
	/* A square inside the hole, so a long name wraps and stays inside. */
	.centre {
		position: absolute;
		inset: 25%;
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		text-align: center;
		pointer-events: none;
		overflow-wrap: anywhere;
	}
	.centre strong {
		font-size: var(--text-xl);
		font-variant-numeric: tabular-nums;
	}
	.centre span {
		font-size: var(--text-sm);
		color: var(--ink-2);
	}
	.legend {
		flex: 1 1 calc(var(--space-8) * 3);
		min-width: 0;
		margin: 0;
		padding: 0;
		list-style: none;
		font-size: var(--text-sm);
	}
	li {
		display: grid;
		grid-template-columns: auto minmax(0, 1fr) auto;
		align-items: baseline;
		gap: var(--space-2);
		padding: var(--space-1) 0;
	}
	.key {
		width: var(--space-3);
		height: var(--space-3);
		border-radius: var(--radius-sm);
		background: var(--tone);
	}
	.name {
		overflow-wrap: anywhere;
	}
	.share {
		font-variant-numeric: tabular-nums;
		color: var(--ink-2);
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
	table {
		width: 100%;
		border-collapse: collapse;
		font-variant-numeric: tabular-nums;
	}
	th,
	td {
		padding: var(--space-1) var(--space-2);
		text-align: start;
		border-bottom: var(--hairline) solid var(--line);
		font-weight: var(--weight-regular);
	}
	thead th {
		color: var(--ink-3);
	}
	.end {
		text-align: end;
	}
</style>
