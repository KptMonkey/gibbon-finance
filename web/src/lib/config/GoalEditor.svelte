<script lang="ts">
	import { onMount } from 'svelte';
	import Banner from '../components/ui/Banner.svelte';
	import Card from '../components/ui/Card.svelte';
	import { errorMessage, getGoal, goalImageUrl, saveGoal, uploadGoalImage } from '../api';
	import type { GoalResponse } from '../generated/api-types';
	import { messages } from '../i18n/i18n.svelte';

	const t = $derived(messages());

	// The server's limits, checked here only to say what is wrong before sending.
	const MAX_IMAGES = 20;
	const MAX_BYTES = 5 * 1024 * 1024;
	// MIN_TARGET, MAX_TARGET and MAX_MONTHLY in src/gibbon_finance/goals/config.py.
	const MIN_TARGET = 0.01;
	const MAX_TARGET = 1_000_000_000_000;
	const MAX_MONTHLY = 10_000_000;
	const TYPES = ['image/png', 'image/jpeg', 'image/webp'];
	// At most two decimals, so "150.000" typed for 150000 is refused instead of read as 150.
	const MONEY = /^\d{1,13}(\.\d{1,2})?$/;
	const PERCENT = /^-?\d{1,3}(\.\d{1,6})?$/;

	// The goal as it is being typed.
	let target = $state('');
	let targetDate = $state('');
	let rate = $state('');
	let monthly = $state('0');
	let years = $state('20');
	let inflation = $state('');
	let images = $state<string[]>([]);

	let loaded = $state(false);
	// A file that cannot be read: no editor then, so nothing can be saved over it.
	let loadError = $state<string | null>(null);
	let saveError = $state<string | null>(null);
	// Kept as what went wrong, not as a sentence, so it follows the language.
	type UploadError =
		| { file: string; code: 'tooMany' | 'wrongFile' }
		| { file: string; message: string };
	let uploadErrors = $state<UploadError[]>([]);
	let uploading = $state(false);
	let saved = $state(false);
	let busy = $state(false);

	function load({ goal }: GoalResponse) {
		if (goal !== null) {
			target = goal.target;
			targetDate = goal.target_date ?? '';
			rate = goal.rate_pct ?? '';
			monthly = goal.monthly;
			years = String(goal.years);
			inflation = goal.inflation_pct ?? '';
			images = [...goal.images];
		}
		loaded = true;
	}

	onMount(async () => {
		try {
			load(await getGoal());
		} catch (error) {
			loadError = errorMessage(error);
		}
	});

	// A comma is accepted as the decimal sign.
	function typed(text: string): string {
		return text.trim().replace(',', '.');
	}

	function within(text: string, pattern: RegExp, ok: (value: number) => boolean): boolean {
		return pattern.test(typed(text)) && ok(Number(typed(text)));
	}

	// What still stops the goal from being saved, or null.
	const missing = $derived.by(() => {
		if (!within(target, MONEY, (v) => v >= MIN_TARGET && v <= MAX_TARGET)) return 'target';
		if (typed(monthly) !== '' && !within(monthly, MONEY, (v) => v >= 0 && v <= MAX_MONTHLY)) {
			return 'monthly';
		}
		if (typed(rate) !== '' && !within(rate, PERCENT, (v) => v > -100 && v <= 100)) return 'rate';
		if (years.trim() !== '' && !within(years, /^\d{1,2}$/, (v) => v >= 1 && v <= 50)) {
			return 'years';
		}
		if (typed(inflation) !== '' && !within(inflation, PERCENT, (v) => v >= 0 && v < 100)) {
			return 'inflation';
		}
		return null;
	});

	function uploadSentence(error: UploadError): string {
		if ('message' in error) return `${error.file}: ${error.message}`;
		return error.code === 'tooMany'
			? t.goalEditor.tooMany(error.file, MAX_IMAGES)
			: t.goalEditor.wrongFile(error.file);
	}

	// The share of the target from which picture `i` shows.
	function from(i: number): number {
		return images.length === 1 ? 0 : Math.round((i * 100) / (images.length - 1));
	}

	function move(i: number, by: -1 | 1) {
		[images[i], images[i + by]] = [images[i + by], images[i]];
		saved = false;
	}

	function remove(i: number) {
		images.splice(i, 1);
		saved = false;
	}

	// One after the other, so they are listed in the order they were chosen.
	async function upload(event: Event & { currentTarget: HTMLInputElement }) {
		const input = event.currentTarget;
		const files = [...(input.files ?? [])];
		// So the same file can be chosen again.
		input.value = '';
		uploading = true;
		uploadErrors = [];
		saved = false;
		for (const file of files) {
			if (images.length >= MAX_IMAGES) {
				uploadErrors.push({ file: file.name, code: 'tooMany' });
			} else if (!TYPES.includes(file.type) || file.size > MAX_BYTES) {
				uploadErrors.push({ file: file.name, code: 'wrongFile' });
			} else {
				try {
					images.push((await uploadGoalImage(file)).name);
				} catch (error) {
					uploadErrors.push({ file: file.name, message: errorMessage(error) });
				}
			}
		}
		uploading = false;
	}

	async function save(event: SubmitEvent) {
		event.preventDefault();
		if (busy || uploading || missing !== null) return;
		busy = true;
		saveError = null;
		saved = false;
		try {
			load(
				await saveGoal({
					target: typed(target),
					target_date: targetDate || null,
					rate_pct: typed(rate) || null,
					monthly: typed(monthly) || '0',
					years: Number(years.trim() || '20'),
					inflation_pct: typed(inflation) || null,
					images: [...images]
				})
			);
			uploadErrors = [];
			saved = true;
		} catch (error) {
			saveError = errorMessage(error);
		} finally {
			busy = false;
		}
	}
</script>

{#if loadError !== null}
	<Banner tone="critical" title={t.goalEditor.loadFailed}>
		{loadError}. {t.editor.fixBefore} <code>data/goal.json</code>{t.editor.fixAfter}
	</Banner>
{:else if !loaded}
	<p role="status" class="editor-note">{t.editor.loading}</p>
{:else}
	<!-- No typing while saving: the answer replaces the inputs. -->
	<div inert={busy}>
		<Card title={t.goal.title}>
			<form onsubmit={save} oninput={() => (saved = false)}>
				<div class="fields">
					<label>
						<span>{t.goalEditor.target}</span>
						<input type="text" inputmode="decimal" required bind:value={target} />
					</label>
					<label>
						<span>{t.goalEditor.targetDate}</span>
						<input type="date" bind:value={targetDate} />
					</label>
					<label>
						<span>{t.goalEditor.monthly}</span>
						<input type="text" inputmode="decimal" bind:value={monthly} />
					</label>
					<label>
						<span>{t.goalEditor.rate}</span>
						<input type="text" bind:value={rate} placeholder={t.goalEditor.ratePlaceholder} />
					</label>
					<label>
						<span>{t.goalEditor.years}</span>
						<input type="text" inputmode="numeric" bind:value={years} />
					</label>
					<label>
						<span>{t.goalEditor.inflation}</span>
						<input type="text" inputmode="decimal" bind:value={inflation} />
					</label>
				</div>

				<fieldset>
					<legend>{t.goalEditor.pictures}</legend>
					<p class="editor-note">{t.goalEditor.picturesNote}</p>
					{#if images.length === 0}
						<p class="editor-note">{t.goalEditor.noPictures}</p>
					{:else}
						<ol>
							{#each images as name, i (name)}
								<li>
									<img src={goalImageUrl(name)} alt={t.goalEditor.picture(i + 1)} />
									<span class="from">{t.goalEditor.from(from(i))}</span>
									<button
										type="button"
										class="pill-button"
										aria-label={t.goalEditor.moveUp(i + 1)}
										disabled={i === 0}
										onclick={() => move(i, -1)}
									>
										↑
									</button>
									<button
										type="button"
										class="pill-button"
										aria-label={t.goalEditor.moveDown(i + 1)}
										disabled={i === images.length - 1}
										onclick={() => move(i, 1)}
									>
										↓
									</button>
									<button
										type="button"
										class="pill-button"
										aria-label={t.goalEditor.removePicture(i + 1)}
										onclick={() => remove(i)}
									>
										{t.goalEditor.remove}
									</button>
								</li>
							{/each}
						</ol>
					{/if}
					<label>
						<span>{t.goalEditor.add(MAX_IMAGES)}</span>
						<input
							type="file"
							accept={TYPES.join(',')}
							multiple
							disabled={uploading || images.length >= MAX_IMAGES}
							onchange={upload}
						/>
					</label>
					<p class="editor-note" role="status">{uploading ? t.goalEditor.uploading : ''}</p>
					{#if uploadErrors.length > 0}
						<Banner tone="critical" title={t.goalEditor.notUploaded}>
							{#each uploadErrors as error, i (i)}<div>{uploadSentence(error)}</div>{/each}
						</Banner>
					{/if}
				</fieldset>

				{#if saveError !== null}
					<Banner tone="critical" title={t.editor.notSaved}>{saveError}</Banner>
				{/if}

				<div class="editor-actions">
					<button type="submit" class="pill-button primary" disabled={busy || uploading || missing !== null}>
						{t.editor.save}
					</button>
					<span class="editor-note" role="status">
						{#if missing !== null}
							{t.goalEditor.missing[missing]}
						{:else if saved}
							{t.editor.saved}
						{/if}
					</span>
				</div>
			</form>
		</Card>
	</div>
{/if}

<style>
	.fields {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr));
		gap: var(--space-4);
		margin-bottom: var(--space-5);
	}
	label {
		display: block;
		min-width: 0;
	}
	label span {
		display: block;
		font-size: var(--text-sm);
		color: var(--ink-2);
	}
	input {
		box-sizing: border-box;
		width: 100%;
		min-height: var(--touch-min);
		min-width: 0;
		padding: var(--space-2) var(--space-3);
		border: var(--hairline) solid var(--line-strong);
		border-radius: var(--radius-sm);
		background: var(--surface-1);
		font: inherit;
		color: var(--ink);
	}
	fieldset {
		margin: 0;
		padding: 0;
		border: 0;
		min-width: 0;
	}
	legend {
		padding: 0;
		font-weight: var(--weight-bold);
	}
	ol {
		margin: 0 0 var(--space-4);
		padding: 0;
		list-style: none;
	}
	li {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
		margin-bottom: var(--space-2);
	}
	img {
		width: 4rem;
		height: 4rem;
		object-fit: contain;
		border-radius: var(--radius-sm);
	}
	.from {
		min-width: 6rem;
		font-size: var(--text-sm);
		font-variant-numeric: tabular-nums;
	}
</style>
