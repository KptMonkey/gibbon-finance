<script lang="ts">
	import LineChart from '../components/charts/LineChart.svelte';
	import Card from '../components/ui/Card.svelte';
	import DataTable from '../components/ui/DataTable.svelte';
	import EmptyState from '../components/ui/EmptyState.svelte';
	import ScopePicker from '../components/ui/ScopePicker.svelte';
	import SegmentedControl from '../components/ui/SegmentedControl.svelte';
	import StatTile from '../components/ui/StatTile.svelte';
	import { formatDate, formatPercent, formatSigned, tone } from '../format';
	import type { DashboardResponse, Performance } from '../generated/api-types';
	import { messages } from '../i18n/i18n.svelte';
	import { scopeChoices } from '../i18n/labels';
	import { DEPOT, scopeStates, type ScopeState } from '../scopes.svelte';

	let { data }: { data: DashboardResponse } = $props();
	const t = $derived(messages());
	const scopeOptions = $derived(scopeChoices(data.scopes, t));

	let picked = $state<string[]>([DEPOT]);
	const states = scopeStates(
		() => data,
		() => picked
	);
	const comparing = $derived(picked.length > 1);
	const single = $derived(states.list[0]);
	const scope = $derived(data.scopes.find((item) => item.id === single.id));

	// The figures of the one picked scope; not used while comparing.
	const performance = $derived(comparing ? null : (single.figures?.performance ?? null));
	const hasDividends = $derived(
		states.list.some((state) => state.figures?.performance?.with_dividends != null)
	);

	let chosen = $state<string>('with');
	// Without dividend data there is only one variant, whatever was chosen.
	const returns = $derived(
		performance === null
			? null
			: chosen === 'with' && performance.with_dividends !== null
				? performance.with_dividends
				: performance.without_dividends
	);

	const options = $derived([
		{ value: 'with', label: t.common.withDividends },
		{ value: 'without', label: t.common.without }
	]);

	const yearColumns = $derived([
		{ key: 'year', label: t.performance.year },
		{ key: 'mwr', label: t.performance.moneyWeighted, align: 'end' as const },
		{ key: 'twr', label: t.performance.timeWeighted, align: 'end' as const }
	]);
	const positionColumns = $derived([
		{ key: 'name', label: t.performance.position },
		{ key: 'xirr', label: t.performance.xirrPa, align: 'end' as const }
	]);

	// Comparing: every picked scope with returns, its colour fixed by the order of picking.
	const tones = ['series-1', 'series-2', 'series-3', 'series-4'] as const;
	const compared = $derived(
		states.list.flatMap((state, i) => {
			const figures = state.figures?.performance;
			return figures ? [{ state, figures, tone: tones[i] }] : [];
		})
	);
	function index(figures: Performance) {
		const paid = chosen === 'with' && figures.with_dividends !== null;
		return figures.twr_index.flatMap((point) => {
			const value = paid ? point.with_dividends : point.without_dividends;
			return value === null ? [] : [{ date: point.date, value }];
		});
	}
	// The longest line first: the chart's keyboard and pointer steps follow its dates.
	const lines = $derived(
		compared
			.map(({ state, figures, tone }) => ({
				id: state.id,
				label: state.label,
				tone,
				points: index(figures)
			}))
			.sort((a, b) => b.points.length - a.points.length)
	);
	const compareColumns = $derived([
		{ key: 'scope', label: t.performance.scope },
		{ key: 'xirr_with', label: t.performance.xirrWith, align: 'end' as const },
		{ key: 'xirr', label: t.performance.xirrWithout, align: 'end' as const },
		{ key: 'twr_with', label: t.performance.twrWith, align: 'end' as const },
		{ key: 'twr', label: t.performance.twrWithout, align: 'end' as const }
	]);
	function compareValue(figures: Performance, key: string): string | null {
		const variant = key.endsWith('_with') ? figures.with_dividends : figures.without_dividends;
		if (variant === null) return null;
		return key.startsWith('xirr') ? variant.xirr_pct : variant.twr_pa_pct;
	}
	const waiting = (state: ScopeState) => state.figures === null && state.error === null;
</script>

<Card title={t.performance.title}>
	{#snippet actions()}
		{#if hasDividends}
			<SegmentedControl ariaLabel={t.performance.dividendSwitch} {options} bind:value={chosen} />
		{/if}
	{/snippet}

	<ScopePicker scopes={scopeOptions} bind:selected={picked} multiple />
	{#each states.list as state (state.id)}
		{#if state.error !== null}
			<p class="note" role="alert">{t.scopes.loadFailed(state.label, state.error)}</p>
		{:else if waiting(state)}
			<p class="note" role="status">{t.scopes.loading(state.label)}</p>
		{/if}
		{#if state.id === 'no-stocks'}
			{@const count = data.scopes.find((s) => s.id === state.id)?.unclassified_count ?? 0}
			{#if count > 0}
				<p class="note">{t.scopes.unclassified(state.label, count)}</p>
			{/if}
		{/if}
	{/each}

	{#if comparing}
		{#if lines.some((line) => line.points.length >= 2)}
			<LineChart
				series={lines}
				currency={null}
				ariaLabel={t.performance.indexChart}
			/>
		{/if}
		<DataTable
			caption={t.performance.compareCaption}
			columns={compareColumns}
			rows={compared}
			rowKey={(row) => row.state.id}
		>
			{#snippet cell(row, column)}
				{#if column.key === 'scope'}
					{row.state.label}
					<small class="sub">
						{t.performance.range(formatDate(row.figures.start), formatDate(row.figures.as_of))}
					</small>
				{:else}
					{@const figure = compareValue(row.figures, column.key)}
					<span class={tone(figure)}>{formatPercent(figure, true)}</span>
				{/if}
			{/snippet}
		</DataTable>
		<p class="note">{t.performance.indexNote(chosen === 'with')}</p>
	{:else if single.figures === null}
		<!-- Loading or failed: said above. -->
	{:else if performance === null || returns === null}
		<EmptyState title={t.performance.emptyTitle}>
			{scope?.kind === 'depot' ? t.performance.emptyBody : t.performance.emptyBodyScope}
		</EmptyState>
	{:else}
		<p class="note">
			{t.performance.since(formatDate(performance.start), formatDate(performance.as_of))}
		</p>

		<div class="tiles">
			<StatTile label={t.performance.xirrTile}>
				{#snippet value()}
					<span class={tone(returns.xirr_pct)}>{formatPercent(returns.xirr_pct, true)}</span>
				{/snippet}
				{#if returns.xirr_pct === null}
					{t.performance.xirrUnknown}
				{:else}
					{t.performance.xirrHint}
				{/if}
			</StatTile>

			<StatTile
				label={returns.twr_pa_pct === null ? t.performance.twrTile : t.performance.twrTilePa}
			>
				{#snippet value()}
					{@const figure = returns.twr_pa_pct ?? returns.twr_pct}
					<span class={tone(figure)}>{formatPercent(figure, true)}</span>
				{/snippet}
				{#if returns.twr_pct === null}
					{t.performance.twrUnknown}
				{:else if returns.twr_pa_pct === null}
					{t.performance.twrNotPa(formatDate(performance.start))}
				{:else}
					{t.performance.twrSince(
						formatPercent(returns.twr_pct, true),
						formatDate(performance.start)
					)}
				{/if}
			</StatTile>

			<StatTile label={t.performance.effect}>
				{#snippet value()}
					{@const effect = performance.dividend_effect_xirr_pp ?? performance.dividend_effect_twr_pp}
					{#if effect === null}
						–
					{:else}
						<span class={tone(effect)}>{t.common.pp(formatSigned(effect))}</span>
					{/if}
				{/snippet}
				{#if !hasDividends}
					{t.performance.effectNoData}
				{:else if performance.dividend_effect_xirr_pp === null && performance.dividend_effect_twr_pp !== null}
					{t.performance.effectTwr}
				{:else if performance.dividend_effect_twr_pp === null}
					{t.performance.effectXirr}
				{:else}
					{t.performance.effectBoth(formatSigned(performance.dividend_effect_twr_pp))}
				{/if}
			</StatTile>
		</div>

		<h3>{t.performance.perYear}</h3>
		{#if returns.per_year.length === 0}
			<EmptyState title={t.performance.noYear} />
		{:else}
			<DataTable
				caption={t.performance.yearCaption}
				columns={yearColumns}
				rows={returns.per_year}
				rowKey={(row) => String(row.year)}
			>
				{#snippet cell(row, column)}
					{#if column.key === 'year'}
						{row.year}
						{#if row.start === null || row.end === null}
							<small class="sub">{t.performance.noYearEnd}</small>
						{:else if row.partial}
							<small class="sub">{t.performance.to(formatDate(row.end))}</small>
						{/if}
					{:else if column.key === 'mwr'}
						<span class={tone(row.mwr_pct)}>{formatPercent(row.mwr_pct, true)}</span>
					{:else}
						<span class={tone(row.twr_pct)}>{formatPercent(row.twr_pct, true)}</span>
					{/if}
				{/snippet}
			</DataTable>
		{/if}

		<h3>{t.performance.perPosition}</h3>
		{#if returns.per_position.length === 0}
			<EmptyState title={t.performance.noHoldings} />
		{:else}
			<DataTable
				caption={t.performance.positionCaption}
				columns={positionColumns}
				rows={returns.per_position}
				rowKey={(row) => row.isin}
			>
				{#snippet cell(row, column)}
					{#if column.key === 'name'}
						{row.name}
					{:else}
						<span class={tone(row.xirr_pct)}>{formatPercent(row.xirr_pct, true)}</span>
					{/if}
				{/snippet}
			</DataTable>
			<p class="note">{t.performance.positionNote}</p>
		{/if}

		<p class="note">
			{t.performance.periods(performance.periods, performance.longest_period_days)}
		</p>
		{#if hasDividends && performance.dividends_missing_isins > 0}
			<p class="note">{t.performance.missingDividends(performance.dividends_missing_isins)}</p>
		{/if}
		{#if single.id === DEPOT && (data.dividends?.not_converted_count ?? 0) > 0}
			<p class="note">{t.dividends.notConverted(data.dividends?.not_converted_count ?? 0)}</p>
		{/if}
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
	h3 {
		margin: var(--space-5) 0 var(--space-2);
		font-size: var(--text-sm);
		font-weight: var(--weight-bold);
		color: var(--ink-2);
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
