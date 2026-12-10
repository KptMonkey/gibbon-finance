// Percentages as they are typed in the config editors. This is the one place the UI adds
// numbers: feedback while typing, in whole millionths so there is no float error. The server
// checks every sum again.

const MILLION = 1_000_000n;
export const HUNDRED_PCT = 100n * MILLION;

// "33,33" or "33.33" -> "33.33"; null for anything else.
export function decimal(text: string): string | null {
	const value = text.trim().replace(',', '.');
	return /^\d{1,3}(\.\d{1,6})?$/.test(value) ? value : null;
}

// 0 for what cannot be read.
export function millionths(text: string): bigint {
	const [whole, fraction = ''] = (decimal(text) ?? '0').split('.');
	return BigInt(whole) * MILLION + BigInt(fraction.padEnd(6, '0'));
}

export function sum(texts: string[]): bigint {
	return texts.reduce((total, text) => total + millionths(text), 0n);
}

export function percentText(value: bigint): string {
	const fraction = String(value % MILLION)
		.padStart(6, '0')
		.replace(/0+$/, '');
	return `${value / MILLION}${fraction ? `,${fraction}` : ''}`;
}
