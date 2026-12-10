<script lang="ts">
	import type { Snippet } from 'svelte';

	interface Props {
		title?: string;
		children: Snippet;
		actions?: Snippet;
	}

	let { title, children, actions }: Props = $props();
</script>

<section class="card">
	{#if title || actions}
		<header>
			{#if title}<h2>{title}</h2>{/if}
			{#if actions}<div class="actions">{@render actions()}</div>{/if}
		</header>
	{/if}
	{@render children()}
</section>

<style>
	.card {
		background: var(--surface-1);
		border: var(--hairline) solid var(--line);
		border-radius: var(--radius-lg);
		box-shadow: var(--shadow-1);
		padding: var(--space-5);
		min-width: 0;
	}
	header {
		display: flex;
		/* In a narrow card the actions go below the title rather than squeezing it. */
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-3);
		margin-bottom: var(--space-4);
	}
	h2 {
		margin: 0;
		font-size: var(--text-md);
		font-weight: var(--weight-bold);
		color: var(--ink-2);
	}
</style>
