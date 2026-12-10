<script lang="ts">
	import RankedBars from '../components/charts/RankedBars.svelte';
	import Card from '../components/ui/Card.svelte';
	import EmptyState from '../components/ui/EmptyState.svelte';
	import { formatAmount } from '../format';
	import type { DashboardResponse } from '../generated/api-types';
	import { messages } from '../i18n/i18n.svelte';

	let { data }: { data: DashboardResponse } = $props();
	const t = $derived(messages());

	// Bars are as long as the year's amount is of the largest year. For display only.
	const rows = $derived.by(() => {
		const years = data.dividends?.per_year ?? [];
		const largest = Math.max(...years.map((item) => Number(item.amount)), 0);
		return years.map((item) => ({
			label: String(item.year),
			value: formatAmount(item.amount, 'EUR'),
			widthPct: largest > 0 ? (Number(item.amount) / largest) * 100 : 0
		}));
	});
</script>

<Card title={t.dividends.title}>
	{#if data.dividends === null}
		<EmptyState title={t.dividends.emptyTitle}>
			{t.dividends.emptyBefore} <code>data/securities.csv</code>
			{t.dividends.emptyBetween} <code>just fetch-market</code>{t.dividends.emptyAfter}
		</EmptyState>
	{:else}
		<div class="total">{formatAmount(data.dividends.total, 'EUR')}</div>
		<p class="note">{t.dividends.gross}</p>
		{#if rows.length > 0}
			<RankedBars {rows} />
		{/if}
		{#if data.dividends.uncertain_count > 0}
			<p class="note">
				{t.dividends.uncertain(data.dividends.uncertain_count)}
			</p>
		{/if}
		{#if data.dividends.not_converted_count > 0}
			<p class="note">
				{t.dividends.notConverted(data.dividends.not_converted_count)}
			</p>
		{/if}
	{/if}
</Card>

<style>
	.total {
		font-size: var(--text-xl);
		font-weight: var(--weight-bold);
	}
	.note {
		margin: var(--space-1) 0 var(--space-4);
		color: var(--ink-2);
		font-size: var(--text-sm);
	}
	.total + .note {
		margin-bottom: var(--space-4);
	}
</style>
