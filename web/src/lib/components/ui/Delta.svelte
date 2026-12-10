<script lang="ts">
	import { direction, formatPercent, formatSigned } from '../../format';
	import { messages } from '../../i18n/i18n.svelte';

	interface Props {
		amount: string;
		percent?: string | null;
		currency?: string;
	}

	let { amount, percent = null, currency = 'EUR' }: Props = $props();

	const tone = $derived(direction(amount));
	const t = $derived(messages());
</script>

<!-- Colour is never the only signal: sign, arrow and a hidden word for screen readers. -->
<span class="delta {tone}">
	{#if tone === 'gain'}
		<span aria-hidden="true">▲</span><span class="sr-only">{t.delta.gain}</span>
	{:else if tone === 'loss'}
		<span aria-hidden="true">▼</span><span class="sr-only">{t.delta.loss}</span>
	{/if}
	<span>{formatSigned(amount, currency)}</span>
	{#if percent !== null}
		<span>({formatPercent(percent, true)})</span>
	{/if}
</span>

<style>
	.delta {
		display: inline-flex;
		flex-wrap: wrap;
		align-items: baseline;
		gap: var(--space-1) var(--space-2);
		font-weight: var(--weight-medium);
		color: var(--ink-2);
	}
	.gain {
		color: var(--gain);
	}
	.loss {
		color: var(--loss);
	}
</style>
