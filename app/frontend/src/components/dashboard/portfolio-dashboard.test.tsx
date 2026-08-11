// @vitest-environment jsdom
import '@testing-library/jest-dom/vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { PortfolioDashboard } from './portfolio-dashboard';

const summary = {
  total_market_value: 6240,
  total_cost_basis: 5200,
  total_unrealized_pnl: 1040,
  total_unrealized_pnl_percent: 20,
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
      market_value: 240,
      cost_basis: 200,
      unrealized_pnl: 40,
      unrealized_pnl_percent: 20,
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
      market_value: 6000,
      cost_basis: 5000,
      unrealized_pnl: 1000,
      unrealized_pnl_percent: 20,
    },
  ],
};

describe('PortfolioDashboard', () => {
  afterEach(() => vi.restoreAllMocks());

  it('shows one unified overview for stock and crypto holdings', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => summary,
      }),
    );

    render(<PortfolioDashboard />);

    expect(screen.getByText('통합 자산 대시보드')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText('$6,240.00')).toBeInTheDocument());
    expect(screen.getByText('Apple')).toBeInTheDocument();
    expect(screen.getByText('Bitcoin')).toBeInTheDocument();
    expect(screen.getAllByText('주식')).not.toHaveLength(0);
    expect(screen.getAllByText('코인')).not.toHaveLength(0);
  });
});
