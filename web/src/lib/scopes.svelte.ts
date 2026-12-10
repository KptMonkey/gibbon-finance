// The figures of a scope, loaded when a card picks it.

import { ApiFailure, getScope } from './api';
import type { DashboardResponse, ScopeResponse } from './generated/api-types';
import { messages } from './i18n/i18n.svelte';
import { scopeLabel } from './i18n/labels';

export const DEPOT = 'depot';

// What the dashboard and a scope answer have in common.
export type Figures = Pick<
	ScopeResponse,
	'history' | 'performance' | 'comparison' | 'projection' | 'goal_error' | 'benchmark_error'
>;

export interface ScopeState {
	id: string;
	label: string;
	// Null while loading, and after an error.
	figures: Figures | null;
	// Null for the whole depot, which needs no request.
	response: ScopeResponse | null;
	error: string | null;
}

// Kept per loaded dashboard: a reload (after editing a strategy, say) starts empty.
const cache = new WeakMap<DashboardResponse, Map<string, Promise<ScopeResponse>>>();

function fetchScope(data: DashboardResponse, id: string): Promise<ScopeResponse> {
	let byId = cache.get(data);
	if (!byId) {
		byId = new Map();
		cache.set(data, byId);
	}
	let request = byId.get(id);
	if (!request) {
		request = getScope(id);
		byId.set(id, request);
		// A failure is not kept, so picking the scope again tries again.
		request.catch(() => byId.delete(id));
	}
	return request;
}

// Call during a component's setup. `list` has one entry per id, in the same order.
export function scopeStates(data: () => DashboardResponse, ids: () => string[]) {
	const loaded = $state<Record<string, ScopeResponse>>({});
	const errors = $state<Record<string, string>>({});

	$effect(() => {
		for (const id of ids()) {
			if (id === DEPOT) continue;
			fetchScope(data(), id).then(
				(response) => {
					loaded[id] = response;
					delete errors[id];
				},
				(error) => {
					errors[id] = error instanceof ApiFailure ? error.error.message : String(error);
				}
			);
		}
	});

	const list = $derived(
		ids().map((id): ScopeState => {
			const scope = data().scopes.find((item) => item.id === id);
			const label = scope ? scopeLabel(scope, messages()) : id;
			if (id === DEPOT) {
				return { id, label, figures: data(), response: null, error: null };
			}
			const response = loaded[id] ?? null;
			return { id, label, figures: response, response, error: errors[id] ?? null };
		})
	);

	return {
		get list() {
			return list;
		}
	};
}
