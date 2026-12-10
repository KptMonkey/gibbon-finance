<script lang="ts">
	import { untrack } from 'svelte';
	import { quintOut } from 'svelte/easing';
	import { Tween } from 'svelte/motion';
	import { barShape, lerp, morphPath, sliceShape } from './morph';
	import { tone, type SliceKind } from './tones';

	interface Row {
		label: string; // preformatted
		kind: SliceKind;
		value: string; // preformatted
		share: string; // preformatted
		widthPct: number; // share of the whole, 0 to 100, for geometry only
	}

	// At most seven rows besides an "Other" row. `at` holds the morph still at that point, for the
	// style guide.
	let { rows, shape, at }: { rows: Row[]; shape: 'bars' | 'pie'; at?: number } = $props();

	// Geometry in pixels of the drawing, which has one unit per CSS pixel.
	const BAR_ROW = 44; // a line of text, the bar and the gap
	const TEXT = 24;
	const BAR = 8;
	const MIN_BAR = 4;
	const LEGEND_ROW = 28;
	const PIE = 220;
	const PIE_GAP = 16;
	const KEY = 12;
	const KEY_GAP = 8;

	let width = $state(0);

	// 0 is bars, 1 is pie. `quintOut` is the curve of `--ease-out`.
	const progress = new Tween(
		untrack(() => (shape === 'pie' ? 1 : 0)),
		{ easing: quintOut }
	);
	function duration(): number {
		if (matchMedia('(prefers-reduced-motion: reduce)').matches) return 0;
		const token = getComputedStyle(document.documentElement).getPropertyValue('--motion-draw');
		return parseFloat(token) || 0;
	}
	$effect(() => {
		const target = shape === 'pie' ? 1 : 0;
		untrack(() => progress.set(target, { duration: duration() }));
	});
	const t = $derived(at ?? progress.current);

	const diameter = $derived(Math.min(PIE, width));
	const radius = $derived(Math.max(0, diameter / 2 - 2));
	const listTop = $derived(lerp(0, diameter + PIE_GAP, t));
	const rowHeight = $derived(lerp(BAR_ROW, LEGEND_ROW, t));

	const shapes = $derived.by(() => {
		const total = rows.reduce((sum, row) => sum + row.widthPct, 0) || 1;
		let before = 0;
		return rows.map((row, i) => {
			const from = (before / total) * 2 * Math.PI;
			before += row.widthPct;
			const length = Math.max(MIN_BAR, (width * Math.min(100, row.widthPct)) / 100);
			const bar = barShape(0, i * BAR_ROW + TEXT, length, BAR);
			const slice = sliceShape(
				width / 2,
				diameter / 2,
				radius * 0.64,
				radius,
				from,
				(before / total) * 2 * Math.PI
			);
			return { tone: tone(row.kind, i),y: i * BAR_ROW + TEXT, bar, slice };
		});
	});
</script>

<!-- The list holds every label and figure as text; the drawing only repeats the shares. -->
<div class="chart" style:--mix="{t * 100}%" bind:clientWidth={width}>
	{#if width > 0}
		<svg {width} height={lerp(rows.length * BAR_ROW, diameter, t)} aria-hidden="true">
			{#each shapes as item, i (i)}
				<rect class="track" x="0" y={item.y} {width} height={BAR} rx={BAR / 2} opacity={1 - t} />
			{/each}
			{#each shapes as item, i (i)}
				<path
					class={item.tone}
					class:split={rows.length > 1}
					style:stroke-opacity={t}
					d={morphPath(item.bar, item.slice, t)}
				/>
			{/each}
		</svg>
	{/if}
	<!-- Keyed by position: two securities can share a name, so the label is not unique. -->
	<ul style:padding-top="{listTop}px">
		{#each rows as row, i (i)}
			<li style:height="{rowHeight}px">
				<!-- The colour key grows in with the pie. -->
				<span
					class="key {tone(row.kind, i)}"
					aria-hidden="true"
					style:width="{t * KEY}px"
					style:margin-inline-end="{t * KEY_GAP}px"
				></span>
				<span class="label" title={row.label}>{row.label}</span>
				<span class="value">{row.value}</span>
				<span class="share">{row.share}</span>
			</li>
		{/each}
	</ul>
</div>

<style>
	.chart {
		position: relative;
	}
	svg {
		position: absolute;
		top: 0;
		left: 0;
		overflow: visible;
		pointer-events: none;
	}
	.track {
		fill: var(--surface-2);
	}
	/* One hue as bars, its own colour (`--tone`, base.css) as a slice, mixed on the way. */
	path {
		fill: color-mix(in srgb, var(--tone) var(--mix), var(--accent-line));
	}
	/* The gap between slices, in the card's colour. */
	path.split {
		stroke: var(--surface-1);
		stroke-width: 2px;
	}
	ul {
		margin: 0;
		padding: 0;
		list-style: none;
		font-size: var(--text-sm);
	}
	/* A fixed line height keeps the text where the drawing expects it. */
	li {
		display: flex;
		align-items: flex-start;
		line-height: 20px;
		overflow: hidden;
	}
	.key {
		flex: none;
		height: var(--space-3);
		margin-top: var(--space-1);
		border-radius: var(--radius-sm);
		background: var(--tone);
		opacity: var(--mix);
	}
	.label {
		flex: 1;
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		color: var(--ink);
	}
	.value,
	.share {
		flex: none;
		margin-inline-start: var(--space-3);
		font-variant-numeric: tabular-nums;
		color: var(--ink);
	}
	.share {
		min-width: var(--space-8);
		text-align: end;
		color: var(--ink-3);
	}
</style>
