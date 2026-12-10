import type { DistributionRow } from '../../generated/api-types';

export type SliceKind = DistributionRow['kind'];

// The colour of a part of a whole, the same for every chart that shows parts. The order of the
// rows picks it and a colour is never reused: "Other" is grey, as is anything past the seventh.
export function tone(kind: SliceKind, index: number): string {
	if (kind === 'no_data') return 'none';
	if (kind === 'other' || index >= 7) return 'other';
	return `series-${index + 1}`;
}
