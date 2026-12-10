<script lang="ts">
	interface Row {
		label: string;
		value: string; // preformatted, e.g. "12.775,55 €"
		share?: string; // preformatted, e.g. "42,10 %"; left out when a share has no meaning
		widthPct: number; // bar length, 0 to 100, for display only
	}

	interface Props {
		rows: Row[];
	}

	let { rows }: Props = $props();
</script>

<ul class="bars">
	<!-- Keyed by position: two securities can share a name, so the label is not unique. -->
	{#each rows as row, index (index)}
		<li>
			<div class="text">
				<span class="label" title={row.label}>{row.label}</span>
				<span class="figures">
					<span class="value">{row.value}</span>
					{#if row.share}<span class="share">{row.share}</span>{/if}
				</span>
			</div>
			<div class="track" aria-hidden="true">
				<div class="fill" style:width="{Math.min(100, Math.max(0, row.widthPct))}%"></div>
			</div>
		</li>
	{/each}
</ul>

<style>
	.bars {
		display: grid;
		/* An auto track grows to the longest row; minmax(0, 1fr) keeps it inside the card, so a
		   long name is cut with an ellipsis instead of pushing the figures out. */
		grid-template-columns: minmax(0, 1fr);
		gap: var(--space-3);
		margin: 0;
		padding: 0;
		list-style: none;
	}
	.text {
		display: flex;
		justify-content: space-between;
		gap: var(--space-3);
		margin-bottom: var(--space-1);
		font-size: var(--text-sm);
	}
	.label {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		color: var(--ink);
	}
	.figures {
		flex: none;
		display: inline-flex;
		gap: var(--space-3);
		font-variant-numeric: tabular-nums;
	}
	.value {
		color: var(--ink);
	}
	.share {
		min-width: var(--space-8);
		text-align: end;
		color: var(--ink-3);
	}
	.track {
		height: var(--space-2);
		border-radius: var(--radius-pill);
		background: var(--surface-2);
	}
	.fill {
		height: 100%;
		min-width: var(--space-1);
		border-radius: var(--radius-pill);
		background: var(--accent-line);
		transition: width var(--motion-base) var(--ease-out);
	}
</style>
