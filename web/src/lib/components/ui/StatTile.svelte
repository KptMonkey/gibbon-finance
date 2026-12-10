<script lang="ts">
	import type { Snippet } from 'svelte';

	interface Props {
		label: string;
		// Plain text, or a snippet when the value needs an icon or a Delta.
		value: string | Snippet;
		children?: Snippet;
	}

	let { label, value, children }: Props = $props();
</script>

<div class="tile">
	<div class="label">{label}</div>
	<div class="value">
		{#if typeof value === 'string'}{value}{:else}{@render value()}{/if}
	</div>
	{#if children}<div class="extra">{@render children()}</div>{/if}
</div>

<style>
	.tile {
		background: var(--surface-1);
		border: var(--hairline) solid var(--line);
		border-radius: var(--radius-md);
		padding: var(--space-4);
		min-width: 0;
	}
	.label {
		font-size: var(--text-sm);
		color: var(--ink-2);
	}
	.value {
		margin-top: var(--space-1);
		font-size: var(--text-xl);
		font-weight: var(--weight-bold);
		overflow-wrap: anywhere;
	}
	.extra {
		margin-top: var(--space-1);
		font-size: var(--text-sm);
		color: var(--ink-2);
	}
</style>
