import { useCallback, useEffect, useState } from 'react';
import { Bitcoin, BriefcaseBusiness, CircleDollarSign, CloudUpload, RefreshCw, TrendingDown, TrendingUp } from 'lucide-react';

import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { cn } from '@/lib/utils';


const API_BASE_URL = import.meta.env.VITE_API_URL || '';
type AssetType = 'stock' | 'crypto' | 'cash';
type Currency = 'KRW' | 'USD' | 'JPY';

interface PortfolioPosition {
  id: number; symbol: string; name: string; asset_type: AssetType; quantity: number;
  average_cost: number; current_price: number; currency: Currency; source: string;
  fx_rate_to_krw: number | null;
  external_id: string; synced_at: string | null; market_value: number; cost_basis: number;
  unrealized_pnl: number; unrealized_pnl_percent: number | null; market_value_base: number | null;
  cost_basis_base: number | null; unrealized_pnl_base: number | null;
}
interface CurrencyTotals { market_value: number; cost_basis: number; unrealized_pnl: number; }
interface PortfolioSummary {
  base_currency: Currency; exchange_rates: Partial<Record<Currency, number>>;
  missing_exchange_rates: Currency[]; total_market_value: number; total_cost_basis: number;
  total_unrealized_pnl: number; total_unrealized_pnl_percent: number | null;
  totals_by_currency: Partial<Record<Currency, CurrencyTotals>>;
  allocation_by_asset_type: Partial<Record<AssetType, number>>; positions: PortfolioPosition[];
}
interface ConnectionStatus {
  source: string; configured: boolean; read_only: boolean;
  supported_currencies: Currency[]; note: string | null;
}
type AdvisoryReport = { evidence: Array<{ symbol: string }>; summary: { overall_view: string; priority_actions?: string[]; risk_notes?: string[]; position_views?: Record<string, string>; disclaimer?: string } };
type UpdateJob = { id: number; status: 'pending' | 'running' | 'completed' | 'failed'; requested_at?: string; started_at?: string | null; completed_at?: string | null; error?: string | null };
type UpdateStatus = { latest_job: UpdateJob | null; published_at: string | null };

const EMPTY_SUMMARY: PortfolioSummary = {
  base_currency: 'KRW', exchange_rates: { KRW: 1 }, missing_exchange_rates: [],
  total_market_value: 0, total_cost_basis: 0, total_unrealized_pnl: 0,
  total_unrealized_pnl_percent: null, totals_by_currency: {},
  allocation_by_asset_type: {}, positions: [],
};
const SOURCE_LABELS: Record<string, string> = { kiwoom: '키움', bithumb: '빗썸', manual: '수동' };
const localeFor = (currency: Currency) => currency === 'KRW' ? 'ko-KR' : currency === 'JPY' ? 'ja-JP' : 'en-US';
const formatCurrency = (value: number, currency: Currency) => new Intl.NumberFormat(localeFor(currency), {
  style: 'currency', currency, maximumFractionDigits: currency === 'KRW' || currency === 'JPY' ? 0 : 2,
}).format(value);
const formatPercent = (value: number | null) => value === null ? '—' : `${value >= 0 ? '+' : ''}${value.toFixed(2)}%`;
const formatKrwRate = (value: number) => new Intl.NumberFormat('ko-KR', {
  style: 'currency', currency: 'KRW', minimumFractionDigits: 2, maximumFractionDigits: 2,
}).format(value);
const positionLabel = (symbol: string, positions: PortfolioPosition[]) => {
  const normalized = symbol.trim().toUpperCase();
  const position = positions.find(item => item.symbol.trim().toUpperCase() === normalized);
  const name = position?.name?.trim();
  return name && name.toUpperCase() !== normalized ? `${name} (${symbol})` : symbol;
};
const holdingPriority = (position: PortfolioPosition) => {
  if (position.asset_type === 'cash' && position.source === 'kiwoom' && position.currency === 'KRW') return 0;
  if (position.asset_type === 'cash' && position.source === 'kiwoom' && position.currency === 'USD') return 1;
  if (position.asset_type === 'cash') return 2;
  return 3;
};

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { ...init, credentials: 'include' });
  if (!response.ok) throw new Error(`요청에 실패했습니다 (${response.status})`);
  return response.json() as Promise<T>;
}

export function PortfolioDashboard() {
  const [summary, setSummary] = useState<PortfolioSummary>(EMPTY_SUMMARY);
  const [connections, setConnections] = useState<ConnectionStatus[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isRequestingUpdate, setIsRequestingUpdate] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [syncMessage, setSyncMessage] = useState<string | null>(null);
  const [advisoryReport, setAdvisoryReport] = useState<AdvisoryReport | null>(null);
  const [updateStatus, setUpdateStatus] = useState<UpdateStatus>({ latest_job: null, published_at: null });

  const loadDashboard = useCallback(async () => {
    setIsLoading(true); setError(null);
    try {
      const [portfolio, statuses, publication, advisory] = await Promise.all([
        fetchJson<PortfolioSummary>(`${API_BASE_URL}/portfolio`),
        fetchJson<ConnectionStatus[]>(`${API_BASE_URL}/portfolio/connections`),
        fetchJson<UpdateStatus>(`${API_BASE_URL}/portfolio/update-status`),
        fetchJson<AdvisoryReport>(`${API_BASE_URL}/portfolio/advisory`).catch(() => null),
      ]);
      setSummary(portfolio); setConnections(statuses); setUpdateStatus(publication); setAdvisoryReport(advisory);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : '알 수 없는 오류가 발생했습니다.');
    } finally { setIsLoading(false); }
  }, []);

  useEffect(() => { void loadDashboard(); }, [loadDashboard]);

  useEffect(() => {
    const state = updateStatus.latest_job?.status;
    if (state !== 'pending' && state !== 'running') return;
    const timer = window.setInterval(() => { void loadDashboard(); }, 5000);
    return () => window.clearInterval(timer);
  }, [loadDashboard, updateStatus.latest_job?.status]);

  const requestUpdate = async () => {
    setIsRequestingUpdate(true); setError(null); setSyncMessage(null);
    try {
      const job = await fetchJson<UpdateJob>(`${API_BASE_URL}/portfolio/update-requests`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
      });
      setUpdateStatus(current => ({ ...current, latest_job: job }));
    } catch (updateError) {
      setError(updateError instanceof Error ? updateError.message : '업데이트 요청에 실패했습니다.');
    } finally { setIsRequestingUpdate(false); }
  };

  const pnlIsPositive = summary.total_unrealized_pnl >= 0;

  const kiwoomFxPosition = summary.positions.find(position =>
    position.source === 'kiwoom' && position.currency === 'USD' && position.fx_rate_to_krw !== null,
  );
  const displayedPositions = summary.positions
    .map((position, index) => ({ position, index }))
    .sort((left, right) => holdingPriority(left.position) - holdingPriority(right.position) || left.index - right.index)
    .map(({ position }) => position);

  return (
    <section className="h-full overflow-auto bg-background p-6">
      <div className="mx-auto flex max-w-7xl flex-col gap-6">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.2em] text-muted-foreground"><BriefcaseBusiness size={14} /> Portfolio cockpit</div>
            <h1 className="text-3xl font-semibold tracking-tight">통합 자산 대시보드</h1>
            <p className="mt-2 text-sm text-muted-foreground">키움증권과 빗썸의 조회 전용 API를 통해 주식·코인·현금을 통합합니다.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="default" size="sm" onClick={() => void requestUpdate()} disabled={isRequestingUpdate || updateStatus.latest_job?.status === 'pending' || updateStatus.latest_job?.status === 'running'}>
              <CloudUpload size={14} className={cn('mr-2', isRequestingUpdate && 'animate-pulse')} />Update
            </Button>
            <Button variant="outline" size="sm" onClick={() => void loadDashboard()} disabled={isLoading}>
              <RefreshCw size={14} className={cn('mr-2', isLoading && 'animate-spin')} />새로고침
            </Button>
          </div>
        </header>

        <div className="flex flex-wrap items-center gap-2">
          {connections.map(connection => <ConnectionBadge key={connection.source} connection={connection} />)}
          {kiwoomFxPosition?.fx_rate_to_krw && <Badge variant="outline" className="border-sky-500/30 text-sky-300">키움 환율 1 USD = {formatKrwRate(kiwoomFxPosition.fx_rate_to_krw)}</Badge>}
          {syncMessage && <span className="text-xs font-medium text-emerald-400">{syncMessage}</span>}
          {updateStatus.latest_job?.status === 'pending' && <span className="text-xs text-amber-300">로컬 PC 업데이트 요청 대기</span>}
          {updateStatus.latest_job?.status === 'running' && <span className="text-xs text-sky-300">로컬 PC에서 최신 데이터·AI 분석 생성 중</span>}
          {updateStatus.latest_job?.status === 'failed' && <span className="text-xs text-red-300">최근 업데이트 실패: {updateStatus.latest_job.error}</span>}
          {updateStatus.published_at && <span className="text-xs text-muted-foreground">마지막 업데이트 {new Date(updateStatus.published_at).toLocaleString('ko-KR')}</span>}
        </div>

        {error && <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</div>}
        {advisoryReport && (
          <Card>
            <CardHeader><CardTitle>Copilot 종합 의견</CardTitle></CardHeader>
            <CardContent className="space-y-3 text-sm">
              <p className="text-base font-semibold">{advisoryReport.summary.overall_view}</p>
              {advisoryReport.summary.priority_actions?.length ? <div><strong>우선 검토</strong><ul className="ml-5 list-disc">{advisoryReport.summary.priority_actions.map(item => <li key={item}>{item}</li>)}</ul></div> : null}
              {advisoryReport.summary.risk_notes?.length ? <div><strong>위험 요인</strong><ul className="ml-5 list-disc">{advisoryReport.summary.risk_notes.map(item => <li key={item}>{item}</li>)}</ul></div> : null}
              {advisoryReport.summary.position_views && <div className="grid gap-2 md:grid-cols-2">{Object.entries(advisoryReport.summary.position_views).map(([symbol, view]) => <div key={symbol} className="rounded border p-3"><strong>{positionLabel(symbol, summary.positions)}</strong><p className="text-muted-foreground">{view}</p></div>)}</div>}
              {advisoryReport.summary.disclaimer && <p className="text-xs text-muted-foreground">{advisoryReport.summary.disclaimer}</p>}
            </CardContent>
          </Card>
        )}
        {summary.missing_exchange_rates.length > 0 && (
          <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
            {summary.missing_exchange_rates.join(', ')} 환율이 없어 해당 통화는 {summary.base_currency} 합계에서 제외됐습니다. `.env`의 FX 환율을 설정하세요.
          </div>
        )}

        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          <MetricCard label={`총 평가금액 (${summary.base_currency})`} value={formatCurrency(summary.total_market_value, summary.base_currency)} helper={`${summary.positions.length}개 자산`} />
          <MetricCard label="총 투자원금" value={formatCurrency(summary.total_cost_basis, summary.base_currency)} helper="환율 적용 기준" />
          <MetricCard label="미실현 손익" value={formatCurrency(summary.total_unrealized_pnl, summary.base_currency)} helper={formatPercent(summary.total_unrealized_pnl_percent)} positive={pnlIsPositive} />
          <Card className="border-border/70 bg-card/70">
            <CardHeader className="pb-2"><CardTitle className="text-sm font-medium text-muted-foreground">자산 배분</CardTitle></CardHeader>
            <CardContent className="space-y-2">
              <AllocationRow label="주식" value={summary.allocation_by_asset_type.stock ?? 0} color="bg-sky-500" />
              <AllocationRow label="코인" value={summary.allocation_by_asset_type.crypto ?? 0} color="bg-amber-500" />
              <AllocationRow label="현금" value={summary.allocation_by_asset_type.cash ?? 0} color="bg-emerald-500" />
            </CardContent>
          </Card>
        </div>

        <div className="grid gap-3 md:grid-cols-3">
          {(['KRW', 'USD', 'JPY'] as Currency[]).map(currency => {
            const totals = summary.totals_by_currency[currency];
            return <Card key={currency} className="border-border/60 bg-card/40"><CardContent className="p-4"><div className="text-xs text-muted-foreground">{currency} 원화폐 평가액</div><div className="mt-1 font-semibold tabular-nums">{totals ? formatCurrency(totals.market_value, currency) : '—'}</div></CardContent></Card>;
          })}
        </div>

        <Card className="border-border/70 bg-card/70">
          <CardHeader><CardTitle className="text-base">보유 자산</CardTitle></CardHeader>
          <CardContent>
            {isLoading && summary.positions.length === 0 ? <div className="py-12 text-center text-sm text-muted-foreground">포트폴리오를 불러오는 중입니다…</div>
              : summary.positions.length === 0 ? <div className="py-12 text-center text-sm text-muted-foreground">API 키를 로컬 `.env`에 설정한 뒤 계좌 동기화를 실행하세요.</div>
              : <Table><TableHeader><TableRow><TableHead>자산</TableHead><TableHead>출처</TableHead><TableHead>구분</TableHead><TableHead className="text-right">수량</TableHead><TableHead className="text-right">현재가</TableHead><TableHead className="text-right">평가금액</TableHead><TableHead className="text-right">손익</TableHead></TableRow></TableHeader>
                <TableBody>{displayedPositions.map(position => <TableRow key={position.id}>
                  <TableCell><div className="font-medium">{position.name}</div><div className="text-xs text-muted-foreground">{position.symbol} · {position.currency}</div></TableCell>
                  <TableCell><Badge variant="secondary">{SOURCE_LABELS[position.source] ?? position.source}</Badge></TableCell>
                  <TableCell><AssetBadge type={position.asset_type} /></TableCell>
                  <TableCell className="text-right tabular-nums">{position.quantity.toLocaleString()}</TableCell>
                  <TableCell className="text-right tabular-nums">{formatCurrency(position.current_price, position.currency)}</TableCell>
                  <TableCell className="text-right font-medium tabular-nums">
                    <div>{formatCurrency(position.market_value, position.currency)}</div>
                    {position.asset_type === 'stock' && position.market_value_base !== null && (
                      <>
                        <div className="mt-1 text-xs font-semibold text-sky-300">KRW 기준 {formatCurrency(position.market_value_base, 'KRW')}</div>
                        {position.currency !== 'KRW' && position.fx_rate_to_krw !== null && (
                          <div className="mt-0.5 text-[11px] font-normal text-muted-foreground">적용 환율 1 {position.currency} = {formatKrwRate(position.fx_rate_to_krw)}</div>
                        )}
                      </>
                    )}
                  </TableCell>
                  <TableCell className={cn('text-right tabular-nums', position.unrealized_pnl >= 0 ? 'text-emerald-400' : 'text-red-400')}><div>{formatCurrency(position.unrealized_pnl, position.currency)}</div><div className="text-xs">{formatPercent(position.unrealized_pnl_percent)}</div></TableCell>
                </TableRow>)}</TableBody></Table>}
          </CardContent>
        </Card>
      </div>
    </section>
  );
}

function ConnectionBadge({ connection }: { connection: ConnectionStatus }) {
  const label = SOURCE_LABELS[connection.source] ?? connection.source;
  return <Badge variant="outline" title={connection.note ?? undefined} className={connection.configured ? 'gap-1 border-emerald-500/30 text-emerald-400' : 'gap-1 border-muted text-muted-foreground'}><span>{label} {connection.configured ? '연결됨' : '미설정'}</span><span>· 조회 전용</span></Badge>;
}
function MetricCard({ label, value, helper, positive }: { label: string; value: string; helper: string; positive?: boolean }) {
  return <Card className="border-border/70 bg-card/70"><CardHeader className="pb-2"><CardTitle className="text-sm font-medium text-muted-foreground">{label}</CardTitle></CardHeader><CardContent><div className="text-2xl font-semibold tabular-nums">{value}</div><div className={cn('mt-2 flex items-center gap-1 text-xs text-muted-foreground', positive !== undefined && (positive ? 'text-emerald-400' : 'text-red-400'))}>{positive !== undefined && (positive ? <TrendingUp size={13} /> : <TrendingDown size={13} />)}{helper}</div></CardContent></Card>;
}
function AllocationRow({ label, value, color }: { label: string; value: number; color: string }) {
  return <div><div className="mb-1 flex justify-between text-xs"><span>{label}</span><span className="tabular-nums">{value.toFixed(1)}%</span></div><div className="h-1.5 overflow-hidden rounded-full bg-muted"><div className={cn('h-full rounded-full', color)} style={{ width: `${Math.min(value, 100)}%` }} /></div></div>;
}
function AssetBadge({ type }: { type: AssetType }) {
  const icon = type === 'crypto' ? <Bitcoin size={12} /> : type === 'cash' ? <CircleDollarSign size={12} /> : <BriefcaseBusiness size={12} />;
  const label = type === 'stock' ? '주식' : type === 'crypto' ? '코인' : '현금';
  return <Badge variant="outline" className={cn('gap-1', type === 'stock' ? 'border-sky-500/30 text-sky-400' : type === 'crypto' ? 'border-amber-500/30 text-amber-400' : 'border-emerald-500/30 text-emerald-400')}>{icon}{label}</Badge>;
}
