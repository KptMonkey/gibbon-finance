<script lang="ts">
	import PieChart from '../components/charts/PieChart.svelte';
	import Banner from '../components/ui/Banner.svelte';
	import Card from '../components/ui/Card.svelte';
	import DataTable from '../components/ui/DataTable.svelte';
	import EmptyState from '../components/ui/EmptyState.svelte';
	import SegmentedControl from '../components/ui/SegmentedControl.svelte';
	import { ApiFailure, getPlan } from '../api';
	import {
		direction,
		formatAmount,
		formatDate,
		formatPercent,
		formatQuantity,
		formatSigned
	} from '../format';
	import type { DashboardResponse, MemberStatus, PlanResponse } from '../generated/api-types';
	import { messages } from '../i18n/i18n.svelte';
	import { sliceLabel } from '../i18n/labels';

	let { data }: { data: DashboardResponse } = $props();
	const t = $derived(messages());

	let picked = $state('');
	// A stale or empty choice falls back to the first strategy.
	const strategy = $derived(
		data.strategies.find((item) => item.id === picked) ?? data.strategies[0] ?? null
	);

	let mode = $state<string>('buy');
	let target = $state<'band' | 'exact'>('band');
	let amount = $state('');
	const typed = $derived(amount.trim().replace(',', '.'));
	const valid = $derived(typed === '' || /^\d{1,12}(\.\d{1,2})?$/.test(typed));

	const modes = $derived([
		{ value: 'buy', label: t.strategy.buyOnly },
		{ value: 'sell', label: t.strategy.buySell }
	]);

	// The plan of the current choices. It is shown only while it still matches them.
	let answer = $state<{ key: string; plan: PlanResponse | null; error: string | null } | null>(null);
	const key = $derived([strategy?.id, mode, typed, target].join('|'));
	const wanted = $derived(strategy !== null && strategy.unavailable === null && valid);

	$effect(() => {
		if (!wanted || strategy === null) return;
		const request = key;
		// An answer that arrives after the choices changed must not replace a newer one.
		let stale = false;
		const args = [strategy.id, mode as 'buy' | 'sell', typed, target] as const;
		// Wait for the typing to pause.
		const timer = setTimeout(() => {
			getPlan(...args).then(
				(plan) => {
					if (!stale) answer = { key: request, plan, error: null };
				},
				(error) => {
					if (stale) return;
					const text = error instanceof ApiFailure ? error.error.message : String(error);
					answer = { key: request, plan: null, error: text };
				}
			);
		}, 300);
		return () => {
			stale = true;
			clearTimeout(timer);
		};
	});

	const plan = $derived(wanted && answer?.key === key ? answer.plan : null);
	const planError = $derived(wanted && answer?.key === key ? answer.error : null);

	// The member furthest outside its band, to name in the warning.
	const worst = $derived(
		(strategy?.members ?? [])
			.filter((member) => member.outside_band)
			.toSorted(
				(a, b) => Math.abs(Number(b.deviation_pp)) - Math.abs(Number(a.deviation_pp))
			)[0] ?? null
	);
	const band = $derived(strategy === null ? '' : formatQuantity(strategy.band_pp));

	const columns = $derived([
		{ key: 'name', label: t.strategy.etf },
		{ key: 'value', label: t.strategy.value, align: 'end' as const },
		{ key: 'target', label: t.strategy.target, align: 'end' as const },
		{ key: 'actual', label: t.strategy.actual, align: 'end' as const },
		{ key: 'deviation', label: t.strategy.offTarget, align: 'end' as const },
		{ key: 'trade', label: t.strategy.trade, align: 'end' as const },
		{ key: 'after', label: t.strategy.after, align: 'end' as const },
		...(mode === 'sell'
			? [{ key: 'gain', label: t.strategy.realisedGain, align: 'end' as const }]
			: [])
	]);

	const exposures = $derived(
		strategy === null
			? []
			: [
					{
						kind: 'country',
						title: t.strategy.countries,
						missing: t.strategy.noCountries,
						chart: t.strategy.countriesOf(strategy.name),
						view: strategy.countries
					},
					{
						kind: 'sector',
						title: t.strategy.sectors,
						missing: t.strategy.noSectors,
						chart: t.strategy.sectorsOf(strategy.name),
						view: strategy.sectors
					}
				]
	);

	function trade(member: MemberStatus) {
		return plan?.trades.find((item) => item.isin === member.isin) ?? null;
	}
</script>

<Card title={t.strategy.title}>
	{#if strategy === null}
		<EmptyState title={t.strategy.emptyTitle}>
			{t.strategy.emptyBefore} <a href="/config">{t.strategy.configPage}</a>.
		</EmptyState>
	{:else}
		{#if data.strategies.length > 1}
			<div class="picker">
				<SegmentedControl
					ariaLabel={t.strategy.title}
					options={data.strategies.map((item) => ({ value: item.id, label: item.name }))}
					value={strategy.id}
					onchange={(value) => (picked = value)}
				/>
			</div>
		{/if}

		<div class="status">
			{#if strategy.unavailable !== null}
				<Banner tone="warn" title={t.strategy.noCheck}>
					{t.strategy.reasons[strategy.unavailable]}
				</Banner>
			{:else if strategy.needs_rebalancing && worst !== null}
				<Banner tone="warn" title={t.strategy.outsideTitle(band)}>
					{t.strategy.furthest(worst.name, formatSigned(worst.deviation_pp ?? '0'))}
				</Banner>
			{:else}
				<Banner tone="info" title={t.strategy.insideTitle(band)}>{t.strategy.nothingToDo}</Banner>
			{/if}
		</div>

		{#if strategy.unavailable === null}
			<div class="controls">
				<SegmentedControl ariaLabel={t.strategy.how} options={modes} bind:value={mode} />
				<label>
					<span>
						{mode === 'buy' ? t.strategy.amountBuy : t.strategy.amountSell}
					</span>
					<input type="text" inputmode="decimal" bind:value={amount} aria-invalid={!valid} />
				</label>
			</div>
			{#if !valid}
				<p class="note" role="alert">{t.strategy.badAmount}</p>
			{/if}

			{#if mode === 'buy' && typed === ''}
				<div class="tiles">
					<button type="button" aria-pressed={target === 'band'} onclick={() => (target = 'band')}>
						<span>{t.strategy.backInside(band)}</span>
						<strong>{formatAmount(strategy.to_band, 'EUR')}</strong>
					</button>
					<button type="button" aria-pressed={target === 'exact'} onclick={() => (target = 'exact')}>
						<span>{t.strategy.exact}</span>
						<strong>{formatAmount(strategy.exact, 'EUR')}</strong>
					</button>
				</div>
			{/if}
		{/if}

		<DataTable
			caption={t.strategy.caption(strategy.name)}
			{columns}
			rows={strategy.members}
			rowKey={(row) => row.isin}
		>
			{#snippet cell(row, column)}
				{#if column.key === 'name'}
					{row.name}
				{:else if column.key === 'value'}
					{formatAmount(row.value, 'EUR')}
				{:else if column.key === 'target'}
					{formatQuantity(row.target_pct)} %
				{:else if column.key === 'actual'}
					{formatPercent(row.actual_pct)}
				{:else if column.key === 'deviation'}
					{#if row.deviation_pp === null}
						–
					{:else}
						<span class:outside={row.outside_band}>
							<span aria-hidden="true">
								{row.outside_band ? '⚠' : ''}
								{direction(row.deviation_pp) === 'gain'
									? '▲'
									: direction(row.deviation_pp) === 'loss'
										? '▼'
										: ''}
							</span>
							{t.strategy.points(formatSigned(row.deviation_pp))}
							{#if row.outside_band}<span class="sr-only">{t.strategy.outsideBand}</span>{/if}
						</span>
					{/if}
				{:else}
					{@const item = trade(row)}
					{#if item === null}
						–
					{:else if column.key === 'trade'}
						{#if item.side === 'hold'}
							–
						{:else}
							{item.side === 'buy'
								? t.strategy.buy(formatAmount(item.amount, 'EUR'))
								: t.strategy.sell(formatAmount(item.amount, 'EUR'))}
						{/if}
					{:else if column.key === 'after'}
						{formatPercent(item.after_pct)}
					{:else if item.side !== 'sell'}
						–
					{:else if item.realised_gain === null}
						{t.strategy.unknown}
					{:else}
						<span class={direction(item.realised_gain)}>
							{formatSigned(item.realised_gain, 'EUR')}
						</span>
					{/if}
				{/if}
			{/snippet}
		</DataTable>

		{#if strategy.unavailable === null}
			<p class="note" role="status">
				{#if planError !== null}
					{t.strategy.planFailed(planError)}
				{:else if plan === null}
					{valid ? t.strategy.calculating : ''}
				{:else if mode === 'buy'}
					{t.strategy.invests(formatAmount(plan.amount, 'EUR'))}
				{:else}
					{t.strategy.buysSells(
						formatAmount(plan.cash_in, 'EUR'),
						formatAmount(plan.cash_out, 'EUR')
					)}
				{/if}
			</p>
			<p class="note">
				{#if mode === 'sell'}
					{t.strategy.beforeFeesTax}
				{:else}
					{t.strategy.beforeFees}
				{/if}
				{#if strategy.valued_from !== null}
					{t.strategy.valuedFrom(formatDate(strategy.valued_from))}
				{/if}
			</p>
		{/if}
		<p class="note">
			{t.strategy.inHoldings(
				formatAmount(strategy.market_value, 'EUR'),
				formatPercent(strategy.weight_pct)
			)}
			<a href="/config">{t.strategy.configPage}</a>.
		</p>

		<h3>{t.strategy.where}</h3>
		{#if data.exposure_error !== null}
			<Banner tone="warn" title={t.strategy.exposureProblem}>{data.exposure_error}</Banner>
		{/if}
		<div class="exposures">
			{#each exposures as item (item.kind)}
				<section aria-label={item.title}>
					<h4>{item.title}</h4>
					{#if item.view.oldest_as_of === null}
						<p class="note">
							{item.missing}
							<a href="/config?tab=exposure">{t.strategy.configPage}</a>.
						</p>
					{:else}
						<PieChart
							rows={item.view.slices.map((row) => ({
								...row,
								label: sliceLabel(row, t, { sector: item.kind === 'sector' })
							}))}
							ariaLabel={item.chart}
						/>
						<p class="note">
							{t.strategy.asOf(formatDate(item.view.oldest_as_of))}
							<a href="/config?tab=exposure">{t.strategy.enteredInConfig}</a>.
							{#if item.view.missing_count > 0}
								{t.strategy.withoutData(item.view.missing_count)}
							{/if}
						</p>
					{/if}
				</section>
			{/each}
		</div>
	{/if}
</Card>

<style>
	h3 {
		margin: var(--space-6) 0 var(--space-3);
		font-size: var(--text-sm);
		font-weight: var(--weight-bold);
		color: var(--ink-2);
	}
	h4 {
		margin: 0 0 var(--space-3);
		font-size: var(--text-sm);
		font-weight: var(--weight-medium);
		color: var(--ink-3);
	}
	.exposures {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(100%, 22rem), 1fr));
		gap: var(--space-6);
	}
	.exposures section {
		min-width: 0;
	}
	.picker,
	.status {
		margin-bottom: var(--space-4);
	}
	.controls {
		display: flex;
		flex-wrap: wrap;
		align-items: flex-end;
		gap: var(--space-3) var(--space-5);
		margin-bottom: var(--space-4);
	}
	label span {
		display: block;
		font-size: var(--text-sm);
		color: var(--ink-2);
	}
	input {
		min-height: var(--touch-min);
		max-width: 100%;
		padding: var(--space-2) var(--space-3);
		border: var(--hairline) solid var(--line-strong);
		border-radius: var(--radius-sm);
		background: var(--surface-1);
		font: inherit;
		color: var(--ink);
	}
	input[aria-invalid='true'] {
		border-color: var(--critical);
	}
	.tiles {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr));
		gap: var(--space-3);
		margin-bottom: var(--space-4);
	}
	.tiles button {
		display: grid;
		gap: var(--space-1);
		padding: var(--space-4);
		border: var(--hairline) solid var(--line);
		border-radius: var(--radius-md);
		background: var(--surface-1);
		font: inherit;
		text-align: start;
		color: var(--ink);
		cursor: pointer;
	}
	.tiles button[aria-pressed='true'] {
		border-color: var(--accent-line);
		background: var(--accent-soft);
	}
	.tiles span {
		font-size: var(--text-sm);
		color: var(--ink-2);
	}
	.tiles strong {
		font-size: var(--text-xl);
		font-variant-numeric: tabular-nums;
		overflow-wrap: anywhere;
	}
	.note {
		margin: var(--space-2) 0 0;
		color: var(--ink-2);
		font-size: var(--text-sm);
	}
	.outside {
		font-weight: var(--weight-bold);
	}
	.gain {
		color: var(--gain);
	}
	.loss {
		color: var(--loss);
	}
</style>
