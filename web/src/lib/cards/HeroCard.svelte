<script lang="ts">
	import LineChart from '../components/charts/LineChart.svelte';
	import Banner from '../components/ui/Banner.svelte';
	import Delta from '../components/ui/Delta.svelte';
	import EmptyState from '../components/ui/EmptyState.svelte';
	import SegmentedControl from '../components/ui/SegmentedControl.svelte';
	import { formatAmount, formatDate } from '../format';
	import type { DashboardResponse } from '../generated/api-types';
	import { messages } from '../i18n/i18n.svelte';

	let { data }: { data: DashboardResponse } = $props();
	const t = $derived(messages());

	let range = $state('max');
	let scrub = $state<number | null>(null);

	// Calendar arithmetic on the date strings only, to crop the x-axis. No money is calculated.
	function since(newest: string, years: number): string {
		const day = new Date(newest);
		day.setUTCFullYear(day.getUTCFullYear() - years);
		return day.toISOString().slice(0, 10);
	}

	// Where each range starts: 1 January of the newest point's year, or whole years back from it.
	const starts = $derived.by((): Record<string, string> => {
		const newest = data.history.at(-1)?.date;
		return newest
			? { YTD: `${newest.slice(0, 4)}-01-01`, '1Y': since(newest, 1), '3Y': since(newest, 3) }
			: {};
	});

	function cropped(key: string) {
		const start = starts[key];
		return start === undefined ? [] : data.history.filter((p) => p.date >= start);
	}

	// A range is offered only when it holds at least two points.
	const options = $derived([
		...(cropped('YTD').length >= 2 ? [{ value: 'YTD', label: t.hero.ytd }] : []),
		...(cropped('1Y').length >= 2 ? [{ value: '1Y', label: t.hero.oneYear }] : []),
		...(cropped('3Y').length >= 2 ? [{ value: '3Y', label: t.hero.threeYears }] : []),
		{ value: 'max', label: t.hero.max }
	]);
	const shown = $derived(range === 'max' ? data.history : cropped(range));
	const point = $derived(scrub === null ? null : (shown[scrub] ?? null));

	// The cost line breaks where the cost is unknown, rather than drawing a wrong one. It is drawn
	// only if at least one cost is known.
	const hasCost = $derived(shown.some((p) => p.cost !== null));
	const series = $derived([
		{
			id: 'value',
			label: t.hero.value,
			tone: 'accent' as const,
			points: shown.map((p) => ({ date: p.date, value: p.market_value }))
		},
		...(hasCost
			? [
					{
						id: 'cost',
						label: t.hero.cost,
						tone: 'context' as const,
						points: shown.map((p) => ({ date: p.date, value: p.cost }))
					}
				]
			: [])
	]);
</script>

{#if data.summary === null}
	<EmptyState title={t.hero.emptyTitle}>
		{t.hero.emptyBody}
	</EmptyState>
{:else}
	{@const summary = data.summary}
	<div class="hero">
		<div class="label">{t.hero.depotValue}</div>
		<div class="number">
			{formatAmount(point ? point.market_value : summary.market_value, 'EUR')}
		</div>
		<div class="change">
			{#if point}
				<span class="muted">{t.hero.costAt(formatAmount(point.cost, 'EUR'))}</span>
			{:else if summary.gain === null}
				<span class="muted">{t.hero.noGain}</span>
			{:else}
				<Delta amount={summary.gain} percent={summary.gain_pct} />
				<span class="muted">{t.hero.unrealised}</span>
			{/if}
		</div>
		<div class="muted">
			{point ? formatDate(point.date) : t.hero.asOf(formatDate(summary.as_of))}
		</div>
		<!-- How the value was made. Counts only, no money arithmetic. -->
		{#if summary.positions_priced > 0}
			{@const fromStatement =
				summary.positions - summary.positions_priced - summary.positions_unvalued}
			<div class="muted">
				{t.hero.priced(
					summary.positions_priced,
					summary.positions,
					fromStatement,
					formatDate(summary.statement_date),
					summary.price_date ? formatDate(summary.price_date) : null
				)}
			</div>
		{/if}
		{#if summary.positions_unvalued > 0}
			<div class="muted">
				{t.hero.unvalued(summary.positions_unvalued)}
			</div>
		{/if}
		{#if summary.prices_stale && summary.price_date}
			<div class="stale">
				<Banner tone="warn" title={t.hero.staleTitle}>
					{t.hero.staleBefore(formatDate(summary.price_date))}
					<code>just fetch-market</code>{t.hero.staleAfter}
				</Banner>
			</div>
		{/if}

		{#if options.length > 1}
			<div class="range">
				<SegmentedControl
					ariaLabel={t.hero.range}
					{options}
					bind:value={range}
					onchange={() => (scrub = null)}
				/>
			</div>
		{/if}

		<div class="chart">
			<LineChart
				{series}
				ariaLabel={t.hero.chart}
				onScrub={(index) => (scrub = index)}
			/>
		</div>
	</div>
{/if}

<style>
	.hero {
		min-width: 0;
	}
	.label {
		color: var(--ink-2);
		font-size: var(--text-md);
	}
	/* Proportional figures: tabular-nums is for table rows and axis ticks only. */
	.number {
		font-size: var(--text-hero);
		font-weight: var(--weight-bold);
		line-height: 1.1;
		letter-spacing: -0.02em;
		overflow-wrap: anywhere;
	}
	.change {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2);
		align-items: baseline;
		margin-top: var(--space-2);
		font-size: var(--text-lg);
	}
	.muted {
		color: var(--ink-2);
		font-size: var(--text-sm);
	}
	.stale {
		margin-top: var(--space-3);
	}
	.range {
		margin-top: var(--space-5);
	}
	.chart {
		margin-top: var(--space-3);
	}
	@media (max-width: 640px) {
		/* The chart runs edge to edge on a phone. */
		.chart {
			margin-inline: calc(-1 * var(--space-4));
		}
	}
</style>
