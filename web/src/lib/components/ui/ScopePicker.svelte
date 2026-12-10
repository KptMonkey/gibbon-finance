<script lang="ts">
	import { messages } from '../../i18n/i18n.svelte';

	interface Option {
		id: string;
		label: string;
	}

	interface Props {
		scopes: Option[];
		// The picked ids, in the order they were picked. Never empty.
		selected: string[];
		multiple?: boolean;
		// With `multiple`: how many can be picked at once.
		max?: number;
	}

	let { scopes, selected = $bindable(), multiple = false, max = 4 }: Props = $props();
	const group = $props.id();
	const t = $derived(messages());

	function toggle(id: string) {
		if (!multiple) {
			selected = [id];
		} else if (selected.includes(id)) {
			// The last one stays: the card needs something to show.
			if (selected.length > 1) selected = selected.filter((item) => item !== id);
		} else if (selected.length < max) {
			selected = [...selected, id];
		}
	}
</script>

<!-- Native radios or checkboxes: keys and focus come from the browser. -->
<fieldset>
	<legend>{multiple ? t.scopePicker.compare(max) : t.scopePicker.show}</legend>
	{#each scopes as scope (scope.id)}
		{@const active = selected.includes(scope.id)}
		{@const full = multiple && !active && selected.length >= max}
		<label class:active class:full>
			<input
				type={multiple ? 'checkbox' : 'radio'}
				name={group}
				checked={active}
				disabled={full}
				onchange={(event) => {
					toggle(scope.id);
					// The browser has already flipped the box; show what was really picked.
					event.currentTarget.checked = selected.includes(scope.id);
				}}
			/>
			<span>{#if multiple && active}✓ {/if}{scope.label}</span>
		</label>
	{/each}
</fieldset>

<style>
	fieldset {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
		margin: 0 0 var(--space-4);
		padding: 0;
		border: 0;
		min-width: 0;
	}
	legend {
		float: left;
		margin-inline-end: var(--space-2);
		padding: var(--space-1) 0;
		font-size: var(--text-sm);
		color: var(--ink-2);
	}
	label {
		position: relative;
		display: inline-flex;
		align-items: center;
		padding: var(--space-1) var(--space-3);
		border: var(--hairline) solid var(--line-strong);
		border-radius: var(--radius-pill);
		font-size: var(--text-sm);
		font-weight: var(--weight-medium);
		color: var(--ink-2);
		cursor: pointer;
	}
	label.active {
		border-color: var(--accent);
		background: var(--accent);
		color: var(--on-accent);
	}
	label.full {
		color: var(--ink-3);
		cursor: default;
	}
	/* The input covers the label, so the whole pill is the target, and it still takes focus. */
	input {
		position: absolute;
		inset: 0;
		margin: 0;
		opacity: 0;
		cursor: inherit;
	}
	label:has(input:focus-visible) {
		outline: var(--line-width) solid var(--accent-line);
		outline-offset: var(--line-width);
	}
	@media (max-width: 640px) {
		label {
			min-height: var(--touch-min);
		}
	}
</style>
