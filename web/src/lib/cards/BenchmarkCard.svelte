<script lang="ts">
	import LineChart from '../components/charts/LineChart.svelte';
	import Banner from '../components/ui/Banner.svelte';
	import Card from '../components/ui/Card.svelte';
	import DataTable from '../components/ui/DataTable.svelte';
	import EmptyState from '../components/ui/EmptyState.svelte';
	import ScopePicker from '../components/ui/ScopePicker.svelte';
	import SegmentedControl from '../components/ui/SegmentedControl.svelte';
	import StatTile from '../components/ui/StatTile.svelte';
	import { formatAmount, formatDate, formatPercent, formatSigned, tone } from '../format';
	import type { DashboardResponse } from '../generated/api-types';
	import { messages } from '../i18n/i18n.svelte';
	import { scopeChoices } from '../i18n/labels';
	import { DEPOT, scopeStates } from '../scopes.svelte';

	let { data }: { data: DashboardResponse } = $props();
	const t = $derived(messages());
	const scopeOptions = $derived(scopeChoices(data.scopes, t));

	let scopePicked = $state<string[]>([DEPOT]);
	const states = scopeStates(
		() => data,
		() => scopePicked
	);
	const scope = $derived(states.list[0]);
	const mine = $derived(scope.id === DEPOT ? t.benchmark.yourDepot : scope.label);

	const comparison = $derived(scope.figures?.comparison ?? null);
	const available = $derived(comparison?.benchmarks.filter((b) => b.unavailable === null) ?? []);
	const unavailable = $derived(comparison?.benchmarks.filter((b) => b.unavailable !== null) ?? []);
	const hasDividends = $derived(available.some((b) => b.with_dividends !== null));

	let picked = $state('');
	let chosen = $state('with');
	// A stale or empty choice falls back to the first benchmark that could be simulated.
	const current = $derived(available.find((b) => b.ticker === picked) ?? available[0] ?? null);
	// A benchmark without dividend data has only the "without" variant, whatever was chosen.
	const withDividends = $derived(chosen === 'with' && current?.with_dividends != null);
	const variant = $derived(withDividends ? current?.with_dividends : current?.without_dividends);

	const dividendOptions = $derived([
		{ value: 'with', label: t.common.withDividends },
		{ value: 'without', label: t.common.without }
	]);
	const valueColumns = $derived([
		{ key: 'what', label: t.benchmark.valueColumn },
		{ key: 'amount', label: t.benchmark.amount, align: 'end' as const }
	]);

</script>

<Card title={t.benchmark.title}>
	{#snippet actions()}
		{#if available.length >= 2}
			<SegmentedControl
				ariaLabel={t.benchmark.pick}
				options={available.map((b) => ({ value: b.ticker, label: b.label }))}
				value={current?.ticker ?? ''}
				onchange={(value) => (picked = value)}
			/>
		{/if}
		{#if hasDividends}
			<SegmentedControl
				ariaLabel={t.benchmark.dividendSwitch}
				options={dividendOptions}
				bind:value={chosen}
			/>
		{/if}
	{/snippet}

	<ScopePicker scopes={scopeOptions} bind:selected={scopePicked} />
	{#if scope.error !== null}
		<p class="note" role="alert">{t.scopes.loadFailed(scope.label, scope.error)}</p>
	{:else if scope.figures === null}
		<p class="note" role="status">{t.scopes.loading(scope.label)}</p>
	{:else if scope.figures.benchmark_error !== null}
		<Banner tone="warn" title={t.benchmark.unusable}>{scope.figures.benchmark_error}</Banner>
	{:else if comparison === null && data.comparison !== null}
		<EmptyState title={t.benchmark.noComparison(scope.label)}>
			{t.benchmark.noComparisonBody}
		</EmptyState>
	{:else if comparison === null}
		<EmptyState title={t.benchmark.emptyTitle}>
			{t.benchmark.emptyBefore} <code>data/benchmarks.csv</code>{t.benchmark.emptyBetween}
			<code>just fetch-market</code>{t.benchmark.emptyAfter}
		</EmptyState>
	{:else}
		<p class="note">
			{t.benchmark.intro(formatDate(comparison.start), formatDate(comparison.as_of))}
		</p>

		{#if current !== null && variant != null}
			<div class="tiles">
				<StatTile label={t.benchmark.yourXirr}>
					{#snippet value()}
						<span class={tone(variant.mine_xirr_pct)}>
							{formatPercent(variant.mine_xirr_pct, true)}
						</span>
					{/snippet}
					{#if variant.mine_xirr_pct === null}
						{t.performance.xirrUnknown}
					{:else}
						{t.benchmark.sameFigure}
					{/if}
				</StatTile>

				<StatTile label={t.benchmark.theirXirr(current.label)}>
					{#snippet value()}
						<span class={tone(variant.xirr_pct)}>{formatPercent(variant.xirr_pct, true)}</span>
					{/snippet}
					{#if variant.xirr_pct === null}
						{t.benchmark.underAYear}
					{:else}
						{t.benchmark.yourFlows}
					{/if}
				</StatTile>

				<StatTile label={t.benchmark.difference}>
					{#snippet value()}
						{#if variant.xirr_diff_pp === null}
							–
						{:else}
							<span class={tone(variant.xirr_diff_pp)}>
								{t.common.pp(formatSigned(variant.xirr_diff_pp))}
							</span>
						{/if}
					{/snippet}
					{#if variant.xirr_diff_pp === null}
						{t.benchmark.needsBoth}
					{:else}
						{t.benchmark.differenceHint}
					{/if}
				</StatTile>
			</div>

			<DataTable
				caption={t.benchmark.valueCaption}
				columns={valueColumns}
				rows={[
					{ key: 'mine', what: t.benchmark.yourValue, amount: variant.mine_total },
					{ key: 'bench', what: t.benchmark.theirValue(current.label), amount: variant.total },
					{ key: 'diff', what: t.benchmark.difference, amount: variant.total_diff }
				]}
				rowKey={(row) => row.key}
			>
				{#snippet cell(row, column)}
					{#if column.key === 'what'}
						{row.what}
						{#if withDividends && row.key !== 'diff'}
							<small class="sub">{t.benchmark.withReceived}</small>
						{/if}
					{:else if row.key === 'diff'}
						{#if row.amount === null}
							–
						{:else}
							<span class={tone(row.amount)}>{formatSigned(row.amount, 'EUR')}</span>
						{/if}
					{:else}
						{formatAmount(row.amount, 'EUR')}
					{/if}
				{/snippet}
			</DataTable>

			{#if comparison.mine_series.length >= 2 && current.series.length >= 2}
				<div class="chart">
					<LineChart
						series={[
							{ id: 'mine', label: mine, tone: 'accent', points: comparison.mine_series },
							{ id: current.ticker, label: current.label, tone: 'context', points: current.series }
						]}
						ariaLabel={scope.id === DEPOT ? t.benchmark.chartDepot : t.benchmark.chart(mine)}
					/>
				</div>
				<p class="note">{t.benchmark.chartNote}</p>
			{/if}

			{#if chosen === 'with' && current.with_dividends === null}
				<p class="note">{t.benchmark.shownWithout(current.label)}</p>
			{/if}
			{#if current.clamped_sells > 0}
				<p class="note">
					{t.benchmark.clamped(
						current.clamped_sells,
						formatAmount(current.withdrawal_shortfall, 'EUR')
					)}
				</p>
			{/if}
		{/if}

		{#each unavailable as item (item.ticker)}
			<p class="note">
				<strong>{item.label}</strong> ({item.ticker}): {item.unavailable ? t.benchmark.reasons[item.unavailable] : ''}
			</p>
		{/each}
	{/if}
</Card>

<style>
	.note {
		margin: var(--space-1) 0 var(--space-4);
		color: var(--ink-2);
		font-size: var(--text-sm);
	}
	.tiles {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr));
		gap: var(--space-3);
		margin-bottom: var(--space-5);
	}
	.chart {
		margin-top: var(--space-5);
	}
	.sub {
		display: block;
		color: var(--ink-2);
		font-size: var(--text-sm);
	}
	.gain {
		color: var(--gain);
	}
	.loss {
		color: var(--loss);
	}
</style>
