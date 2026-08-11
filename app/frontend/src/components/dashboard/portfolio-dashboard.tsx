import { useCallback, useEffect, useState } from 'react';
import { Bitcoin, BriefcaseBusiness, RefreshCw, TrendingDown, TrendingUp } from 'lucide-react';

import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { cn } from '@/lib/utils';

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

type AssetType = 'stock' | 'crypto';

interface PortfolioPosition {
  id: number;
  symbol: string;
  name: string;
  asset_type: AssetType;
  quantity: number;
  average_cost: number;
  current_price: number;
  currency: string;
  market_value: number;
  cost_basis: number;
  unrealized_pnl: number;
  unrealized_pnl_percent: number | null;
}

interface PortfolioSummary {
  total_market_value: number;
  total_cost_basis: number;
  total_unrealized_pnl: number;
  total_unrealized_pnl_percent: number | null;
  allocation_by_asset_type: Partial<Record<AssetType, number>>;
  positions: PortfolioPosition[];
}

const EMPTY_SUMMARY: PortfolioSummary = {
  total_market_value: 0,
  total_cost_basis: 0,
  total_unrealized_pnl: 0,
  total_unrealized_pnl_percent: null,
  allocation_by_asset_type: {},
  positions: [],
};

const formatCurrency = (value: number, currency = 'USD') =>
  new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency,
    minimumFractionDigits: 2,
  }).format(value);

const formatPercent = (value: number | null) =>
  value === null ? '—' : `${value >= 0 ? '+' : ''}${value.toFixed(2)}%`;

export function PortfolioDashboard() {
  const [summary, setSummary] = useState<PortfolioSummary>(EMPTY_SUMMARY);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadPortfolio = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const response = await fetch(`${API_BASE_URL}/portfolio`);
      if (!response.ok) {
        throw new Error(`포트폴리오를 불러오지 못했습니다 (${response.status})`);
      }
      setSummary(await response.json() as PortfolioSummary);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : '알 수 없는 오류가 발생했습니다.');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadPortfolio();
  }, [loadPortfolio]);

  const pnlIsPositive = summary.total_unrealized_pnl >= 0;
  const stockAllocation = summary.allocation_by_asset_type.stock ?? 0;
  const cryptoAllocation = summary.allocation_by_asset_type.crypto ?? 0;

  return (
    <section className="h-full overflow-auto bg-background p-6">
      <div className="mx-auto flex max-w-7xl flex-col gap-6">
        <header className="flex items-start justify-between gap-4">
          <div>
            <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.2em] text-muted-foreground">
              <BriefcaseBusiness size={14} /> Portfolio cockpit
            </div>
            <h1 className="text-3xl font-semibold tracking-tight">통합 자산 대시보드</h1>
            <p className="mt-2 text-sm text-muted-foreground">
              주식과 코인 보유 자산을 한 화면에서 비교하고 손익과 배분을 확인합니다.
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={() => void loadPortfolio()} disabled={isLoading}>
            <RefreshCw size={14} className={cn('mr-2', isLoading && 'animate-spin')} />
            새로고침
          </Button>
        </header>

        {error && (
          <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
            {error}
          </div>
        )}

        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          <MetricCard label="총 평가금액" value={formatCurrency(summary.total_market_value)} helper={`${summary.positions.length}개 자산`} />
          <MetricCard label="총 투자원금" value={formatCurrency(summary.total_cost_basis)} helper="평균 매입가 기준" />
          <MetricCard
            label="미실현 손익"
            value={formatCurrency(summary.total_unrealized_pnl)}
            helper={formatPercent(summary.total_unrealized_pnl_percent)}
            positive={pnlIsPositive}
          />
          <Card className="border-border/70 bg-card/70">
            <CardHeader className="pb-2"><CardTitle className="text-sm font-medium text-muted-foreground">자산 배분</CardTitle></CardHeader>
            <CardContent className="space-y-3">
              <AllocationRow label="주식" value={stockAllocation} color="bg-sky-500" />
              <AllocationRow label="코인" value={cryptoAllocation} color="bg-amber-500" />
            </CardContent>
          </Card>
        </div>

        <Card className="border-border/70 bg-card/70">
          <CardHeader><CardTitle className="text-base">보유 자산</CardTitle></CardHeader>
          <CardContent>
            {isLoading && summary.positions.length === 0 ? (
              <div className="py-12 text-center text-sm text-muted-foreground">포트폴리오를 불러오는 중입니다…</div>
            ) : summary.positions.length === 0 ? (
              <div className="py-12 text-center text-sm text-muted-foreground">
                아직 등록된 자산이 없습니다. API 문서에서 첫 포지션을 추가해 보세요.
              </div>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>자산</TableHead><TableHead>구분</TableHead><TableHead className="text-right">수량</TableHead>
                    <TableHead className="text-right">현재가</TableHead><TableHead className="text-right">평가금액</TableHead><TableHead className="text-right">손익</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {summary.positions.map((position) => (
                    <TableRow key={position.id}>
                      <TableCell><div className="font-medium">{position.name}</div><div className="text-xs text-muted-foreground">{position.symbol}</div></TableCell>
                      <TableCell><AssetBadge type={position.asset_type} /></TableCell>
                      <TableCell className="text-right tabular-nums">{position.quantity.toLocaleString()}</TableCell>
                      <TableCell className="text-right tabular-nums">{formatCurrency(position.current_price, position.currency)}</TableCell>
                      <TableCell className="text-right font-medium tabular-nums">{formatCurrency(position.market_value, position.currency)}</TableCell>
                      <TableCell className={cn('text-right tabular-nums', position.unrealized_pnl >= 0 ? 'text-emerald-400' : 'text-red-400')}>
                        <div>{formatCurrency(position.unrealized_pnl, position.currency)}</div>
                        <div className="text-xs">{formatPercent(position.unrealized_pnl_percent)}</div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      </div>
    </section>
  );
}

function MetricCard({ label, value, helper, positive }: { label: string; value: string; helper: string; positive?: boolean }) {
  return (
    <Card className="border-border/70 bg-card/70">
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium text-muted-foreground">{label}</CardTitle></CardHeader>
      <CardContent><div className="text-2xl font-semibold tabular-nums">{value}</div><div className={cn('mt-2 flex items-center gap-1 text-xs text-muted-foreground', positive !== undefined && (positive ? 'text-emerald-400' : 'text-red-400'))}>{positive !== undefined && (positive ? <TrendingUp size={13} /> : <TrendingDown size={13} />)}{helper}</div></CardContent>
    </Card>
  );
}

function AllocationRow({ label, value, color }: { label: string; value: number; color: string }) {
  return <div><div className="mb-1 flex justify-between text-xs"><span>{label}</span><span className="tabular-nums">{value.toFixed(1)}%</span></div><div className="h-1.5 overflow-hidden rounded-full bg-muted"><div className={cn('h-full rounded-full', color)} style={{ width: `${Math.min(value, 100)}%` }} /></div></div>;
}

function AssetBadge({ type }: { type: AssetType }) {
  return <Badge variant="outline" className={cn('gap-1', type === 'stock' ? 'border-sky-500/30 text-sky-400' : 'border-amber-500/30 text-amber-400')}>{type === 'crypto' ? <Bitcoin size={12} /> : <BriefcaseBusiness size={12} />}{type === 'stock' ? '주식' : '코인'}</Badge>;
}
