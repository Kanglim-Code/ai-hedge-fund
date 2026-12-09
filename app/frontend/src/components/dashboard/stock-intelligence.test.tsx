// @vitest-environment jsdom
import '@testing-library/jest-dom/vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { StockIntelligence } from './stock-intelligence';

const portfolio = {
  total_market_value: 1000,
  positions: [{
    id: 1, symbol: 'AAPL', name: 'Apple', asset_type: 'stock', currency: 'USD',
    source: 'kiwoom', market_value_base: 250, unrealized_pnl_percent: -40,
  }],
};

const advisory = {
  as_of: '2026-12-09T02:39:53Z',
  daily_brief: [{
    symbol: 'AAPL', name: 'Apple', currency: 'USD', decision: '비중 축소 검토',
    risk_level: '높음', evidence_quality: '부분', positive_signals: [],
    negative_signals: ['평가손실 -40.0%', '적자 지속'],
    technical: { return_20d_percent: -8.2, annualized_volatility_percent: 72.1, rsi_14: 41.2 },
    fundamentals: { net_income: -100 }, warnings: [],
    news: [{ title: 'Apple 실적 악화', source: 'Google News RSS', url: 'https://example.com/news' }],
    filings: [{ title: '10-Q', date: '2026-11-01', source: 'SEC EDGAR', url: 'https://example.com/sec' }],
  }],
  summary: { position_views: { AAPL: '실적과 추세를 다시 확인하세요.' } },
};

function response(json: unknown) {
  return Promise.resolve({ ok: true, status: 200, json: async () => json });
}

describe('StockIntelligence', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('shows a daily evidence-backed decision for each held stock', async () => {
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) =>
      String(input).endsWith('/advisory') ? response(advisory) : response(portfolio),
    ));

    render(<StockIntelligence />);

    expect(screen.getByText('종목별 판단')).toBeInTheDocument();
    expect(await screen.findByText('Apple (AAPL)')).toBeInTheDocument();
    expect(screen.getByText('비중 축소 검토')).toBeInTheDocument();
    expect(screen.getByText('포트폴리오 25.0%')).toBeInTheDocument();
    expect(screen.getByText('Apple 실적 악화')).toBeInTheDocument();
    expect(screen.getByText(/SEC EDGAR · 2026-11-01/)).toBeInTheDocument();
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
  });
});
