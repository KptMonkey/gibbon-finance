<script lang="ts">
	import { onMount } from 'svelte';
	import Banner from '../components/ui/Banner.svelte';
	import Card from '../components/ui/Card.svelte';
	import EmptyState from '../components/ui/EmptyState.svelte';
	import { errorMessage, getStrategies, saveStrategies } from '../api';
	import type { StrategiesResponse, StrategyDefinition } from '../generated/api-types';
	import { messages } from '../i18n/i18n.svelte';
	import { decimal, HUNDRED_PCT, millionths, percentText, sum } from './percent';

	// A strategy as it is being typed. An ISIN is a member when it has a weight entry.
	interface Draft {
		// Empty until the first save.
		id: string;
		name: string;
		band: string;
		weights: Record<string, string>;
	}

	const t = $derived(messages());
	let server = $state<StrategiesResponse | null>(null);
	let drafts = $state<Draft[]>([]);
	let current = $state(0);
	// A file that cannot be read: no editor then, so nothing can be saved over it.
	let loadError = $state<string | null>(null);
	let saveError = $state<string | null>(null);
	let saved = $state(false);
	let busy = $state(false);

	const draft = $derived(drafts[current] ?? null);

	function toDraft(item: StrategyDefinition): Draft {
		return {
			id: item.id,
			name: item.name,
			band: item.band_pp,
			weights: Object.fromEntries(item.members.map((m) => [m.isin, m.target_pct]))
		};
	}

	onMount(async () => {
		try {
			server = await getStrategies();
			drafts = server.strategies.map(toDraft);
		} catch (error) {
			loadError = errorMessage(error);
		}
	});

	function total(item: Draft): bigint {
		return sum(Object.values(item.weights));
	}

	// What still stops a draft from being saved, or null.
	type Missing = 'name' | 'band' | 'noEtf' | 'weight' | 'sum';
	function missing(item: Draft): Missing | null {
		if (item.name.trim() === '') return 'name';
		if (decimal(item.band) === null) return 'band';
		const weights = Object.values(item.weights);
		if (weights.length === 0) return 'noEtf';
		if (weights.some((text) => millionths(text) === 0n)) return 'weight';
		if (total(item) !== HUNDRED_PCT) return 'sum';
		return null;
	}
	const blocking = $derived(
		drafts.map((item) => ({ item, reason: missing(item) })).find((entry) => entry.reason !== null)
	);

	function newId(name: string, taken: string[]): string {
		const slug =
			name
				.toLowerCase()
				.normalize('NFKD')
				.replace(/\p{M}/gu, '')
				.replace(/[^a-z0-9]+/g, '-')
				.replace(/^-+|-+$/g, '')
				.slice(0, 36) || 'strategy';
		let id = slug;
		for (let n = 2; taken.includes(id); n += 1) id = `${slug}-${n}`;
		return id;
	}

	function definitions(items: Draft[]): StrategyDefinition[] {
		const taken = items.map((item) => item.id).filter((id) => id !== '');
		return items.map((item) => {
			let id = item.id;
			if (id === '') {
				id = newId(item.name, taken);
				taken.push(id);
			}
			return {
				id,
				name: item.name.trim(),
				band_pp: decimal(item.band) ?? item.band,
				members: Object.entries(item.weights).map(([isin, text]) => ({
					isin,
					target_pct: decimal(text) ?? text
				}))
			};
		});
	}

	async function put(strategies: StrategyDefinition[]): Promise<boolean> {
		busy = true;
		saveError = null;
		saved = false;
		try {
			server = await saveStrategies({ strategies });
			return true;
		} catch (error) {
			saveError = errorMessage(error);
			return false;
		} finally {
			busy = false;
		}
	}

	async function save() {
		if (await put(definitions(drafts))) {
			drafts = server?.strategies.map(toDraft) ?? [];
			saved = true;
		}
	}

	function add() {
		drafts.push({ id: '', name: '', band: '5', weights: {} });
		current = drafts.length - 1;
		saved = false;
	}

	// A saved strategy is deleted on the server at once; unsaved edits of the others stay.
	async function remove(item: Draft) {
		if (item.id !== '') {
			if (!confirm(t.strategiesEditor.confirmRemove(item.name))) return;
			const rest = (server?.strategies ?? []).filter((other) => other.id !== item.id);
			if (!(await put(rest))) return;
		}
		drafts = drafts.filter((other) => other !== item);
		current = 0;
	}

	function toggle(item: Draft, isin: string, ticked: boolean) {
		if (ticked) item.weights[isin] = '';
		else delete item.weights[isin];
		saved = false;
	}
</script>

{#if loadError !== null}
	<Banner tone="critical" title={t.strategiesEditor.loadFailed}>
		{loadError}. {t.editor.fixBefore} <code>data/strategies.json</code>{t.editor.fixAfter}
	</Banner>
{:else if server === null}
	<p role="status" class="editor-note">{t.editor.loading}</p>
{:else}
	{#if server.problems.length > 0}
		<Banner tone="warn" title={t.strategiesEditor.needsChange}>
			{server.problems.join('; ')}. {t.strategiesEditor.untick}
		</Banner>
	{/if}

	<!-- No typing while saving: the answer replaces the drafts. -->
	<div inert={busy}>
		<Card title={t.strategiesEditor.title}>
			<div class="list">
				{#each drafts as item, i (i)}
					<button type="button" class="pill-button pick" aria-pressed={i === current} onclick={() => (current = i)}>
						{item.name.trim() || t.strategiesEditor.unnamed}
					</button>
				{/each}
				<button type="button" class="pill-button pick add" onclick={add} disabled={busy}>
					{t.strategiesEditor.add}
				</button>
			</div>

			{#if draft === null}
				<EmptyState title={t.strategiesEditor.emptyTitle}>
					{t.strategiesEditor.emptyBody}
				</EmptyState>
			{:else}
				<div class="fields">
					<label>
						<span>{t.strategiesEditor.name}</span>
						<input type="text" maxlength="40" bind:value={draft.name} oninput={() => (saved = false)} />
					</label>
					<label>
						<span>{t.strategiesEditor.band}</span>
						<input
							type="text"
							inputmode="decimal"
							bind:value={draft.band}
							oninput={() => (saved = false)}
						/>
					</label>
				</div>

				{#if server.candidates.length === 0}
					<EmptyState title={t.strategiesEditor.noCandidates}>
						{t.strategiesEditor.candidateBefore} <code>asset_class</code> <code>ETF</code>
						{t.strategiesEditor.candidateIn}
						<code>data/securities.csv</code>{t.strategiesEditor.candidateAfter}
					</EmptyState>
				{:else}
					<ul class="candidates">
						{#each server.candidates as candidate (candidate.isin)}
							{@const ticked = candidate.isin in draft.weights}
							{@const other = drafts.find((d) => d !== draft && candidate.isin in d.weights)}
							<li>
								<label class="check">
									<input
										type="checkbox"
										checked={ticked}
										disabled={!ticked && other !== undefined}
										onchange={(event) => toggle(draft, candidate.isin, event.currentTarget.checked)}
									/>
									<span>
										{candidate.name}
										<small>
											{candidate.isin}
											{#if other !== undefined}
												{other.name.trim()
													? t.strategiesEditor.inStrategy(other.name.trim())
													: t.strategiesEditor.inAnother}
											{/if}
											{#if !candidate.held}{t.editor.notHeld}{/if}
										</small>
										{#if candidate.problem !== null}
											<small class="problem">⚠ {t.strategiesEditor.problems[candidate.problem]}</small>
										{/if}
									</span>
								</label>
								{#if ticked}
									<label class="weight">
										<span class="sr-only">{t.strategiesEditor.weightOf(candidate.name)}</span>
										<input
											type="text"
											inputmode="decimal"
											bind:value={draft.weights[candidate.isin]}
											oninput={() => (saved = false)}
										/>
										<span aria-hidden="true">%</span>
									</label>
								{/if}
							</li>
						{/each}
					</ul>
					<p class="total" aria-live="polite">
						{t.strategiesEditor.total(percentText(total(draft)))}{total(draft) === HUNDRED_PCT
							? ' ✓'
							: ''}
					</p>
				{/if}
			{/if}

			{#if saveError !== null}
				<div class="error">
					<Banner tone="critical" title={t.editor.notSaved}>{saveError}</Banner>
				</div>
			{/if}

			<div class="editor-actions">
				<button type="button" class="pill-button primary" onclick={save} disabled={busy || blocking !== undefined}>
					{t.editor.save}
				</button>
				{#if draft !== null}
					<button class="pill-button" type="button" onclick={() => remove(draft)} disabled={busy}>
						{t.strategiesEditor.remove}
					</button>
				{/if}
				<span class="editor-note" role="status">
					{#if blocking !== undefined && blocking.reason !== null}
						{t.strategiesEditor.missing[blocking.reason](
							blocking.item.name.trim() || t.strategiesEditor.unnamed
						)}
					{:else if saved}
						{t.editor.saved}
					{/if}
				</span>
			</div>
		</Card>
	</div>
{/if}

<style>
	.list,
	.list {
		margin-bottom: var(--space-4);
	}
	.pick[aria-pressed='true'] {
		border-color: var(--accent);
		background: var(--accent);
		color: var(--on-accent);
	}
	.add {
		border-style: dashed;
	}
	.fields {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr));
		gap: var(--space-3);
		margin-bottom: var(--space-4);
	}
	.fields label span {
		display: block;
		font-size: var(--text-sm);
		color: var(--ink-2);
	}
	input[type='text'] {
		min-height: var(--touch-min);
		width: 100%;
		padding: var(--space-2) var(--space-3);
		border: var(--hairline) solid var(--line-strong);
		border-radius: var(--radius-sm);
		background: var(--surface-1);
		font: inherit;
		color: var(--ink);
	}
	.candidates {
		margin: 0;
		padding: 0;
		list-style: none;
	}
	li {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-2) var(--space-4);
		padding: var(--space-2) 0;
		border-bottom: var(--hairline) solid var(--line);
	}
	.check {
		display: flex;
		align-items: center;
		gap: var(--space-3);
		min-height: var(--touch-min);
		min-width: 0;
	}
	small {
		display: block;
		font-size: var(--text-sm);
		color: var(--ink-2);
	}
	.problem {
		color: var(--warn);
	}
	.weight {
		display: flex;
		align-items: center;
		gap: var(--space-2);
	}
	.weight input {
		width: 7rem;
		text-align: end;
	}
	.total {
		margin: var(--space-3) 0 0;
		text-align: end;
		font-weight: var(--weight-bold);
		font-variant-numeric: tabular-nums;
	}
	.error {
		margin-top: var(--space-4);
	}
</style>
