import { de } from './de';
import { en, type Messages } from './en';

export type Language = 'en' | 'de';

// Each language under its own name, so a reader finds theirs.
export const languages: { value: Language; label: string }[] = [
	{ value: 'en', label: 'English' },
	{ value: 'de', label: 'Deutsch' }
];

const KEY = 'gibbon-finance-language';
const dictionaries: Record<Language, Messages> = { en, de };

function read(): Language {
	try {
		return localStorage.getItem(KEY) === 'de' ? 'de' : 'en';
	} catch {
		return 'en';
	}
}

let current = $state<Language>(read());

export function language(): Language {
	return current;
}

/** The text of the current language. Read it in a `$derived`, so it follows a change. */
export function messages(): Messages {
	return dictionaries[current];
}

export function setLanguage(next: Language) {
	current = next;
	try {
		localStorage.setItem(KEY, next);
	} catch {
		// Private window or blocked storage: the choice still applies to this page.
	}
}
