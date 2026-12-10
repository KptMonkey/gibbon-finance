<script lang="ts">
	interface Option {
		value: string;
		label: string;
	}

	interface Props {
		options: Option[];
		value: string;
		ariaLabel: string;
		onchange?: (value: string) => void;
		// Text only, no pills: the picked one is underlined like the current page in the top bar.
		plain?: boolean;
	}

	let { options, value = $bindable(), ariaLabel, onchange, plain = false }: Props = $props();
	const group = $props.id();
</script>

<!-- Native radio inputs: the arrow keys and the focus handling come from the browser. -->
<div class="control" class:plain role="radiogroup" aria-label={ariaLabel}>
	{#each options as option (option.value)}
		<label class:active={option.value === value}>
			<input
				type="radio"
				name={group}
				value={option.value}
				checked={option.value === value}
				onchange={() => {
					value = option.value;
					onchange?.(option.value);
				}}
			/>
			<span>{option.label}</span>
		</label>
	{/each}
</div>

<style>
	.control {
		display: inline-flex;
		/* In a narrow card the pills go to a second row rather than being cut off. */
		flex-wrap: wrap;
		gap: var(--space-1);
		padding: var(--space-1);
		background: var(--surface-2);
		border-radius: var(--radius-pill);
	}
	label {
		position: relative;
		display: inline-flex;
		align-items: center;
		justify-content: center;
		min-width: var(--space-7);
		padding: var(--space-1) var(--space-3);
		border-radius: var(--radius-pill);
		font-size: var(--text-sm);
		font-weight: var(--weight-medium);
		color: var(--ink-2);
		cursor: pointer;
		transition:
			background-color var(--motion-fast) var(--ease-out),
			color var(--motion-fast) var(--ease-out);
	}
	label.active {
		background: var(--accent);
		color: var(--on-accent);
	}
	label:not(.active):hover {
		color: var(--ink);
	}
	/* The input covers the label, so the whole pill is the target, and it still takes focus. */
	input {
		position: absolute;
		inset: 0;
		margin: 0;
		opacity: 0;
		cursor: pointer;
	}
	label:has(input:focus-visible) {
		outline: var(--line-width) solid var(--accent-line);
		outline-offset: var(--line-width);
	}
	.plain {
		gap: var(--space-3);
		padding: 0;
		background: transparent;
		border-radius: 0;
	}
	.plain label {
		min-width: 0;
		min-height: var(--space-6);
		padding: 0;
		border-radius: 0;
	}
	.plain label.active {
		background: transparent;
		color: var(--ink);
	}
	.plain label.active span {
		text-decoration: underline;
		text-decoration-color: var(--accent-line);
		text-decoration-thickness: var(--line-width);
		text-underline-offset: var(--space-2);
	}
	@media (max-width: 640px) {
		label,
		.plain label {
			min-height: var(--touch-min);
		}
	}
</style>
