// @vitest-environment jsdom
import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { PortfolioDashboard } from './portfolio-dashboard';

const summary = {
  base_currency: 'USD',
  exchange_rates: { USD: 1 },
  missing_exchange_rates: [],
  total_market_value: 6240,
  total_cost_basis: 5200,
  total_unrealized_pnl: 1040,
  total_unrealized_pnl_percent: 20,
  totals_by_currency: {
    USD: { market_value: 6240, cost_basis: 5200, unrealized_pnl: 1040 },
  },
  allocation_by_asset_type: { stock: 3.846, crypto: 96.154 },
  positions: [
    {
      id: 1,
      symbol: 'AAPL',
      name: 'Apple',
      asset_type: 'stock',
      quantity: 2,
      average_cost: 100,
      current_price: 120,
      currency: 'USD',
      fx_rate_to_krw: 1524.5,
      source: 'kiwoom',
      external_id: 'NASDAQ:AAPL',
      synced_at: '2026-08-11T06:00:00Z',
      market_value: 240,
      cost_basis: 200,
      unrealized_pnl: 40,
      unrealized_pnl_percent: 20,
      market_value_base: 240,
      cost_basis_base: 200,
      unrealized_pnl_base: 40,
    },
    {
      id: 2,
      symbol: 'BTC',
      name: 'Bitcoin',
      asset_type: 'crypto',
      quantity: 0.1,
      average_cost: 50000,
      current_price: 60000,
      currency: 'USD',
      source: 'bithumb',
      external_id: 'USD-BTC',
      synced_at: '2026-08-11T06:00:00Z',
      market_value: 6000,
      cost_basis: 5000,
      unrealized_pnl: 1000,
      unrealized_pnl_percent: 20,
      market_value_base: 6000,
      cost_basis_base: 5000,
      unrealized_pnl_base: 1000,
    },
  ],
};

const connections = [
  { source: 'kiwoom', configured: true, read_only: true, supported_currencies: ['KRW'], note: '국내주식 조회 전용' },
  { source: 'bithumb', configured: true, read_only: true, supported_currencies: ['KRW'], note: '자산 조회 전용' },
];

function response(json: unknown) {
  return Promise.resolve({ ok: true, status: 200, json: async () => json });
}

describe('PortfolioDashboard', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('shows one unified overview for stock and crypto holdings with connection state', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) =>
        String(input).endsWith('/connections') ? response(connections) : response(summary),
      ),
    );

    render(<PortfolioDashboard />);

    expect(screen.getByText('통합 자산 대시보드')).toBeInTheDocument();
    await waitFor(() => expect(screen.getAllByText('$6,240.00')).not.toHaveLength(0));
    expect(screen.getByText('Apple')).toBeInTheDocument();
    expect(screen.getByText('Bitcoin')).toBeInTheDocument();
    expect(screen.getAllByText('주식')).not.toHaveLength(0);
    expect(screen.getAllByText('코인')).not.toHaveLength(0);
    expect(screen.getByText('키움 연결됨')).toBeInTheDocument();
    expect(screen.getByText('빗썸 연결됨')).toBeInTheDocument();
    expect(screen.getByText('키움 환율 1 USD = ₩1,524.50')).toBeInTheDocument();
  });

  it('requests a read-only account sync and reloads the portfolio', async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === 'POST') {
        return response([{ source: 'bithumb', status: 'success', synced_positions: 2 }]);
      }
      return String(input).endsWith('/connections') ? response(connections) : response(summary);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<PortfolioDashboard />);

    await screen.findByText('계좌 동기화');
    fireEvent.click(screen.getByText('계좌 동기화'));

    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringMatching(/\/portfolio\/sync$/),
        expect.objectContaining({ method: 'POST' }),
      ),
    );
    expect(await screen.findByText('동기화 완료')).toBeInTheDocument();
  });
});
