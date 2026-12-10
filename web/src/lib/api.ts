import type {
	ApiError,
	DashboardResponse,
	ExposureRequest,
	ExposureResponse,
	GoalImageUploaded,
	GoalResponse,
	GoalSettings,
	ImportResponse,
	PlanResponse,
	ScopeResponse,
	StrategiesRequest,
	StrategiesResponse
} from './generated/api-types';
import { messages } from './i18n/i18n.svelte';

export class ApiFailure extends Error {
	readonly error: ApiError;

	constructor(error: ApiError) {
		super(error.message);
		this.name = 'ApiFailure';
		this.error = error;
	}
}

// What to show for a failed call.
export function errorMessage(error: unknown): string {
	return error instanceof ApiFailure ? error.error.message : String(error);
}

// Relative URL: Vite proxies /api to the backend in dev. No other origin is called.
async function request<T>(path: string, init?: RequestInit): Promise<T> {
	let response: Response;
	try {
		response = await fetch(path, init);
	} catch {
		throw new ApiFailure({
			kind: 'parse_error',
			message: messages().api.unreachable,
			checks: []
		});
	}

	let payload: unknown;
	try {
		payload = await response.json();
	} catch {
		throw unexpected(response.status);
	}

	if (!response.ok) {
		// Only the API's own error shape is shown; anything else (a proxy's page, the host check's
		// plain text) is an unexpected answer.
		if (!isApiError(payload)) throw unexpected(response.status);
		throw new ApiFailure(payload);
	}
	return payload as T;
}

function unexpected(status: number): ApiFailure {
	return new ApiFailure({
		kind: 'parse_error',
		message: messages().api.unexpected(status),
		checks: []
	});
}

function isApiError(payload: unknown): payload is ApiError {
	return (
		typeof payload === 'object' &&
		payload !== null &&
		typeof (payload as { message?: unknown }).message === 'string'
	);
}

// Reads the PDFs of the data folder, then fetches prices: this can take minutes.
export function runImport(): Promise<ImportResponse> {
	return request<ImportResponse>('/api/import', {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: '{}'
	});
}

export function getDashboard(): Promise<DashboardResponse> {
	return request<DashboardResponse>('/api/dashboard');
}

export function getScope(id: string): Promise<ScopeResponse> {
	return request<ScopeResponse>(`/api/scope/${encodeURIComponent(id)}`);
}

export function getStrategies(): Promise<StrategiesResponse> {
	return request<StrategiesResponse>('/api/strategies');
}

export function getExposure(): Promise<ExposureResponse> {
	return request<ExposureResponse>('/api/exposure');
}

// Replaces the data of every ETF. The server checks all of it first.
export function saveExposure(body: ExposureRequest): Promise<ExposureResponse> {
	return request<ExposureResponse>('/api/exposure', {
		method: 'PUT',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(body)
	});
}

export function getGoal(): Promise<GoalResponse> {
	return request<GoalResponse>('/api/goal');
}

// Replaces the goal. The server checks it first, then drops the pictures it does not list.
export function saveGoal(body: GoalSettings): Promise<GoalResponse> {
	return request<GoalResponse>('/api/goal', {
		method: 'PUT',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(body)
	});
}

// One picture as the raw body; the server names it.
export function uploadGoalImage(file: File): Promise<GoalImageUploaded> {
	return request<GoalImageUploaded>('/api/goal/images', {
		method: 'POST',
		headers: { 'Content-Type': file.type },
		body: file
	});
}

export function goalImageUrl(name: string): string {
	return `/api/goal/images/${encodeURIComponent(name)}`;
}

// Replaces every strategy. The server checks all of them first.
export function saveStrategies(body: StrategiesRequest): Promise<StrategiesResponse> {
	return request<StrategiesResponse>('/api/strategies', {
		method: 'PUT',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(body)
	});
}

export function getPlan(
	id: string,
	mode: 'buy' | 'sell',
	// Empty: the server computes it (`target`) in the buy mode, and adds nothing in the sell mode.
	amount: string,
	target: 'band' | 'exact'
): Promise<PlanResponse> {
	const query = new URLSearchParams({ mode, target });
	if (amount !== '') query.set('amount', amount);
	return request<PlanResponse>(`/api/strategy/${encodeURIComponent(id)}/plan?${query}`);
}
