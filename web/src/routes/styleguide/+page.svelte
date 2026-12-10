<script lang="ts">
	import LineChart from '#lib/components/charts/LineChart.svelte';
	import BarsPie from '#lib/components/charts/BarsPie.svelte';
	import PieChart from '#lib/components/charts/PieChart.svelte';
	import RankedBars from '#lib/components/charts/RankedBars.svelte';
	import Banner from '#lib/components/ui/Banner.svelte';
	import Card from '#lib/components/ui/Card.svelte';
	import DataTable from '#lib/components/ui/DataTable.svelte';
	import Delta from '#lib/components/ui/Delta.svelte';
	import EmptyState from '#lib/components/ui/EmptyState.svelte';
	import ScopePicker from '#lib/components/ui/ScopePicker.svelte';
	import SegmentedControl from '#lib/components/ui/SegmentedControl.svelte';
	import StatTile from '#lib/components/ui/StatTile.svelte';
	import Tabs from '#lib/components/ui/Tabs.svelte';
	import ThemeToggle from '#lib/components/ui/ThemeToggle.svelte';

	// Fixed sample strings, as the API would send them. Nothing here is real data.
	const colours = [
		['page', 'Page background'],
		['surface-1', 'Card'],
		['surface-2', 'Hover, inset'],
		['line', 'Hairline, gridline'],
		['line-strong', 'Axis baseline'],
		['ink', 'Primary text'],
		['ink-2', 'Secondary text'],
		['ink-3', 'Muted, axis labels'],
		['accent', 'Fills: active control, primary button'],
		['on-accent', 'Text on accent'],
		['accent-soft', 'Selected wash'],
		['accent-line', 'Value line, bars, focus ring'],
		['accent-text', 'Links, accent text'],
		['context-line', 'Comparison series (cost)'],
		['chart-band', 'Projection band (drawn at low opacity)'],
		['chart-reference', 'Dashed target line'],
		['gain', 'Positive amount, with + and ▲'],
		['loss', 'Negative amount, with − and ▼'],
		['warn', 'Stale data, health warning'],
		['critical', 'Failed reconciliation'],
		['series-1', 'Categorical 1'],
		['series-2', 'Categorical 2'],
		['series-3', 'Categorical 3'],
		['series-4', 'Categorical 4'],
		['series-5', 'Categorical 5'],
		['series-6', 'Categorical 6'],
		['series-7', 'Categorical 7'],
		['series-other', '"Other" in a pie']
	];
	const sizes = [
		['text-xs', 'Extra small'],
		['text-sm', 'Small'],
		['text-md', 'Body'],
		['text-lg', 'Large'],
		['text-xl', 'Extra large'],
		['text-hero', 'Hero']
	];
	const spaces = [1, 2, 3, 4, 5, 6, 7, 8];
	const radii = ['sm', 'md', 'lg', 'pill'];

	const dates = [
		'2022-03-31', '2022-06-30', '2022-09-30', '2022-12-31', '2023-03-31', '2023-06-30',
		'2023-09-30', '2023-12-31', '2024-03-31', '2024-06-30', '2024-09-30', '2024-12-31'
	];
	const values = [
		'8200.00', '8650.50', '8100.00', '9400.25', '10120.00', '10890.75',
		'10400.00', '11950.00', '12800.40', '12300.00', '13650.00', '14420.10'
	];
	const costs = [
		'8000.00', '8400.00', '8800.00', '9200.00', '9600.00', '10000.00',
		'10400.00', '10800.00', '11200.00', '11600.00', '12000.00', '12400.00'
	];
	const chartSeries = [
		{
			id: 'value',
			label: 'Value',
			tone: 'accent' as const,
			points: dates.map((date, i) => ({ date, value: values[i] }))
		},
		{
			id: 'cost',
			label: 'Cost',
			tone: 'context' as const,
			points: dates.map((date, i) => ({ date, value: costs[i] }))
		}
	];
	const onePoint = [
		{ id: 'value', label: 'Value', tone: 'accent' as const, points: [{ date: '2024-12-31', value: '14420.10' }] }
	];
	let scrubbed = $state<number | null>(null);

	// A synthetic projection: a base line, a band around it and a target.
	const projectionDates = ['2026-10-30', '2027-10-30', '2028-10-30', '2029-10-30', '2030-10-30'];
	const projectionBase = ['39000.00', '45000.00', '51500.00', '58500.00', '66000.00'];
	const projectionLow = ['39000.00', '40500.00', '42000.00', '43600.00', '45000.00'];
	const projectionHigh = ['39000.00', '49500.00', '60500.00', '73000.00', '87000.00'];
	const projectionSeries = [
		{
			id: 'base',
			label: 'Base case',
			tone: 'accent' as const,
			points: projectionDates.map((date, i) => ({ date, value: projectionBase[i] }))
		}
	];
	const projectionBand = {
		label: 'Pessimistic to optimistic',
		lower: projectionDates.map((date, i) => ({ date, value: projectionLow[i] })),
		upper: projectionDates.map((date, i) => ({ date, value: projectionHigh[i] }))
	};

	const barRows = [
		{ label: 'Demo World ETF', value: '12.775,55 €', share: '42,10 %', widthPct: 100 },
		{ label: 'Demo Health Corp', value: '8.795,15 €', share: '28,98 %', widthPct: 68.8 },
		{ label: 'Demo Energy plc with a very long name that must be cut with an ellipsis', value: '4.852,80 €', share: '15,99 %', widthPct: 38 },
		{ label: 'Other (2)', value: '3.920,00 €', share: '12,93 %', widthPct: 30.7 }
	];

	let range = $state('3Y');
	let sample = $state('position');
	const sampleScopes = [
		'Whole depot',
		'Without single stocks',
		'Core',
		'Safety',
		'Satellite'
	].map((label) => ({ id: label, label }));
	let oneScope = $state(['Whole depot']);
	let someScopes = $state(['Whole depot', 'Core']);
	// The sample rows have no server: their labels say which kind they are.
	function sampleKind(label: string) {
		return label.startsWith('Other') ? ('other' as const) : ('item' as const);
	}
	const pieRows = [
		['Alpha', '2400', '24'],
		['Beta', '1800', '18'],
		['Gamma', '1400', '14'],
		['Delta', '1100', '11'],
		['Epsilon', '900', '9'],
		['Zeta', '700', '7'],
		['No data', '900', '9'],
		['Other', '800', '8']
	].map(([label, value, weight_pct]) => ({
		label,
		kind: label === 'No data' ? ('no_data' as const) : sampleKind(label),
		value,
		weight_pct
	}));
	let morphShape = $state<string>('bars');
	const morphRows = [
		['Alpha', 28],
		['Beta', 19],
		['Gamma with a very long name that has to be cut off', 14],
		['Delta', 12],
		['Epsilon', 10],
		['Zeta', 8],
		['Eta', 5],
		['Other (3)', 4]
	].map(([label, share]) => ({
		label: String(label),
		kind: sampleKind(String(label)),
		value: `${share}.000,00 €`,
		share: `${share},00 %`,
		widthPct: Number(share)
	}));
	let sampleTab = $state('holdings');
	const sampleTabs = [
		'Holdings',
		'Performance',
		'Benchmark',
		'Projection',
		'Strategy',
		'Trades',
		'Dividends'
	].map((label) => ({ id: label.toLowerCase(), label }));

	const rows = [
		{ name: 'Demo World ETF', value: '12.775,55 €', gain: '3575.65', pct: '38.87' },
		{
			name: 'Demo Energy plc with a very long name that has to wrap on a phone',
			value: '4.852,80 €',
			gain: '-2569.48',
			pct: '-34.62'
		},
		{ name: 'Demo Cash Fund', value: '1.000,00 €', gain: '0.00', pct: '0.00' }
	];
	const columns = [
		{ key: 'name', label: 'Name' },
		{ key: 'value', label: 'Value', align: 'end' as const },
		{ key: 'gain', label: 'Gain', align: 'end' as const }
	];
</script>

<svelte:head><title>Style guide – Gibbon Finance</title></svelte:head>

<div class="guide">
	<header>
		<h1>Style guide</h1>
		<ThemeToggle />
	</header>
	<p class="lede">Every token and component in each state. Judge colours here, in both themes.</p>

	<Card title="Colour tokens">
		<ul class="swatches">
			{#each colours as [name, role] (name)}
				<li>
					<span class="swatch" style:background="var(--{name})"></span>
					<span><code>--{name}</code><br /><small>{role}</small></span>
				</li>
			{/each}
		</ul>
	</Card>

	<Card title="Type scale (system-ui)">
		{#each sizes as [name, label] (name)}
			<div class="type-row">
				<code>--{name}</code>
				<span style:font-size="var(--{name})">{label} 123.456,78 €</span>
			</div>
		{/each}
		<div class="type-row">
			<code>weights</code>
			<span>
				<span style:font-weight="var(--weight-regular)">400</span>
				<span style:font-weight="var(--weight-medium)">500</span>
				<span style:font-weight="var(--weight-bold)">600</span>
			</span>
		</div>
	</Card>

	<Card title="Spacing and radius">
		<div class="spaces">
			{#each spaces as n (n)}
				<div class="space-row">
					<code>--space-{n}</code>
					<span class="space-bar" style:width="var(--space-{n})"></span>
				</div>
			{/each}
		</div>
		<div class="radii">
			{#each radii as r (r)}
				<div class="radius" style:border-radius="var(--radius-{r})"><code>{r}</code></div>
			{/each}
		</div>
	</Card>

	<Card title="Delta">
		<div class="stack">
			<Delta amount="25456.78" percent="25.98" />
			<Delta amount="-2569.48" percent="-34.62" />
			<Delta amount="0.00" percent="0.00" />
			<Delta amount="1234.50" />
		</div>
	</Card>

	<Card title="Stat tile">
		<div class="tiles">
			<StatTile label="Cost" value="94.000,00 €" />
			<StatTile label="Realised gain" value="2.567,05 €">
				<Delta amount="2567.05" />
			</StatTile>
			<StatTile label="Positions" value="6" />
			<StatTile label="Checks" value="Not checked">no statements</StatTile>
		</div>
	</Card>

	<Card title="Segmented control">
		<div class="stack">
			<SegmentedControl
				ariaLabel="Range"
				options={[
					{ value: '1Y', label: '1Y' },
					{ value: '3Y', label: '3Y' },
					{ value: 'max', label: 'Max' }
				]}
				bind:value={range}
			/>
			<SegmentedControl
				ariaLabel="Distribution by"
				options={[
					{ value: 'position', label: 'Position' },
					{ value: 'sector', label: 'Sector' },
					{ value: 'region', label: 'Region' }
				]}
				bind:value={sample}
			/>
			<small>Selected: {range}, {sample}</small>
		</div>
	</Card>

	<Card title="Tabs (arrow keys, Home, End; scrolls when too narrow)">
		<div class="stack">
			<Tabs tabs={sampleTabs} bind:value={sampleTab} ariaLabel="Sample tabs" />
			<small>Selected: {sampleTab}</small>
		</div>
	</Card>

	<Card title="Scope picker (one, or up to four)">
		<ScopePicker scopes={sampleScopes} bind:selected={oneScope} />
		<ScopePicker scopes={sampleScopes} bind:selected={someScopes} multiple />
	</Card>

	<Card title="Line chart (value and cost, scrub with mouse, touch or arrow keys)">
		<LineChart series={chartSeries} ariaLabel="Value and cost over time" onScrub={(i) => (scrubbed = i)} />
		<p><small>
			{scrubbed === null ? 'Not scrubbing' : `Point ${scrubbed + 1} of ${dates.length}: ${values[scrubbed]}`}
		</small></p>
	</Card>

	<Card title="Line chart, single point">
		<LineChart series={onePoint} ariaLabel="One statement" height={160} />
	</Card>

	<Card title="Line chart, empty">
		<LineChart series={[]} ariaLabel="Nothing yet" height={160} />
	</Card>

	<Card title="Line chart, band and reference line">
		<LineChart
			series={projectionSeries}
			band={projectionBand}
			reference={{ label: 'Goal', value: '75000.00' }}
			ariaLabel="A projected value with a band and a goal"
		/>
	</Card>

	<Card title="Ranked bars">
		<RankedBars rows={barRows} />
	</Card>

	<Card title="Bars that turn into a pie">
		<SegmentedControl
			ariaLabel="Shape"
			options={[
				{ value: 'bars', label: 'Bars' },
				{ value: 'pie', label: 'Pie' }
			]}
			bind:value={morphShape}
		/>
		<BarsPie rows={morphRows} shape={morphShape === 'pie' ? 'pie' : 'bars'} />
	</Card>

	<Card title="Bars to pie, held still">
		<!-- Each bar turns and bends into its slice. Half-way nothing may be twisted or thin. -->
		<div class="frames">
			{#each [0, 0.5, 1] as at (at)}
				<figure>
					<BarsPie rows={morphRows} shape="bars" {at} />
					<figcaption><code>t = {at}</code></figcaption>
				</figure>
			{/each}
		</div>
	</Card>

	<Card title="Pie (seven colours, a gap and Other)">
		<PieChart rows={pieRows} ariaLabel="Sample shares" />
	</Card>

	<Card title="Banner">
		<div class="stack">
			<Banner tone="info" title="Value as of 30.09.2026">All positions use the last statement.</Banner>
			<Banner tone="warn" title="Prices are 9 days old">
				Fetch again with <code>just fetch-market</code>.
			</Banner>
			<Banner tone="critical" title="2 sells do not match ING" />
		</div>
	</Card>

	<Card title="Empty state">
		<EmptyState title="No data yet">Run <code>just import</code>, then add your Depotauszüge.</EmptyState>
	</Card>

	<Card title="Data table">
		<DataTable caption="Sample holdings" {columns} {rows} rowKey={(row) => row.name}>
			{#snippet cell(row, column)}
				{#if column.key === 'name'}
					{row.name}
				{:else if column.key === 'value'}
					{row.value}
				{:else}
					<Delta amount={row.gain} percent={row.pct} />
				{/if}
			{/snippet}
		</DataTable>
	</Card>
</div>

<style>
	.guide {
		display: grid;
		gap: var(--space-5);
		max-width: var(--page-max);
		margin: 0 auto;
		padding: var(--space-5) var(--space-4);
	}
	header {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-3);
	}
	h1 {
		margin: 0;
		font-size: var(--text-xl);
	}
	.lede {
		margin: 0;
		color: var(--ink-2);
	}
	code {
		font-size: var(--text-sm);
		color: var(--ink-2);
	}
	small {
		color: var(--ink-3);
	}
	.frames {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(100%, 18rem), 1fr));
		gap: var(--space-5);
	}
	.frames figure {
		margin: 0;
		min-width: 0;
	}
	.stack {
		display: grid;
		gap: var(--space-4);
		justify-items: start;
	}
	.stack > :global(.banner) {
		justify-self: stretch;
	}
	.swatches {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(var(--swatch-col), 1fr));
		gap: var(--space-3);
		margin: 0;
		padding: 0;
		list-style: none;
	}
	.swatches li {
		display: flex;
		align-items: center;
		gap: var(--space-3);
	}
	.swatch {
		flex: none;
		width: var(--space-7);
		height: var(--space-7);
		border: var(--hairline) solid var(--line-strong);
		border-radius: var(--radius-sm);
	}
	.type-row {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		gap: var(--space-4);
		padding: var(--space-2) 0;
		border-bottom: var(--hairline) solid var(--line);
	}
	.type-row code {
		min-width: var(--space-8);
	}
	.spaces {
		display: grid;
		gap: var(--space-2);
	}
	.space-row {
		display: flex;
		align-items: center;
		gap: var(--space-3);
	}
	.space-row code {
		min-width: var(--space-8);
	}
	.space-bar {
		height: var(--space-3);
		background: var(--accent-line);
	}
	.radii {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-4);
		margin-top: var(--space-5);
	}
	.radius {
		display: grid;
		place-items: center;
		width: var(--space-8);
		height: var(--space-8);
		background: var(--surface-2);
		border: var(--hairline) solid var(--line-strong);
	}
	.tiles {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(var(--tile-col), 1fr));
		gap: var(--space-3);
	}
</style>
