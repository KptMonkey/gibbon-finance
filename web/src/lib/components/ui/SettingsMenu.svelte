<script lang="ts">
	import {
		language,
		languages,
		messages,
		setLanguage,
		type Language
	} from '../../i18n/i18n.svelte';
	import SegmentedControl from './SegmentedControl.svelte';
	import ThemeToggle from './ThemeToggle.svelte';

	const panel = $props.id();
	const t = $derived(messages());
</script>

<!-- The popover attribute: the browser closes it on Escape and on a click outside. -->
<button type="button" class="gear" popovertarget={panel} aria-label={t.settings.title}>
	<svg viewBox="0 0 24 24" aria-hidden="true">
		<path
			d="M10.2 4.7 L10.4 2.1 L13.6 2.1 L13.8 4.7 L15.9 5.6 L17.9 3.9 L20.1 6.1 L18.4 8.1 L19.3 10.2 L21.9 10.4 L21.9 13.6 L19.3 13.8 L18.4 15.9 L20.1 17.9 L17.9 20.1 L15.9 18.4 L13.8 19.3 L13.6 21.9 L10.4 21.9 L10.2 19.3 L8.1 18.4 L6.1 20.1 L3.9 17.9 L5.6 15.9 L4.7 13.8 L2.1 13.6 L2.1 10.4 L4.7 10.2 L5.6 8.1 L3.9 6.1 L6.1 3.9 L8.1 5.6 Z"
		/>
		<circle cx="12" cy="12" r="3" />
	</svg>
</button>

<div id={panel} class="panel" popover>
	<div class="row">
		<span class="name">{t.settings.theme}</span>
		<ThemeToggle plain />
	</div>
	<div class="row">
		<span class="name">{t.settings.language}</span>
		<SegmentedControl
			plain
			ariaLabel={t.settings.language}
			options={languages}
			value={language()}
			onchange={(value) => setLanguage(value as Language)}
		/>
	</div>
</div>

<style>
	.gear {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: var(--touch-min);
		height: var(--touch-min);
		padding: 0;
		background: transparent;
		border: 0;
		border-radius: var(--radius-sm);
		color: var(--ink-2);
		cursor: pointer;
	}
	.gear:hover {
		color: var(--ink);
	}
	svg {
		width: var(--space-5);
		height: var(--space-5);
		fill: none;
		stroke: currentColor;
		stroke-width: 1.8;
		stroke-linejoin: round;
	}
	/* A popover sits above the page, so it is placed on the page: under the top bar, at the
	   right edge of the page column. */
	.panel {
		position: absolute;
		inset: auto;
		top: calc(var(--touch-min) + 2 * var(--space-3));
		right: max(var(--space-4), calc((100% - var(--page-max)) / 2 + var(--space-4)));
		max-width: calc(100% - 2 * var(--space-4));
		/* Not the popover default `fit-content`: Safari stretches that to the window's height. */
		height: auto;
		margin: 0;
		padding: var(--space-2) var(--space-3);
		background: var(--surface-1);
		color: var(--ink);
		border: var(--hairline) solid var(--line);
		border-radius: var(--radius-sm);
		box-shadow: var(--shadow-1);
	}
	/* Only when open: a display on `.panel` would show the closed popover. */
	.panel:popover-open {
		display: grid;
		grid-template-columns: auto auto;
		align-items: center;
		column-gap: var(--space-4);
	}
	/* The names and the options of all rows line up in the panel's two columns. */
	.row {
		display: contents;
	}
	.name {
		font-size: var(--text-sm);
		color: var(--ink-3);
	}
	/* On a phone the nav is a second row of the bar. */
	@media (max-width: 640px) {
		.panel {
			top: calc(2 * var(--touch-min) + 2 * var(--space-3) + var(--space-2));
		}
	}
</style>
