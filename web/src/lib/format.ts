// Display only. Money arrives as strings from the API and is never used for arithmetic here.

// Keeps the printed decimal places (at least 2): "45.005" -> 3, "900.10" -> 2.
function decimalPlaces(value: string): number {
	const dot = value.indexOf('.');
	return dot === -1 ? 0 : value.length - dot - 1;
}

export function formatAmount(value: string | null | undefined, currency?: string): string {
	if (value === null || value === undefined) {
		return '–';
	}
	const digits = Math.max(2, decimalPlaces(value));
	const options: Intl.NumberFormatOptions = {
		minimumFractionDigits: digits,
		maximumFractionDigits: digits
	};
	if (currency) {
		options.style = 'currency';
		options.currency = currency;
	}
	return new Intl.NumberFormat('de-DE', options).format(Number(value));
}

// ISO date from the API (yyyy-mm-dd) to the German display format (dd.mm.yyyy).
export function formatDate(iso: string): string {
	const [year, month, day] = iso.split('-');
	return `${day}.${month}.${year}`;
}

export type Direction = 'gain' | 'loss' | 'zero';

// Read from the string, not from arithmetic: "-12.50" is a loss, "0.00" and "-0.00" are zero.
export function direction(value: string): Direction {
	if (/^-?0+(\.0+)?$/.test(value)) {
		return 'zero';
	}
	return value.startsWith('-') ? 'loss' : 'gain';
}

// The colour class of a signed figure, or none for a missing one.
export function tone(value: string | null | undefined): string {
	return value == null ? '' : direction(value);
}

function magnitude(value: string): string {
	return value.startsWith('-') ? value.slice(1) : value;
}

// "+25.456,78 €", "−25.456,78 €" (a real minus sign), or "0,00 €" for zero.
export function formatSigned(value: string, currency?: string): string {
	const text = formatAmount(magnitude(value), currency);
	switch (direction(value)) {
		case 'gain':
			return `+${text}`;
		case 'loss':
			return `−${text}`;
		default:
			return text;
	}
}

// "25,98 %". With signed, a gain gets "+" and a loss gets "−", as formatSigned does.
export function formatPercent(value: string | null | undefined, signed = false): string {
	if (value === null || value === undefined) {
		return '–';
	}
	const text = `${formatAmount(magnitude(value))} %`;
	if (!signed) {
		return value.startsWith('-') ? `−${text}` : text;
	}
	switch (direction(value)) {
		case 'gain':
			return `+${text}`;
		case 'loss':
			return `−${text}`;
		default:
			return text;
	}
}

// A quantity keeps its printed places and has no currency: "8.8521" -> "8,8521", "80" -> "80".
export function formatQuantity(value: string): string {
	const places = decimalPlaces(value);
	return new Intl.NumberFormat('de-DE', {
		minimumFractionDigits: places,
		maximumFractionDigits: places
	}).format(Number(value));
}
