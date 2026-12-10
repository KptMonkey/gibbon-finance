<script lang="ts">
	import { errorMessage, runImport } from '../../lib/api';
	import Banner from '../../lib/components/ui/Banner.svelte';
	import Card from '../../lib/components/ui/Card.svelte';
	import type { ImportResponse } from '../../lib/generated/api-types';
	import { messages } from '../../lib/i18n/i18n.svelte';

	const t = $derived(messages());

	type UiState =
		| { status: 'idle' }
		| { status: 'running' }
		| { status: 'done'; report: ImportResponse }
		| { status: 'error'; message: string };

	let uiState = $state<UiState>({ status: 'idle' });

	async function start() {
		uiState = { status: 'running' };
		try {
			uiState = { status: 'done', report: await runImport() };
		} catch (error) {
			uiState = { status: 'error', message: errorMessage(error) };
		}
	}
</script>

{#snippet results(report: ImportResponse)}
	{#if report.failed > 0}
		<Banner tone="critical" title={t.importPage.nothingImported(report.failed, report.files)}>
			<ul>
				{#each report.failures as failure, index (index)}
					<li><strong>{failure.file}</strong> {failure.error}: {failure.message}</li>
				{/each}
			</ul>
		</Banner>
	{:else}
		<Banner
			tone="info"
			title={report.files === 0
				? t.importPage.noPdfs
				: t.importPage.imported(report.added, report.unchanged, report.files)}
		/>
	{/if}

	{#if report.securities_error !== null}
		<Banner tone="warn" title={t.importPage.securitiesFailed}>{report.securities_error}</Banner>
	{:else if report.securities_without_ticker !== null}
		<Banner tone="info" title={t.importPage.rowsAdded(report.securities_added)}>
			{#if report.securities_without_ticker > 0}
				{t.importPage.withoutTicker(report.securities_without_ticker)}
			{/if}
		</Banner>
	{/if}

	{#if report.prices_status === 'fetched'}
		<Banner
			tone={report.prices_failed.length > 0 ? 'warn' : 'info'}
			title={t.importPage.pricesFetched(report.prices_ok)}
		>
			{#if report.prices_failed.length > 0}
				{t.importPage.tickersFailed(report.prices_failed.join(', '))}
			{/if}
		</Banner>
	{:else if report.prices_status === 'error'}
		<Banner tone="critical" title={t.importPage.pricesFailed}>{report.prices_error}</Banner>
	{:else}
		<Banner tone="info" title={t.importPage.skipped[report.prices_status]} />
	{/if}

	{#if report.failed === 0}
		<p><a href="/">{t.importPage.openDashboard}</a></p>
	{/if}
{/snippet}

<main>
	<h1>{t.importPage.title}</h1>

	<Card>
		<p>{t.importPage.folder}</p>
		<p>{t.importPage.formats}</p>
		<ol>
			<li>{t.importPage.stepTrades}</li>
			<li>{t.importPage.stepSecurities}</li>
			<li>
				{t.importPage.stepPrices}
				<strong>{t.importPage.internet}</strong>
				{t.importPage.sent}
			</li>
		</ol>
		<p>{t.importPage.statements}</p>
		<button type="button" onclick={start} disabled={uiState.status === 'running'}>
			{t.importPage.start}
		</button>
		{#if uiState.status === 'running'}
			<p class="running" role="status">
				<span class="spinner" aria-hidden="true"></span>
				{t.importPage.running}
			</p>
		{/if}
	</Card>

	<div class="results">
		{#if uiState.status === 'done'}
			{@render results(uiState.report)}
		{:else if uiState.status === 'error'}
			<Banner tone="critical" title={t.importPage.requestFailed}>{uiState.message}</Banner>
		{/if}
	</div>
</main>

<style>
	main {
		max-width: var(--page-max);
		margin: 0 auto;
		padding: var(--space-4);
		/* Long file names, paths and messages wrap on a phone. */
		overflow-wrap: anywhere;
	}

	h1 {
		font-size: var(--text-xl);
	}

	ol,
	ul {
		padding-inline-start: var(--space-5);
	}

	li {
		margin-bottom: var(--space-2);
	}

	button {
		min-height: var(--touch-min);
		min-width: var(--touch-min);
		padding: var(--space-2) var(--space-5);
		border: var(--hairline) solid var(--accent);
		border-radius: var(--radius-pill);
		background: var(--accent);
		font: inherit;
		font-weight: var(--weight-medium);
		color: var(--on-accent);
		cursor: pointer;
	}

	button:disabled {
		border-color: var(--line-strong);
		background: var(--surface-1);
		color: var(--ink-3);
		cursor: default;
	}

	.running {
		display: flex;
		align-items: center;
		gap: var(--space-3);
		color: var(--ink-2);
	}

	.spinner {
		flex: none;
		width: var(--space-5);
		height: var(--space-5);
		border: var(--space-1) solid var(--line);
		border-top-color: var(--accent);
		border-radius: var(--radius-pill);
		animation: spin var(--motion-draw) linear infinite;
	}

	@keyframes spin {
		to {
			transform: rotate(1turn);
		}
	}

	@media (prefers-reduced-motion: reduce) {
		.spinner {
			animation: none;
		}
	}

	.results {
		display: grid;
		/* A column that may shrink, so a long word cannot widen the page. */
		grid-template-columns: minmax(0, 1fr);
		gap: var(--space-3);
		margin-top: var(--space-4);
	}
</style>
