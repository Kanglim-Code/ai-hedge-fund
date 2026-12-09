import { describe, expect, it } from 'vitest';

import { buildHoldingsAnalysisFlow } from './holdings-analysis-flow';

const holdings = [
  { id: 1, symbol: 'AAPL', name: 'Apple', asset_type: 'stock', quantity: 2, average_cost: 100, current_price: 120, currency: 'USD', source: 'kiwoom' },
  { id: 2, symbol: '005930', name: 'Samsung', asset_type: 'stock', quantity: 3, average_cost: 70000, current_price: 75000, currency: 'KRW', source: 'kiwoom' },
  { id: 3, symbol: 'BTC', name: 'Bitcoin', asset_type: 'crypto', quantity: 0.1, average_cost: 50000000, current_price: 60000000, currency: 'KRW', source: 'bithumb' },
];

describe('buildHoldingsAnalysisFlow', () => {
  it('builds a saved-ready portfolio flow from Kiwoom stock holdings', async () => {
    const flow = await buildHoldingsAnalysisFlow(holdings as any);

    expect(flow.name).toBe('내 보유주식 분석');
    expect(flow.nodes.map((node: any) => node.data.name)).toEqual([
      'Portfolio Input', 'Fundamentals Analyst', 'Valuation Analyst', 'Technical Analyst',
      'News Sentiment Analyst', 'Warren Buffett', 'Nassim Taleb', 'Portfolio Manager',
    ]);
    expect(flow.edges).toHaveLength(12);
    const input = flow.nodes[0];
    expect(input.data.internal_state.positions).toEqual([
      { ticker: 'AAPL', quantity: '2', tradePrice: '100' },
      { ticker: '005930', quantity: '3', tradePrice: '70000' },
    ]);
    expect(input.data.internal_state.runMode).toBe('single');
  });

  it('rejects a portfolio without Kiwoom stock holdings', () => {
    expect(() => buildHoldingsAnalysisFlow(holdings.slice(2) as any)).toThrow('분석할 키움 보유주식이 없습니다.');
  });
});
