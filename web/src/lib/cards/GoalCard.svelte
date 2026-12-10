<script lang="ts">
	import { goalImageUrl } from '../api';
	import Banner from '../components/ui/Banner.svelte';
	import Card from '../components/ui/Card.svelte';
	import EmptyState from '../components/ui/EmptyState.svelte';
	import { formatDate, formatPercent } from '../format';
	import type { DashboardResponse } from '../generated/api-types';
	import { messages } from '../i18n/i18n.svelte';

	let { data }: { data: DashboardResponse } = $props();
	const t = $derived(messages());

	const goal = $derived(data.goal);
	const projection = $derived(data.projection);
	const summary = $derived(data.summary);

	// The scenario is the base case: the middle one.
	const base = $derived(projection?.scenarios.find((s) => s.name === 'base') ?? null);
	// The picture that did not load, so a note takes its place.
	let failed = $state<string | null>(null);
</script>

<Card title={t.goal.title} bigTitle>
	{#if data.goal_error !== null}
		<Banner tone="warn" title={t.goal.unusable}>{data.goal_error}</Banner>
	{:else if goal === null}
		<EmptyState title={t.goal.emptyTitle}>
			{t.goal.setBefore} <a href="/config?tab=goal">{t.goal.configLink}</a>{t.goal.setAfter}
		</EmptyState>
	{:else}
		{#if goal.image !== null && goal.image_index !== null}
			{#if failed === goal.image}
				<p class="note">{t.goal.missingPicture(goal.image_index + 1)}</p>
			{:else}
				<!-- Keyed, so the next picture never shows through the old one while it loads. -->
				{#key goal.image}
					<img
						src={goalImageUrl(goal.image)}
						alt={t.goal.pictureAlt(goal.image_index + 1, goal.image_count)}
						onerror={() => (failed = goal.image)}
					/>
				{/key}
			{/if}
		{/if}

		<p class="progress">{formatPercent(goal.progress_pct)}</p>

		{#if goal.image_count === 0}
			<p class="note">
				{t.goal.noPicturesBefore}
				<a href="/config?tab=goal">{t.goal.configLink}</a>{t.goal.noPicturesAfter}
			</p>
		{/if}

		{#if goal.target_date !== null && (projection?.target_date_passed || base !== null)}
			<p class="note outlook">
				{#if projection?.target_date_passed}
					{t.goal.datePassed}
				{:else if base !== null}
					{#if base.reach_date === null}
						{t.goal.notReached}
					{:else}
						{t.goal.reaches(formatDate(base.reach_date))}
					{/if}
				{/if}
			</p>
		{/if}

		{#if summary !== null && summary.positions_unvalued > 0}
			<p class="note">
				{t.goal.unvalued(summary.positions_unvalued)}
			</p>
		{/if}
	{/if}
</Card>

<style>
	/* The user's pictures have any shape: shown whole, never cropped. */
	img {
		display: block;
		width: 100%;
		height: auto;
		max-height: 24rem;
		object-fit: contain;
		border-radius: var(--radius-md);
	}
	.progress {
		margin: var(--space-4) 0;
		text-align: center;
		font-size: var(--text-xl);
		font-weight: var(--weight-bold);
	}
	.note {
		margin: var(--space-1) 0;
		color: var(--ink-2);
		font-size: var(--text-sm);
	}
	.outlook {
		text-align: center;
	}
</style>
