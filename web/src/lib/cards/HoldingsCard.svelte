<script lang="ts">
	import Card from '../components/ui/Card.svelte';
	import DataTable from '../components/ui/DataTable.svelte';
	import Delta from '../components/ui/Delta.svelte';
	import EmptyState from '../components/ui/EmptyState.svelte';
	import { formatAmount, formatDate, formatPercent, formatQuantity } from '../format';
	import type { DashboardResponse, HoldingRow, StrategyOverview } from '../generated/api-types';
	import { messages } from '../i18n/i18n.svelte';

	let { data }: { data: DashboardResponse } = $props();
	const t = $derived(messages());

	// A strategy is one group row, followed by its members when open; other positions follow.
	type Row =
		| { kind: 'group'; strategy: StrategyOverview; members: number }
		| { kind: 'position'; holding: HoldingRow; member: boolean };

	let open = $state<Record<string, boolean>>({});

	const rows = $derived.by((): Row[] => {
		const grouped = data.strategies.flatMap((strategy): Row[] => {
			const members = data.holdings.filter((row) => row.strategy_id === strategy.id);
			return [
				{ kind: 'group', strategy, members: members.length },
				...(open[strategy.id]
					? members.map((holding): Row => ({ kind: 'position', holding, member: true }))
					: [])
			];
		});
		const rest = data.holdings.filter(
			(row) => !data.strategies.some((strategy) => strategy.id === row.strategy_id)
		);
		return [
			...grouped,
			...rest.map((holding): Row => ({ kind: 'position', holding, member: false }))
		];
	});

	// With a market price the statement value is shown next to it, so a wrong ticker stands out.
	const hasPrices = $derived(data.holdings.some((row) => row.value_source === 'price'));
	const columns = $derived([
		{ key: 'name', label: t.holdings.position },
		{ key: 'qty', label: t.holdings.quantity, align: 'end' as const },
		{ key: 'value', label: t.holdings.value, align: 'end' as const },
		...(hasPrices
			? [{ key: 'statement', label: t.holdings.onStatement, align: 'end' as const }]
			: []),
		{ key: 'cost', label: t.holdings.cost, align: 'end' as const },
		{ key: 'gain', label: t.holdings.gain, align: 'end' as const },
		{ key: 'weight', label: t.holdings.weight, align: 'end' as const }
	]);
</script>

<Card title={t.holdings.title}>
	{#if data.holdings.length === 0}
		<EmptyState title={t.holdings.empty} />
	{:else}
		<DataTable
			caption={hasPrices ? t.holdings.captionPriced : t.holdings.captionStatement}
			{columns}
			{rows}
			rowKey={(row) => (row.kind === 'group' ? `group:${row.strategy.id}` : row.holding.isin)}
		>
			{#snippet cell(row, column)}
				{@const figures = row.kind === 'group' ? row.strategy : row.holding}
				{#if column.key === 'name'}
					{#if row.kind === 'group'}
						<button
							type="button"
							class="group"
							aria-expanded={open[row.strategy.id] ?? false}
							onclick={() => (open[row.strategy.id] = !open[row.strategy.id])}
						>
							<span aria-hidden="true">{open[row.strategy.id] ? '▾' : '▸'}</span>
							{row.strategy.name}
							<small>{t.holdings.etfs(row.members)}</small>
						</button>
					{:else}
						<span class:member={row.member}>{row.holding.name}</span>
					{/if}
				{:else if column.key === 'qty'}
					{row.kind === 'group' ? '–' : formatQuantity(row.holding.qty)}
				{:else if column.key === 'value'}
					{formatAmount(figures.market_value, 'EUR')}
					{#if row.kind === 'position' && hasPrices && row.holding.value_source && row.holding.value_date}
						<small class="source">
							{row.holding.value_source === 'price'
								? t.holdings.priceFrom(formatDate(row.holding.value_date))
								: t.holdings.statementFrom(formatDate(row.holding.value_date))}
						</small>
					{/if}
				{:else if column.key === 'statement'}
					{row.kind === 'group' ? '–' : formatAmount(row.holding.statement_value, 'EUR')}
				{:else if column.key === 'cost'}
					{formatAmount(figures.cost, 'EUR')}
				{:else if column.key === 'gain'}
					{#if figures.gain === null}
						–
					{:else}
						<Delta amount={figures.gain} percent={figures.gain_pct} />
					{/if}
				{:else}
					{formatPercent(figures.weight_pct)}
				{/if}
			{/snippet}
		</DataTable>
	{/if}
</Card>

<style>
	.group {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
		min-height: var(--touch-min);
		padding: 0;
		border: 0;
		background: none;
		font: inherit;
		font-weight: var(--weight-bold);
		color: var(--ink);
		cursor: pointer;
	}
	.group small {
		font-weight: var(--weight-regular);
		color: var(--ink-2);
	}
	.member {
		padding-inline-start: var(--space-5);
	}
	.source {
		display: block;
		color: var(--ink-2);
		font-size: var(--text-sm);
	}
</style>
