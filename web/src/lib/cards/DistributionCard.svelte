<script lang="ts">
	import BarsPie from '../components/charts/BarsPie.svelte';
	import Card from '../components/ui/Card.svelte';
	import EmptyState from '../components/ui/EmptyState.svelte';
	import SegmentedControl from '../components/ui/SegmentedControl.svelte';
	import { formatAmount, formatPercent } from '../format';
	import type { DashboardResponse } from '../generated/api-types';
	import { messages } from '../i18n/i18n.svelte';
	import { sliceLabel } from '../i18n/labels';

	let { data }: { data: DashboardResponse } = $props();
	const t = $derived(messages());

	type View = 'position' | 'strategy' | 'sector' | 'region' | 'asset_class' | 'currency';
	const views: View[] = ['position', 'strategy', 'sector', 'region', 'asset_class', 'currency'];

	// A view is offered only when it says something: a split that is all "Unclassified" does not.
	// Without a securities map only Position is left, and the control disappears.
	const options = $derived(
		views
			.filter(
				(view) =>
					view === 'position' ||
					data.distribution[view].some((row) => row.kind !== 'unclassified')
			)
			.map((value) => ({ value, label: t.distribution.views[value] }))
	);

	const shapes = $derived([
		{ value: 'bars', label: t.distribution.bars },
		{ value: 'pie', label: t.distribution.pie }
	]);
	const SHAPE_KEY = 'gibbon-finance-distribution-shape';
	function savedShape(): string {
		try {
			return localStorage.getItem(SHAPE_KEY) === 'pie' ? 'pie' : 'bars';
		} catch {
			return 'bars';
		}
	}
	let shape = $state<string>(savedShape());
	function remember(value: string) {
		try {
			localStorage.setItem(SHAPE_KEY, value);
		} catch {
			// Private window or blocked storage: the choice still applies to this page.
		}
	}

	let chosen = $state<string>('position');
	const view = $derived(
		(options.some((option) => option.value === chosen) ? chosen : 'position') as View
	);

	// The bar is as long as the share is of the whole, so 40 % reads as less than half. The pie
	// shows the same rows.
	const rows = $derived(
		data.distribution[view].map((row) => ({
			label: sliceLabel(row, t),
			kind: row.kind,
			value: formatAmount(row.value, 'EUR'),
			share: formatPercent(row.weight_pct),
			widthPct: Number(row.weight_pct)
		}))
	);
</script>

<Card title={t.distribution.titles[view]}>
	{#snippet actions()}
		<SegmentedControl
			ariaLabel={t.distribution.shape}
			options={shapes}
			bind:value={shape}
			onchange={remember}
		/>
	{/snippet}

	{#if options.length > 1}
		<div class="views">
			<SegmentedControl ariaLabel={t.distribution.by} {options} bind:value={chosen} />
		</div>
	{/if}
	{#if rows.length === 0}
		<EmptyState title={t.distribution.empty} />
	{:else}
		<BarsPie {rows} shape={shape === 'pie' ? 'pie' : 'bars'} />
	{/if}
</Card>

<style>
	.views {
		margin-bottom: var(--space-4);
	}
</style>
