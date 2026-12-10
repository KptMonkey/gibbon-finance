<script lang="ts">
	import { page } from '$app/state';
	import Tabs from '#lib/components/ui/Tabs.svelte';
	import ExposureEditor from '#lib/config/ExposureEditor.svelte';
	import GoalEditor from '#lib/config/GoalEditor.svelte';
	import StrategiesEditor from '#lib/config/StrategiesEditor.svelte';
	import { messages } from '../../lib/i18n/i18n.svelte';

	const ids = ['strategies', 'exposure', 'goal'] as const;
	const t = $derived(messages());
	const tabs = $derived(ids.map((id) => ({ id, label: t.config.tabs[id] })));
	// `?tab=` only picks where the page opens.
	const asked = page.url.searchParams.get('tab');
	let tab = $state<(typeof ids)[number]>(ids.find((id) => id === asked) ?? 'strategies');
	// An editor is mounted on its first visit and then only hidden, so unsaved input stays.
	let visited = $state<string[]>([]);
	$effect(() => {
		if (!visited.includes(tab)) visited.push(tab);
	});
</script>

<svelte:head><title>{t.config.pageTitle}</title></svelte:head>

<main>
	<div class="tabbar">
		<Tabs {tabs} bind:value={tab} ariaLabel={t.config.sections} panelId="config" />
	</div>
	<div id="config" role="tabpanel" aria-labelledby="config-{tab}">
		{#if tab === 'strategies' || visited.includes('strategies')}
			<div hidden={tab !== 'strategies'}><StrategiesEditor /></div>
		{/if}
		{#if tab === 'exposure' || visited.includes('exposure')}
			<div hidden={tab !== 'exposure'}><ExposureEditor /></div>
		{/if}
		{#if tab === 'goal' || visited.includes('goal')}
			<div hidden={tab !== 'goal'}><GoalEditor /></div>
		{/if}
	</div>
</main>

<style>
	main {
		max-width: var(--page-max);
		margin: 0 auto;
		padding: var(--space-5) var(--space-4) var(--space-8);
	}
	.tabbar {
		margin-bottom: var(--space-5);
	}
</style>
