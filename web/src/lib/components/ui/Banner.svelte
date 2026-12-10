<script lang="ts">
	import type { Snippet } from 'svelte';
	import { messages } from '../../i18n/i18n.svelte';

	interface Props {
		tone: 'info' | 'warn' | 'critical';
		title: string;
		children?: Snippet;
	}

	let { tone, title, children }: Props = $props();

	const icon = { info: 'ℹ', warn: '⚠', critical: '✕' };
	const t = $derived(messages());
	const label = $derived({
		info: t.banner.note,
		warn: t.banner.warning,
		critical: t.banner.problem
	});
</script>

<!-- Icon, label and text carry the state; the colour only supports them. -->
<div class="banner {tone}" role={tone === 'critical' ? 'alert' : 'status'}>
	<span class="icon" aria-hidden="true">{icon[tone]}</span>
	<div>
		<strong><span class="sr-only">{label[tone]}: </span>{title}</strong>
		{#if children}<div class="body">{@render children()}</div>{/if}
	</div>
</div>

<style>
	.banner {
		display: flex;
		gap: var(--space-3);
		padding: var(--space-3) var(--space-4);
		border: var(--hairline) solid var(--line);
		border-inline-start: var(--space-1) solid var(--ink-3);
		border-radius: var(--radius-md);
		background: var(--surface-1);
	}
	.warn {
		border-inline-start-color: var(--warn);
	}
	.critical {
		border-inline-start-color: var(--critical);
	}
	.icon {
		color: var(--ink-2);
	}
	.warn .icon {
		color: var(--warn);
	}
	.critical .icon {
		color: var(--critical);
	}
	.body {
		margin-top: var(--space-1);
		font-size: var(--text-sm);
		color: var(--ink-2);
	}
</style>
