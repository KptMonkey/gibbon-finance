<script lang="ts">
	import Delta from '../components/ui/Delta.svelte';
	import EmptyState from '../components/ui/EmptyState.svelte';
	import StatTile from '../components/ui/StatTile.svelte';
	import { formatAmount } from '../format';
	import type { DashboardResponse } from '../generated/api-types';
	import { messages } from '../i18n/i18n.svelte';

	let { data }: { data: DashboardResponse } = $props();
	const t = $derived(messages());

	const health = $derived(data.health);
	const matched = $derived(health.sells_exact + health.sells_tolerance);
	const problems = $derived(
		health.sells_mismatched + health.sells_uncovered + health.positions_mismatched
	);
</script>

{#if data.summary === null}
	<EmptyState title={t.kpi.empty} />
{:else}
	{@const summary = data.summary}
	<div class="tiles">
		<StatTile label={t.kpi.cost} value={formatAmount(summary.cost, 'EUR')}>
			{#if summary.cost === null}{t.kpi.costIncomplete}{/if}
		</StatTile>

		<StatTile label={t.kpi.realised}>
			{#snippet value()}
				{#if summary.realised === null}
					–
				{:else}
					<Delta amount={summary.realised} />
				{/if}
			{/snippet}
			{summary.realised === null ? t.kpi.noMatchingBuy : t.kpi.beforeTax}
		</StatTile>

		<StatTile label={t.kpi.positions} value={String(summary.positions)} />

		<!-- The state is an icon plus words. A run that compared nothing never shows success. -->
		<StatTile label={t.kpi.checks}>
			{#snippet value()}
				{#if health.verdict === 'passed'}
					<span aria-hidden="true">✓</span> {t.kpi.passed}
				{:else if health.verdict === 'failed'}
					<span class="bad"><span aria-hidden="true">✕</span> {t.kpi.failed}</span>
				{:else}
					<span aria-hidden="true">–</span> {t.kpi.notChecked}
				{/if}
			{/snippet}
			{#if health.verdict === 'passed'}
				{t.kpi.allMatch(matched, health.sells_unverified)}
			{:else if health.verdict === 'failed'}
				{t.kpi.problemsFound(problems)}
			{:else}
				{health.reason === null ? t.kpi.nothingCompared : t.kpi.reasons[health.reason]}
			{/if}
		</StatTile>
	</div>
{/if}

<style>
	.tiles {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: var(--space-3);
	}
	.bad {
		color: var(--critical);
	}
	@media (min-width: 1024px) {
		.tiles {
			grid-template-columns: repeat(4, minmax(0, 1fr));
		}
	}
</style>
