<script lang="ts">
	import { onMount } from 'svelte';
	import Banner from '../components/ui/Banner.svelte';
	import Card from '../components/ui/Card.svelte';
	import EmptyState from '../components/ui/EmptyState.svelte';
	import { errorMessage, getExposure, saveExposure } from '../api';
	import type { ExposureResponse, FundExposure } from '../generated/api-types';
	import { messages } from '../i18n/i18n.svelte';
	import { sectorLabel } from '../i18n/labels';
	import { decimal, HUNDRED_PCT, millionths, percentText, sum } from './percent';

	interface Row {
		// Only to keep the inputs apart while rows are added and removed.
		key: number;
		name: string;
		pct: string;
	}

	// One ETF's data as it is being typed.
	interface Draft {
		asOf: string;
		countries: Row[];
		sectors: Row[];
	}

	type Kind = 'countries' | 'sectors';
	const kinds: Kind[] = ['countries', 'sectors'];
	const t = $derived(messages());

	let server = $state<ExposureResponse | null>(null);
	let drafts = $state<Record<string, Draft>>({});
	let picked = $state('');
	// A file that cannot be read: no editor then, so nothing can be saved over it.
	let loadError = $state<string | null>(null);
	let saveError = $state<string | null>(null);
	let saved = $state(false);
	let busy = $state(false);
	let nextKey = 0;

	const candidate = $derived(
		server?.candidates.find((item) => item.isin === picked) ?? server?.candidates[0] ?? null
	);
	const draft = $derived(candidate === null ? null : (drafts[candidate.isin] ?? null));

	// Names already typed anywhere, so one country is not spelled two ways.
	const countryNames = $derived(
		[
			...new Set(
				Object.values(drafts).flatMap((item) => item.countries.map((row) => row.name.trim()))
			)
		]
			.filter((name) => name !== '')
			.sort()
	);

	function rows(shares: FundExposure['countries']): Row[] {
		return shares.map((share) => ({ key: nextKey++, name: share.name, pct: share.pct }));
	}

	function load(response: ExposureResponse) {
		// The drafts first: every candidate must have one as soon as it is listed.
		drafts = Object.fromEntries(
			response.candidates.map((item) => {
				const fund = response.funds.find((other) => other.isin === item.isin);
				return [
					item.isin,
					{
						asOf: fund?.as_of ?? '',
						countries: rows(fund?.countries ?? []),
						sectors: rows(fund?.sectors ?? [])
					}
				];
			})
		);
		server = response;
	}

	onMount(async () => {
		try {
			load(await getExposure());
		} catch (error) {
			loadError = errorMessage(error);
		}
	});

	function total(list: Row[]): bigint {
		return sum(list.map((row) => row.pct));
	}

	function empty(item: Draft): boolean {
		return item.countries.length === 0 && item.sectors.length === 0;
	}

	// What still stops a draft from being saved, or null. A draft without rows is not saved.
	type Missing =
		| { code: 'date' }
		| { code: 'noName' | 'noShare' | 'twice' | 'over'; kind: Kind };
	function missing(item: Draft): Missing | null {
		if (empty(item)) return null;
		if (item.asOf === '') return { code: 'date' };
		for (const kind of kinds) {
			const list = item[kind];
			if (list.some((row) => row.name.trim() === '')) return { code: 'noName', kind };
			if (list.some((row) => millionths(row.pct) === 0n)) return { code: 'noShare', kind };
			const names = new Set(list.map((row) => row.name.trim().toLowerCase()));
			if (names.size !== list.length) return { code: 'twice', kind };
			if (total(list) > HUNDRED_PCT) return { code: 'over', kind };
		}
		return null;
	}

	function sentence(reason: Missing, name: string): string {
		return reason.code === 'date'
			? t.exposureEditor.missingDate(name)
			: t.exposureEditor[reason.kind].missing[reason.code](name);
	}

	// The name of a row for its labels: a sector by its translation, a country as typed.
	function shownName(kind: Kind, name: string): string {
		return kind === 'sectors' ? sectorLabel(name, t) : name;
	}

	const blocking = $derived(
		(server?.candidates ?? [])
			.map((item) => ({ item, reason: missing(drafts[item.isin]) }))
			.find((entry) => entry.reason !== null)
	);

	function shares(list: Row[]) {
		return list.map((row) => ({ name: row.name.trim(), pct: decimal(row.pct) ?? row.pct }));
	}

	async function save() {
		busy = true;
		saveError = null;
		saved = false;
		const funds = (server?.candidates ?? [])
			.filter((item) => !empty(drafts[item.isin]))
			.map((item) => {
				const entry = drafts[item.isin];
				return {
					isin: item.isin,
					as_of: entry.asOf,
					countries: shares(entry.countries),
					sectors: shares(entry.sectors)
				};
			});
		try {
			load(await saveExposure({ funds }));
			saved = true;
		} catch (error) {
			saveError = errorMessage(error);
		} finally {
			busy = false;
		}
	}

	function add(list: Row[]) {
		list.push({ key: nextKey++, name: '', pct: '' });
		saved = false;
	}

	function remove(list: Row[], row: Row) {
		list.splice(list.indexOf(row), 1);
		saved = false;
	}
</script>

{#if loadError !== null}
	<Banner tone="critical" title={t.exposureEditor.loadFailed}>
		{loadError}. {t.editor.fixBefore} <code>data/exposure.json</code>{t.editor.fixAfter}
	</Banner>
{:else if server === null}
	<p role="status" class="editor-note">{t.editor.loading}</p>
{:else}
	<!-- No typing while saving: the answer replaces the drafts. -->
	<div inert={busy}>
		<Card title={t.config.tabs.exposure}>
			{#if candidate === null || draft === null}
				<EmptyState title={t.exposureEditor.emptyTitle}>
					{t.exposureEditor.emptyBefore} <code>asset_class</code> <code>ETF</code>
					{t.exposureEditor.emptyIn}
					<code>data/securities.csv</code>{t.exposureEditor.emptyAfter}
				</EmptyState>
			{:else}
				<p class="editor-note">{t.exposureEditor.intro}</p>
				<div class="list">
					{#each server.candidates as item (item.isin)}
						<button
							type="button"
							class="pill-button pick"
							aria-pressed={item.isin === candidate.isin}
							onclick={() => (picked = item.isin)}
						>
							{item.name}{empty(drafts[item.isin]) ? '' : ' ✓'}
						</button>
					{/each}
				</div>

				<p class="editor-note">{candidate.isin}{candidate.held ? '' : ` ${t.editor.notHeld}`}</p>
				<label class="date">
					<span>{t.exposureEditor.date}</span>
					<input type="date" bind:value={draft.asOf} oninput={() => (saved = false)} />
				</label>

				<div class="columns">
					{#each kinds as kind (kind)}
						{@const words = t.exposureEditor[kind]}
						<fieldset>
							<legend>{words.title}</legend>
							{#each draft[kind] as row (row.key)}
								<div class="row">
									{#if kind === 'sectors'}
										<select
											aria-label={words.input}
											bind:value={row.name}
											onchange={() => (saved = false)}
										>
											<option value="" disabled>{t.exposureEditor.pickSector}</option>
											<!-- The value stays the server's name; only the text is translated. -->
											{#each server.sector_names as name (name)}<option value={name}
													>{sectorLabel(name, t)}</option
												>{/each}
										</select>
									{:else}
										<input
											type="text"
											maxlength="40"
											list="country-names"
											aria-label={words.input}
											placeholder={words.input}
											bind:value={row.name}
											oninput={() => (saved = false)}
										/>
									{/if}
									<input
										type="text"
										inputmode="decimal"
										class="pct"
										aria-label={words.shareOf(shownName(kind, row.name))}
										bind:value={row.pct}
										oninput={() => (saved = false)}
									/>
									<span aria-hidden="true">%</span>
									<button
										type="button"
										class="pill-button"
										aria-label={words.remove(shownName(kind, row.name))}
										onclick={() => remove(draft[kind], row)}
									>
										✕
									</button>
								</div>
							{/each}
							<button type="button" class="pill-button add" onclick={() => add(draft[kind])}>{words.add}</button>
							<p class="total" class:over={total(draft[kind]) > HUNDRED_PCT} aria-live="polite">
								{#if draft[kind].length === 0}
									{t.exposureEditor.notEntered}
								{:else if total(draft[kind]) > HUNDRED_PCT}
									{t.exposureEditor.tooMuch(percentText(total(draft[kind])))}
								{:else}
									{t.exposureEditor.entered(percentText(total(draft[kind])))}
								{/if}
							</p>
						</fieldset>
					{/each}
				</div>
				<datalist id="country-names">
					{#each countryNames as name (name)}<option value={name}></option>{/each}
				</datalist>

				{#if saveError !== null}
					<Banner tone="critical" title={t.editor.notSaved}>{saveError}</Banner>
				{/if}

				<div class="editor-actions">
					<button
						type="button"
						class="pill-button primary"
						onclick={save}
						disabled={busy || blocking !== undefined}
					>
						{t.editor.save}
					</button>
					<span class="editor-note" role="status">
						{#if blocking !== undefined && blocking.reason !== null}
							{sentence(blocking.reason, blocking.item.name)}
						{:else if saved}
							{t.editor.saved}
						{/if}
					</span>
				</div>
			{/if}
		</Card>
	</div>
{/if}

<style>
	.list,
	.pick[aria-pressed='true'] {
		border-color: var(--accent);
		background: var(--accent);
		color: var(--on-accent);
	}
	.add {
		border-style: dashed;
	}
	input,
	select {
		min-height: var(--touch-min);
		min-width: 0;
		padding: var(--space-2) var(--space-3);
		border: var(--hairline) solid var(--line-strong);
		border-radius: var(--radius-sm);
		background: var(--surface-1);
		font: inherit;
		color: var(--ink);
	}
	.date {
		display: inline-block;
		margin-bottom: var(--space-4);
	}
	.date span {
		display: block;
		font-size: var(--text-sm);
		color: var(--ink-2);
	}
	.columns {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(100%, 20rem), 1fr));
		gap: var(--space-5);
		margin-bottom: var(--space-4);
	}
	fieldset {
		margin: 0;
		padding: 0;
		border: 0;
		min-width: 0;
	}
	legend {
		margin-bottom: var(--space-2);
		padding: 0;
		font-weight: var(--weight-bold);
	}
	.row {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		margin-bottom: var(--space-2);
	}
	.row select,
	.row input:not(.pct) {
		flex: 1;
	}
	.pct {
		width: 5.5rem;
		text-align: end;
	}
	.total {
		margin: var(--space-2) 0 0;
		font-size: var(--text-sm);
		color: var(--ink-2);
		font-variant-numeric: tabular-nums;
	}
	.total.over {
		color: var(--warn);
	}
</style>
