<script lang="ts">
	import Card from '../components/ui/Card.svelte';
	import Delta from '../components/ui/Delta.svelte';
	import EmptyState from '../components/ui/EmptyState.svelte';
	import SegmentedControl from '../components/ui/SegmentedControl.svelte';
	import { formatDate, formatPercent, formatSigned, tone } from '../format';
	import type { DashboardResponse, TradeRow } from '../generated/api-types';
	import { messages } from '../i18n/i18n.svelte';

	let { data }: { data: DashboardResponse } = $props();
	const t = $derived(messages());

	type Measure = 'absolute' | 'pct' | 'annualised';
	const measures: { value: Measure; label: string }[] = [
		{ value: 'absolute', label: '€' },
		{ value: 'pct', label: '%' },
		{ value: 'annualised', label: '% p.a.' }
	];
	let chosen = $state<string>('absolute');
	const measure = $derived(chosen as Measure);

	const bases = $derived([
		{ value: 'with', label: t.common.withDividends },
		{ value: 'price', label: t.trades.priceOnly }
	]);
	let basis = $state<string>('with');

	const trades = $derived(data.trades);
	// Null without any dividend data: then there is only the price view.
	const paying = $derived(
		trades !== null &&
			trades.realised_with_dividends !== null &&
			trades.open_with_dividends !== null
			? { realised: trades.realised_with_dividends, open: trades.open_with_dividends }
			: null
	);
	const withDividends = $derived(paying !== null && basis === 'with');
	const shown = $derived(
		trades === null
			? null
			: withDividends && paying !== null
				? paying
				: { realised: trades.realised, open: trades.open }
	);
	// Every row has an absolute gain, so this list is empty only when there are no rows at all.
	const hasRows = $derived(
		trades !== null &&
			(trades.realised.absolute.best.length > 0 || trades.open.absolute.best.length > 0)
	);

	function gain(row: TradeRow): string {
		return withDividends ? row.gain_with_dividends : row.gain;
	}

	function figure(row: TradeRow, which: Measure): string | null {
		if (which === 'absolute') return gain(row);
		if (which === 'pct') return withDividends ? row.gain_pct_with_dividends : row.gain_pct;
		return withDividends ? row.annualised_pct_with_dividends : row.annualised_pct;
	}

	// The measures that are not selected, shown small beside the selected one.
	const others = $derived(measures.filter((item) => item.value !== measure));

	let open = $state<Record<string, boolean>>({});

	function detailsId(row: TradeRow): string {
		return 'trade-' + row.id.replace(/[^A-Za-z0-9_-]/g, '-');
	}
</script>

{#snippet list(heading: string, rows: TradeRow[], dated: 'soldHeld' | 'valuedHeld')}
	{#if rows.length > 0}
		<div class="list">
			<h4>{heading}</h4>
			<ol>
				{#each rows as row (row.id)}
					<li>
						<button
							type="button"
							class="row"
							aria-expanded={open[row.id] ?? false}
							aria-controls={detailsId(row)}
							onclick={() => (open[row.id] = !open[row.id])}
						>
							<span class="title">
								<span aria-hidden="true">{open[row.id] ? '▾' : '▸'}</span>
								<span class="name">{row.name}</span>
								{#if row.verified === false}
									<span class="tag">{t.trades.unverified}</span>
								{/if}
							</span>
							<span class="main">
								{#if measure === 'absolute'}
									<Delta amount={gain(row)} />
								{:else}
									<span class={tone(figure(row, measure))}>
										{formatPercent(figure(row, measure), true)}
									</span>
								{/if}
							</span>
						</button>
						{#if open[row.id]}
							<div class="details" id={detailsId(row)}>
								<span>{t.trades[dated](formatDate(row.date), row.held_days)}</span>
								<span>
									{#each others as other, index (other.value)}
										{#if index > 0}·{/if}
										{other.label}
										{#if other.value === 'absolute'}
											{formatSigned(gain(row), 'EUR')}
										{:else}
											{formatPercent(figure(row, other.value), true)}
										{/if}
									{/each}
								</span>
								{#if withDividends}
									<span>
										{t.trades.gains(
											formatSigned(row.gain, 'EUR'),
											row.dividends === null ? '–' : formatSigned(row.dividends, 'EUR')
										)}
									</span>
								{/if}
							</div>
						{/if}
					</li>
				{/each}
			</ol>
		</div>
	{/if}
{/snippet}

{#snippet section(
	title: string,
	ranking: { best: TradeRow[]; worst: TradeRow[]; unranked: number },
	dated: 'soldHeld' | 'valuedHeld',
	unknown: number
)}
	<h3>{title}</h3>
	<div class="lists">
		{@render list(t.trades.best, ranking.best, dated)}
		{@render list(t.trades.worst, ranking.worst, dated)}
	</div>
	{#if ranking.unranked > 0}
		<p class="note">{t.trades.unranked(ranking.unranked, t.trades.why[measure])}</p>
	{/if}
	{#if withDividends && unknown > 0}
		<p class="note">{t.trades.withoutDividendData(unknown)}</p>
	{/if}
{/snippet}

<Card title={t.trades.title}>
	{#snippet actions()}
		<SegmentedControl ariaLabel={t.trades.rankBy} options={measures} bind:value={chosen} />
	{/snippet}

	{#if trades === null || shown === null || !hasRows}
		<EmptyState title={t.trades.emptyTitle}>
			{t.trades.emptyBody}
		</EmptyState>
	{:else}
		{#if paying !== null}
			<SegmentedControl ariaLabel={t.trades.countDividends} options={bases} bind:value={basis} />
		{/if}
		<p class="note">
			{t.trades.note}
			{#if withDividends}
				{t.trades.grossNote}
			{/if}
		</p>

		{#if trades.realised_count > 0}
			{@render section(
				t.trades.realised,
				shown.realised[measure],
				'soldHeld',
				trades.realised_without_dividend_data
			)}
		{/if}
		{#if trades.excluded_uncovered > 0}
			<p class="note">{t.trades.uncovered(trades.excluded_uncovered)}</p>
		{/if}

		{#if trades.open.absolute.best.length > 0}
			{@render section(
				t.trades.open,
				shown.open[measure],
				'valuedHeld',
				trades.open_without_dividend_data
			)}
		{/if}
	{/if}
</Card>

<style>
	.note {
		margin: var(--space-1) 0 var(--space-4);
		color: var(--ink-2);
		font-size: var(--text-sm);
	}
	h3 {
		margin: var(--space-5) 0 var(--space-2);
		font-size: var(--text-sm);
		font-weight: var(--weight-bold);
		color: var(--ink-2);
	}
	h4 {
		margin: var(--space-2) 0;
		font-size: var(--text-sm);
		font-weight: var(--weight-medium);
		color: var(--ink-3);
	}
	.lists {
		display: grid;
		grid-template-columns: minmax(0, 1fr);
		gap: var(--space-4);
	}
	@media (min-width: 820px) {
		.lists {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
	}
	.list {
		min-width: 0;
	}
	ol {
		margin: 0;
		padding: 0;
		list-style: none;
		font-variant-numeric: tabular-nums;
	}
	li {
		border-bottom: var(--hairline) solid var(--line);
	}
	.row {
		display: flex;
		justify-content: space-between;
		align-items: baseline;
		gap: var(--space-3);
		width: 100%;
		min-height: var(--touch-min);
		padding: var(--space-3) 0;
		border: 0;
		background: none;
		font: inherit;
		color: var(--ink);
		text-align: start;
		cursor: pointer;
	}
	.title {
		min-width: 0;
		overflow-wrap: anywhere;
	}
	.name {
		font-weight: var(--weight-medium);
	}
	.main {
		flex-shrink: 0;
		font-weight: var(--weight-bold);
	}
	.details {
		padding: 0 0 var(--space-3) var(--space-5);
		color: var(--ink-2);
		font-size: var(--text-sm);
	}
	.details > span {
		display: block;
	}
	.tag {
		margin-inline-start: var(--space-1);
		padding: 0 var(--space-2);
		border: var(--hairline) solid var(--line-strong);
		border-radius: var(--radius-pill);
		white-space: nowrap;
	}
	.gain {
		color: var(--gain);
	}
	.loss {
		color: var(--loss);
	}
</style>
