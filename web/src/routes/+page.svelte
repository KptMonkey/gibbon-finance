<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import Banner from '../lib/components/ui/Banner.svelte';
	import EmptyState from '../lib/components/ui/EmptyState.svelte';
	import Tabs from '../lib/components/ui/Tabs.svelte';
	import { ApiFailure, getDashboard } from '../lib/api';
	import { cards, tabs, type CardDef, type TabId } from '../lib/cards/registry';
	import type { ApiError, DashboardResponse } from '../lib/generated/api-types';
	import { messages } from '../lib/i18n/i18n.svelte';

	const t = $derived(messages());
	const tabList = $derived(tabs.map((id) => ({ id, label: t.tabs[id] })));

	type UiState =
		| { status: 'loading' }
		| { status: 'empty' }
		| { status: 'ready'; data: DashboardResponse }
		| { status: 'error'; error: ApiError };

	let uiState = $state<UiState>({ status: 'loading' });

	// The tab lives in `?tab=`, so a reload keeps it. An unknown value shows the first tab.
	const tab: TabId = $derived(
		tabs.find((id) => id === page.url.searchParams.get('tab')) ?? tabs[0]
	);
	const topCards = cards.filter((card) => card.tab === 'top');
	// A tab is mounted on its first visit and only hidden after that, so its cards keep their
	// switches.
	let visited = $state<TabId[]>([]);
	$effect(() => {
		if (!visited.includes(tab)) visited.push(tab);
	});

	// Replaced, not pushed: Back leaves the dashboard instead of walking through the tabs.
	function showTab(id: TabId) {
		goto(`?tab=${id}`, { replace: true, reset: false });
	}

	onMount(async () => {
		try {
			const data = await getDashboard();
			uiState = data.empty ? { status: 'empty' } : { status: 'ready', data };
		} catch (error) {
			const fallback: ApiError = { kind: 'data_error', message: String(error), checks: [] };
			uiState = {
				status: 'error',
				error: error instanceof ApiFailure ? error.error : fallback
			};
		}
	});
</script>

<svelte:head><title>{t.dashboard.pageTitle}</title></svelte:head>

<main>
	{#if uiState.status === 'loading'}
		<p role="status" class="status">{t.dashboard.loading}</p>
	{:else if uiState.status === 'error'}
		<Banner tone="critical" title={t.dashboard.loadFailed}>
			{uiState.error.message}
		</Banner>
	{:else if uiState.status === 'empty'}
		<EmptyState title={t.dashboard.emptyTitle}>
			{t.dashboard.emptyBefore} <code>just import</code>{t.dashboard.emptyAfter}
		</EmptyState>
	{:else}
		{@const data = uiState.data}
		{@const health = data.health}
		{@const problems = health.sells_mismatched + health.sells_uncovered + health.positions_mismatched}
		<div class="banners">
			{#if data.strategies_error !== null}
				<Banner tone="warn" title={t.dashboard.strategiesProblem}>
					{data.strategies_error}. <a href="/config">{t.dashboard.openEditor}</a>.
				</Banner>
			{/if}
			{#if health.verdict === 'failed'}
				<Banner tone="critical" title={t.dashboard.ledgerProblems(problems)}>
					{t.dashboard.ledgerDetailBefore(
						health.sells_mismatched,
						health.sells_uncovered,
						health.positions_mismatched
					)}
					<code>just reconcile-verbose</code>{t.dashboard.ledgerDetailAfter}
				</Banner>
			{/if}
			{#if data.summary && data.summary.statements_skipped > 0}
				<Banner tone="warn" title={t.dashboard.skippedTitle(data.summary.statements_skipped)}>
					{t.dashboard.skippedBody}
				</Banner>
			{/if}
		</div>

		{@render grid(topCards, data)}

		<div class="tabbar">
			<Tabs
				tabs={tabList}
				value={tab}
				ariaLabel={t.dashboard.views}
				panelId="view"
				onchange={showTab}
			/>
		</div>
		<div id="view" role="tabpanel" aria-labelledby="view-{tab}">
			{#each tabs as id (id)}
				{#if id === tab || visited.includes(id)}
					{@render grid(cards.filter((card) => card.tab === id), data, id !== tab)}
				{/if}
			{/each}
		</div>
	{/if}
</main>

{#snippet grid(shown: CardDef[], data: DashboardResponse, hidden = false)}
	<div class="grid" {hidden}>
		{#each shown as card (card.id)}
			{@const Card = card.component}
			<section class="cell {card.span}" aria-label={t.cards[card.id]}>
				<Card {data} />
			</section>
		{/each}
	</div>
{/snippet}

<style>
	main {
		max-width: var(--page-max);
		margin: 0 auto;
		padding: var(--space-5) var(--space-4) var(--space-8);
	}
	.status {
		color: var(--ink-2);
	}
	code {
		font-size: var(--text-sm);
	}
	.banners {
		display: grid;
		gap: var(--space-3);
		margin-bottom: var(--space-5);
	}
	.banners:empty {
		display: none;
	}
	.grid {
		display: grid;
		grid-template-columns: minmax(0, 1fr);
		gap: var(--space-6) var(--space-5);
	}
	/* `display: grid` would win over the `hidden` attribute. */
	.grid[hidden] {
		display: none;
	}
	.cell {
		min-width: 0;
	}
	.tabbar {
		margin: var(--space-6) 0 var(--space-5);
	}
	@media (min-width: 1024px) {
		.grid {
			grid-template-columns: repeat(12, minmax(0, 1fr));
			/* The side card fills the gap next to the hero, whatever the registry order. */
			grid-auto-flow: dense;
		}
		.main {
			grid-column: span 8;
		}
		.side {
			grid-column: span 4;
		}
		.full {
			grid-column: span 12;
		}
	}
</style>
