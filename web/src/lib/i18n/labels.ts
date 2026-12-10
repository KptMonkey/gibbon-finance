// Labels the server sends as text for its own rows, translated by their code. A label that is the
// user's own text is shown as sent.
import type { DistributionRow, ScopeInfo } from '../generated/api-types';
import type { Messages } from './en';

/** The two built-in scopes are translated; a strategy keeps its own name. */
export function scopeLabel(scope: ScopeInfo, t: Messages): string {
	switch (scope.kind) {
		case 'depot':
			return t.scopes.depot;
		case 'no_stocks':
			return t.scopes.noStocks;
		case 'strategy':
			return scope.label;
	}
}

/** The scopes as `ScopePicker` takes them. */
export function scopeChoices(scopes: ScopeInfo[], t: Messages): { id: string; label: string }[] {
	return scopes.map((scope) => ({ id: scope.id, label: scopeLabel(scope, t) }));
}

/** A name of the server's fixed sector list; any other text as it is. */
export function sectorLabel(name: string, t: Messages): string {
	return Object.hasOwn(t.sectors, name) ? t.sectors[name as keyof Messages['sectors']] : name;
}

/** With `sector`, a row of its own is a name of the sector list. */
export function sliceLabel(
	row: Pick<DistributionRow, 'label' | 'kind' | 'count'>,
	t: Messages,
	{ sector = false }: { sector?: boolean } = {}
): string {
	switch (row.kind) {
		case 'unclassified':
			return t.slices.unclassified;
		case 'no_data':
			return t.slices.noData;
		case 'other':
			return row.count === null ? t.slices.other : t.slices.otherCount(row.count);
		case 'item':
			return sector ? sectorLabel(row.label, t) : row.label;
	}
}
