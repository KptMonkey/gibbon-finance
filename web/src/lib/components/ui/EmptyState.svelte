<script lang="ts">
	import type { Snippet } from 'svelte';

	interface Props {
		title: string;
		children?: Snippet;
	}

	let { title, children }: Props = $props();
</script>

<div class="empty">
	<strong>{title}</strong>
	{#if children}<div class="body">{@render children()}</div>{/if}
</div>

<style>
	.empty {
		padding: var(--space-6) var(--space-5);
		border: var(--hairline) dashed var(--line-strong);
		border-radius: var(--radius-md);
		text-align: center;
		color: var(--ink-2);
	}
	strong {
		color: var(--ink);
	}
	.body {
		margin-top: var(--space-2);
		font-size: var(--text-sm);
	}
</style>
