<script lang="ts">
	import { page } from '$app/state';
	import favicon from '#lib/assets/favicon.svg';
	import SettingsMenu from '#lib/components/ui/SettingsMenu.svelte';
	import '#lib/styles/tokens.css';
	import '#lib/styles/base.css';
	import { language, messages } from '../lib/i18n/i18n.svelte';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();

	const t = $derived(messages());
	const links = $derived([
		{ href: '/', label: t.nav.dashboard },
		{ href: '/import', label: t.nav.import },
		{ href: '/config', label: t.nav.config }
	]);

	$effect(() => {
		document.documentElement.lang = language();
	});
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
</svelte:head>

<header class="bar">
	<div class="inner">
		<a class="brand" href="/">Gibbon Finance</a>
		<nav aria-label={t.nav.main}>
			{#each links as link (link.href)}
				<a href={link.href} aria-current={page.url.pathname === link.href ? 'page' : undefined}>
					{link.label}
				</a>
			{/each}
		</nav>
		<div class="settings"><SettingsMenu /></div>
	</div>
</header>

{@render children()}

<style>
	.bar {
		border-bottom: var(--hairline) solid var(--line);
	}
	.inner {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2) var(--space-5);
		max-width: var(--page-max);
		margin: 0 auto;
		padding: var(--space-3) var(--space-4);
	}
	.brand {
		font-size: var(--text-lg);
		font-weight: var(--weight-bold);
		color: var(--ink);
		text-decoration: none;
	}
	nav {
		display: flex;
		gap: var(--space-4);
		flex: 1;
	}
	nav a {
		display: inline-flex;
		align-items: center;
		min-height: var(--touch-min);
		color: var(--ink-2);
		text-decoration: none;
	}
	nav a[aria-current='page'] {
		color: var(--ink);
		font-weight: var(--weight-medium);
		text-decoration: underline;
		text-decoration-color: var(--accent-line);
		text-decoration-thickness: var(--line-width);
		text-underline-offset: var(--space-2);
	}
	@media (max-width: 640px) {
		nav {
			order: 3;
			flex-basis: 100%;
		}
		.settings {
			margin-inline-start: auto;
		}
	}
</style>
