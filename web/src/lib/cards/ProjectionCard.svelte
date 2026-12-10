<script lang="ts">
	import LineChart from '../components/charts/LineChart.svelte';
	import Card from '../components/ui/Card.svelte';
	import DataTable from '../components/ui/DataTable.svelte';
	import EmptyState from '../components/ui/EmptyState.svelte';
	import ScopePicker from '../components/ui/ScopePicker.svelte';
	import SegmentedControl from '../components/ui/SegmentedControl.svelte';
	import StatTile from '../components/ui/StatTile.svelte';
	import { direction, formatAmount, formatDate, formatPercent } from '../format';
	import type { DashboardResponse, ProjectionScenario } from '../generated/api-types';
	import { messages } from '../i18n/i18n.svelte';
	import { scopeChoices } from '../i18n/labels';
	import { DEPOT, scopeStates } from '../scopes.svelte';

	let { data }: { data: DashboardResponse } = $props();
	const t = $derived(messages());
	const scopeOptions = $derived(scopeChoices(data.scopes, t));

	let picked = $state<string[]>([DEPOT]);
	const states = scopeStates(
		() => data,
		() => picked
	);
	const scope = $derived(states.list[0]);

	const projection = $derived(scope.figures?.projection ?? null);
	const scenarios = $derived(projection?.scenarios ?? []);
	const pessimistic = $derived(scenarios.find((s) => s.name === 'pessimistic') ?? null);
	const base = $derived(scenarios.find((s) => s.name === 'base') ?? null);
	const optimistic = $derived(scenarios.find((s) => s.name === 'optimistic') ?? null);

	let view = $state('nominal');
	// The switch exists only with an inflation rate; without one the view is nominal.
	const real = $derived(view === 'real' && projection?.inflation_pct != null);
	const viewOptions = $derived([
		{ value: 'nominal', label: t.projection.nominal },
		{ value: 'real', label: t.projection.real }
	]);

	function line(scenario: ProjectionScenario) {
		return scenario.points.map((p) => ({
			date: p.date,
			value: (real ? p.real_value : p.value) ?? p.value
		}));
	}

	// The three cases as table rows, in the chosen view.
	const rows = $derived(
		scenarios.map((s) => ({
			key: s.name,
			name: t.projection.names[s.name],
			reach: real ? s.reach_date_real : s.reach_date,
			atTarget: real ? s.value_at_target_real : s.value_at_target,
			onTime: real ? s.on_time_real : s.on_time
		}))
	);
	const withTargetDate = $derived(
		projection !== null && projection.target_date !== null && !projection.target_date_passed
	);
	const columns = $derived([
		{ key: 'name', label: t.projection.caseColumn },
		{ key: 'reach', label: t.projection.reachColumn },
		...(withTargetDate && projection?.target_date
			? [
					{
						key: 'target',
						label: t.projection.valueOn(formatDate(projection.target_date)),
						align: 'end' as const
					}
				]
			: [])
	]);
</script>

<Card title={t.projection.title}>
	{#snippet actions()}
		{#if projection?.inflation_pct != null && projection.unavailable === null}
			<SegmentedControl
				ariaLabel={t.projection.viewSwitch}
				options={viewOptions}
				bind:value={view}
			/>
		{/if}
	{/snippet}

	{#if data.projection !== null}
		<ScopePicker scopes={scopeOptions} bind:selected={picked} />
	{/if}

	{#if scope.error !== null}
		<p class="note" role="alert">{t.scopes.loadFailed(scope.label, scope.error)}</p>
	{:else if scope.figures === null}
		<p class="note" role="status">{t.scopes.loading(scope.label)}</p>
	{:else if data.goal_error !== null}
		<EmptyState title={t.projection.unusableTitle}>
			{t.projection.unusableBody}
		</EmptyState>
	{:else if projection === null}
		<EmptyState title={t.projection.emptyTitle}>
			{t.projection.setBefore}
			<a href="/config?tab=goal">{t.goal.configLink}</a>{t.projection.setAfter}
		</EmptyState>
	{:else if projection.unavailable !== null}
		<EmptyState title={t.projection.emptyTitle}>
			{t.projection.reasons[projection.unavailable]}
		</EmptyState>
	{:else if pessimistic !== null && base !== null && optimistic !== null}
		<div class="tiles">
			<StatTile label={t.projection.pessimisticPa}>
				{#snippet value()}{formatPercent(pessimistic.rate_pct, true)}{/snippet}
				{#if pessimistic.held_at_base}
					{t.projection.weakerHeld(projection.lower_years.join(', '))}
				{:else}
					{t.projection.weaker(projection.lower_years.join(', '))}
				{/if}
			</StatTile>
			<StatTile label={t.projection.basePa}>
				{#snippet value()}{formatPercent(base.rate_pct, true)}{/snippet}
				{#if projection.rate_source === 'typed'}
					{t.projection.typedRate}
				{:else}
					{t.projection.fullYears(projection.years_used.length)}
				{/if}
			</StatTile>
			<StatTile label={t.projection.optimisticPa}>
				{#snippet value()}{formatPercent(optimistic.rate_pct, true)}{/snippet}
				{#if optimistic.held_at_base}
					{t.projection.strongerHeld(projection.upper_years.join(', '))}
				{:else}
					{t.projection.stronger(projection.upper_years.join(', '))}
				{/if}
			</StatTile>
		</div>

		<LineChart
			series={[
				{ id: 'base', label: t.projection.baseCase, tone: 'accent', points: line(base) }
			]}
			band={{
				label: t.projection.band,
				lower: line(pessimistic),
				upper: line(optimistic)
			}}
			reference={{ label: t.goal.title, value: projection.target }}
			ariaLabel={real ? t.projection.chartReal : t.projection.chart}
		/>

		<DataTable
			caption={t.projection.reachCaption}
			{columns}
			{rows}
			rowKey={(row) => row.key}
		>
			{#snippet cell(row, column)}
				{#if column.key === 'name'}
					{row.name}
				{:else if column.key === 'reach'}
					{row.reach === null ? t.projection.notWithin : formatDate(row.reach)}
				{:else if row.atTarget === null}
					–
				{:else}
					{formatAmount(row.atTarget, 'EUR')}
					{#if row.onTime !== null}
						<small class="sub">{row.onTime ? t.projection.inTime : t.projection.late}</small>
					{/if}
				{/if}
			{/snippet}
		</DataTable>

		{#if projection.target_date_passed}
			<p class="note">{t.goal.datePassed}</p>
		{/if}
		<p class="note">
			{t.projection.disclaimer}
			{#if real}
				{t.projection.inflation(formatPercent(projection.inflation_pct))}
			{/if}
		</p>
		<p class="note">
			{#if projection.monthly !== null && direction(projection.monthly) !== 'zero'}
				{t.projection.monthly(formatAmount(projection.monthly, 'EUR'))}
			{:else}
				{t.projection.noMonthly}
			{/if}
			{t.projection.valueOf(
				formatDate(projection.as_of),
				formatAmount(projection.start_value, 'EUR')
			)}
		</p>
		<p class="note">{t.projection.rates}</p>
		{#if scope.response !== null}
			<p class="note">
				{t.projection.scopeOnly(scope.label, formatPercent(scope.response.share_pct))}
			</p>
		{/if}
	{/if}
</Card>

<style>
	.tiles {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr));
		gap: var(--space-3);
		margin-bottom: var(--space-5);
	}
	.note {
		margin: var(--space-1) 0;
		color: var(--ink-2);
		font-size: var(--text-sm);
	}
	.sub {
		display: block;
		color: var(--ink-2);
		font-size: var(--text-sm);
	}
</style>
