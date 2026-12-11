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
      market_value_base: 365880,
      cost_basis_base: 304900,
      unrealized_pnl_base: 60980,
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
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/connections')) return response(connections);
        if (url.endsWith('/update-status')) return response({ latest_job: null, published_at: null });
        if (url.endsWith('/advisory')) return Promise.resolve({ ok: false, status: 404, json: async () => ({}) });
        return response(summary);
      }),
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
    expect(screen.getByText('KRW 기준 ₩365,880')).toBeInTheDocument();
    expect(screen.getByText('적용 환율 1 USD = ₩1,524.50')).toBeInTheDocument();
  });

  it('pins Kiwoom KRW and USD deposits to the first two holding rows', async () => {
    const cashSummary = {
      ...summary,
      positions: [
        ...summary.positions,
        {
          ...summary.positions[0], id: 3, symbol: 'USD', name: '키움 USD 예수금',
          asset_type: 'cash', quantity: 1585.43, average_cost: 1, current_price: 1,
          source: 'kiwoom', external_id: 'CASH:USD', market_value: 1585.43,
        },
        {
          ...summary.positions[0], id: 4, symbol: 'KRW', name: '키움 KRW 예수금',
          asset_type: 'cash', quantity: 1200000, average_cost: 1, current_price: 1,
          currency: 'KRW', fx_rate_to_krw: null, source: 'kiwoom', external_id: 'CASH:KRW',
          market_value: 1200000,
        },
      ],
    };
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/connections')) return response(connections);
      if (url.endsWith('/update-status')) return response({ latest_job: null, published_at: null });
      if (url.endsWith('/advisory')) return Promise.resolve({ ok: false, status: 404, json: async () => ({}) });
      return response(cashSummary);
    }));

    render(<PortfolioDashboard />);
    await screen.findByText('키움 KRW 예수금');
    const holdingRows = screen.getAllByRole('row').slice(1);
    expect(holdingRows[0]).toHaveTextContent('키움 KRW 예수금');
    expect(holdingRows[1]).toHaveTextContent('키움 USD 예수금');
  });

  it('loads the last published Copilot advisory after a page reload', async () => {
    const advisory = { evidence: [{ symbol: 'AAPL' }], summary: { overall_view: '중립', priority_actions: ['검토'], risk_notes: [], position_views: { AAPL: '보유' }, disclaimer: '참고용' } };
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/portfolio/advisory')) return response(advisory);
      if (url.endsWith('/portfolio/update-status')) return response({ latest_job: { id: 1, status: 'completed' }, published_at: '2026-12-09T01:00:00Z' });
      if (url.endsWith('/connections')) return response(connections);
      return response(summary);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<PortfolioDashboard />);

    expect(await screen.findByText('Copilot 종합 의견')).toBeInTheDocument();
    expect(screen.getByText('중립')).toBeInTheDocument();
    expect(screen.getByText('Apple (AAPL)')).toBeInTheDocument();
    expect(screen.getByText(/마지막 업데이트/)).toBeInTheDocument();
  });

  it('queues one local PC update instead of calling broker APIs on the server', async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/portfolio/update-requests') && init?.method === 'POST') {
        return Promise.resolve({ ok: true, status: 202, json: async () => ({ id: 7, status: 'pending' }) });
      }
      if (url.endsWith('/portfolio/update-status')) return response({ latest_job: null, published_at: null });
      if (url.endsWith('/portfolio/advisory')) return Promise.resolve({ ok: false, status: 404, json: async () => ({}) });
      if (url.endsWith('/connections')) return response(connections);
      return response(summary);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<PortfolioDashboard />);

    fireEvent.click(await screen.findByRole('button', { name: 'Update' }));

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      expect.stringMatching(/\/portfolio\/update-requests$/),
      expect.objectContaining({ method: 'POST', credentials: 'include' }),
    ));
    expect(await screen.findByText(/로컬 PC 업데이트 요청 대기/)).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalledWith(expect.stringMatching(/\/portfolio\/sync$/), expect.anything());
  });
});
