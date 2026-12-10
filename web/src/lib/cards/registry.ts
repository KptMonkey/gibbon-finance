import type { Component } from 'svelte';
import type { DashboardResponse } from '../generated/api-types';
import type { Messages } from '../i18n/en';
import BenchmarkCard from './BenchmarkCard.svelte';
import DistributionCard from './DistributionCard.svelte';
import DividendsCard from './DividendsCard.svelte';
import GoalCard from './GoalCard.svelte';
import HeroCard from './HeroCard.svelte';
import HoldingsCard from './HoldingsCard.svelte';
import KpiRow from './KpiRow.svelte';
import PerformanceCard from './PerformanceCard.svelte';
import ProjectionCard from './ProjectionCard.svelte';
import StrategyCard from './StrategyCard.svelte';
import TradesCard from './TradesCard.svelte';

// Names are text, so they are in the dictionaries under the same ids (`tabs`, `cards`).
export type TabId = keyof Messages['tabs'];

// The dashboard's sub-tabs, in order. The first one is the default.
export const tabs: TabId[] = [
	'holdings',
	'performance',
	'benchmark',
	'projection',
	'strategy',
	'trades',
	'dividends'
];

export interface CardDef {
	id: keyof Messages['cards'];
	component: Component<{ data: DashboardResponse }>;
	// Desktop columns of 12: main 8, side 4, full 12. A phone shows one column in this order.
	span: 'main' | 'side' | 'full';
	// The sub-tab that shows the card; `top` cards stay above the tabs.
	tab: TabId | 'top';
}

// A new feature adds one card here. The dashboard page knows no card by name.
export const cards: CardDef[] = [
	{ id: 'hero', component: HeroCard, span: 'main', tab: 'top' },
	{ id: 'goal', component: GoalCard, span: 'side', tab: 'top' },
	{ id: 'kpis', component: KpiRow, span: 'full', tab: 'holdings' },
	{ id: 'distribution', component: DistributionCard, span: 'full', tab: 'holdings' },
	{ id: 'holdings', component: HoldingsCard, span: 'full', tab: 'holdings' },
	{ id: 'performance', component: PerformanceCard, span: 'full', tab: 'performance' },
	{ id: 'benchmark', component: BenchmarkCard, span: 'full', tab: 'benchmark' },
	{ id: 'projection', component: ProjectionCard, span: 'full', tab: 'projection' },
	{ id: 'strategy', component: StrategyCard, span: 'full', tab: 'strategy' },
	{ id: 'trades', component: TradesCard, span: 'full', tab: 'trades' },
	{ id: 'dividends', component: DividendsCard, span: 'full', tab: 'dividends' }
];
