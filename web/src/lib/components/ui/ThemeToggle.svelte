<script lang="ts">
	import { messages } from '../../i18n/i18n.svelte';
	import SegmentedControl from './SegmentedControl.svelte';

	let { plain = false }: { plain?: boolean } = $props();
	const t = $derived(messages());

	const KEY = 'gibbon-finance-theme';
	type Theme = 'light' | 'system' | 'dark';

	function read(): Theme {
		try {
			const saved = localStorage.getItem(KEY);
			return saved === 'light' || saved === 'dark' ? saved : 'system';
		} catch {
			return 'system';
		}
	}

	// System means: no attribute, so the media query in tokens.css decides.
	function apply(theme: Theme) {
		try {
			if (theme === 'system') {
				localStorage.removeItem(KEY);
				document.documentElement.removeAttribute('data-theme');
			} else {
				localStorage.setItem(KEY, theme);
				document.documentElement.setAttribute('data-theme', theme);
			}
		} catch {
			// Private window or blocked storage: the choice still applies to this page.
			if (theme === 'system') {
				document.documentElement.removeAttribute('data-theme');
			} else {
				document.documentElement.setAttribute('data-theme', theme);
			}
		}
	}

	let theme = $state<Theme>(read());
</script>

<SegmentedControl
	{plain}
	ariaLabel={t.theme.ariaLabel}
	options={[
		{ value: 'light', label: t.theme.light },
		{ value: 'system', label: t.theme.system },
		{ value: 'dark', label: t.theme.dark }
	]}
	bind:value={theme}
	onchange={(value) => apply(value as Theme)}
/>
