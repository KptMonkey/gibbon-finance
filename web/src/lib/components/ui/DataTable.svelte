<script lang="ts" generics="Row">
	import type { Snippet } from 'svelte';

	interface Column {
		key: string;
		label: string;
		align?: 'start' | 'end';
	}

	interface Props {
		caption: string;
		columns: Column[];
		rows: Row[];
		rowKey: (row: Row) => string;
		// Renders one cell. The first column is the row's title on a phone.
		cell: Snippet<[Row, Column]>;
	}

	let { caption, columns, rows, rowKey, cell }: Props = $props();
</script>

<!-- A real table on wide screens. Under 640px the rows stack, each cell with its label. -->
<table>
	<caption class="sr-only">{caption}</caption>
	<thead>
		<tr>
			{#each columns as column (column.key)}
				<th scope="col" class:end={column.align === 'end'}>{column.label}</th>
			{/each}
		</tr>
	</thead>
	<tbody>
		{#each rows as row (rowKey(row))}
			<tr>
				{#each columns as column (column.key)}
					<td data-label={column.label} class:end={column.align === 'end'}>
						{@render cell(row, column)}
					</td>
				{/each}
			</tr>
		{/each}
	</tbody>
</table>

<style>
	table {
		width: 100%;
		border-collapse: collapse;
		font-variant-numeric: tabular-nums;
	}
	th,
	td {
		padding: var(--space-3) var(--space-3);
		text-align: start;
		border-bottom: var(--hairline) solid var(--line);
	}
	th {
		font-size: var(--text-sm);
		font-weight: var(--weight-medium);
		color: var(--ink-3);
	}
	.end {
		text-align: end;
	}
	tbody tr:hover {
		background: var(--surface-2);
	}
	@media (max-width: 640px) {
		thead {
			display: none;
		}
		tr,
		td {
			display: block;
		}
		tr {
			padding: var(--space-3) 0;
			border-bottom: var(--hairline) solid var(--line);
		}
		td {
			display: flex;
			justify-content: space-between;
			gap: var(--space-3);
			padding: var(--space-1) 0;
			border: 0;
			text-align: end;
		}
		td::before {
			content: attr(data-label);
			font-size: var(--text-sm);
			color: var(--ink-3);
		}
		/* The first cell is the title of the row: no label, bold, on its own line. */
		td:first-child {
			font-weight: var(--weight-bold);
			text-align: start;
		}
		td:first-child::before {
			content: none;
		}
	}
</style>
