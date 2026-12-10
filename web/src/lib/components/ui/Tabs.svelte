<script lang="ts" generics="Id extends string">
	interface Tab {
		id: Id;
		label: string;
	}

	interface Props {
		tabs: Tab[];
		value: Id;
		ariaLabel: string;
		// The id of the element with role="tabpanel". Each tab button gets the id `<panelId>-<id>`.
		panelId?: string;
		onchange?: (value: Id) => void;
	}

	let { tabs, value = $bindable(), ariaLabel, panelId, onchange }: Props = $props();

	let list: HTMLDivElement | undefined = $state();

	function select(id: Id) {
		if (id === value) return;
		value = id;
		onchange?.(id);
	}

	// One tab stop for the whole list; the arrow keys, Home and End move and select.
	function onkeydown(event: KeyboardEvent) {
		const current = tabs.findIndex((tab) => tab.id === value);
		const moves: Record<string, number> = {
			ArrowLeft: (current - 1 + tabs.length) % tabs.length,
			ArrowRight: (current + 1) % tabs.length,
			Home: 0,
			End: tabs.length - 1
		};
		const next = moves[event.key];
		if (next === undefined) return;
		event.preventDefault();
		list?.querySelectorAll('button')[next]?.focus();
		select(tabs[next].id);
	}

	// Keep the active tab visible in a narrow list. Only the list scrolls, never the page.
	$effect(() => {
		const index = tabs.findIndex((tab) => tab.id === value);
		const button = list?.querySelectorAll('button')[index];
		if (!list || !button) return;
		const end = button.offsetLeft + button.offsetWidth;
		if (button.offsetLeft < list.scrollLeft) list.scrollLeft = button.offsetLeft;
		else if (end > list.scrollLeft + list.clientWidth) list.scrollLeft = end - list.clientWidth;
	});
</script>

<div class="tabs" role="tablist" aria-label={ariaLabel} bind:this={list}>
	{#each tabs as tab (tab.id)}
		<button
			type="button"
			role="tab"
			id={panelId && `${panelId}-${tab.id}`}
			aria-controls={panelId}
			aria-selected={tab.id === value}
			tabindex={tab.id === value ? 0 : -1}
			onclick={() => select(tab.id)}
			{onkeydown}
		>
			{tab.label}
		</button>
	{/each}
</div>

<style>
	.tabs {
		/* The buttons measure their offsetLeft from here. */
		position: relative;
		display: flex;
		gap: var(--space-1);
		overflow-x: auto;
		border-bottom: var(--hairline) solid var(--line);
	}
	button {
		flex: none;
		min-height: var(--touch-min);
		padding: var(--space-2) var(--space-3);
		border: 0;
		border-bottom: var(--line-width) solid transparent;
		background: none;
		font: inherit;
		font-size: var(--text-sm);
		font-weight: var(--weight-medium);
		color: var(--ink-2);
		white-space: nowrap;
		cursor: pointer;
	}
	button:hover {
		color: var(--ink);
	}
	button[aria-selected='true'] {
		color: var(--ink);
		border-bottom-color: var(--accent);
	}
	/* Inside the box: the scroll container would cut an outline outside it. */
	button:focus-visible {
		outline: var(--line-width) solid var(--accent-line);
		outline-offset: calc(-1 * var(--line-width));
	}
</style>
