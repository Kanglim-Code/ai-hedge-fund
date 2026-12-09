import { useCallback, useEffect, useMemo, useState } from 'react';
import { BarChart3, ExternalLink, Newspaper, RefreshCw, Search, ShieldAlert } from 'lucide-react';

import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { cn } from '@/lib/utils';

const API_BASE_URL = import.meta.env.VITE_API_URL || '';

type LinkEvidence = { title: string; date?: string; source: string; url: string };
type DailyBrief = {
  symbol: string; name: string; currency: string; decision: string; risk_level: string;
  evidence_quality: string; positive_signals: string[]; negative_signals: string[];
  technical: { return_20d_percent?: number | null; annualized_volatility_percent?: number | null; rsi_14?: number | null };
  fundamentals: Record<string, number | null>; news: LinkEvidence[]; filings: LinkEvidence[]; warnings: string[];
};
type Advisory = {
  as_of?: string; daily_brief?: DailyBrief[];
  summary: { position_views?: Record<string, string>; disclaimer?: string };
};
type Position = { symbol: string; name: string; asset_type: string; market_value_base: number | null; unrealized_pnl_percent: number | null };
type Portfolio = { total_market_value: number; positions: Position[] };

async function fetchJson<T>(url: string): Promise<T> {
  const response = await fetch(url, { credentials: 'include' });
  if (!response.ok) throw new Error(`요청에 실패했습니다 (${response.status})`);
  return response.json() as Promise<T>;
}

const metric = (value?: number | null, suffix = '%') => value == null ? '—' : `${value >= 0 ? '+' : ''}${value.toFixed(1)}${suffix}`;
const decisionClass = (decision: string) => decision === '비중 축소 검토'
  ? 'border-red-500/40 bg-red-500/10 text-red-300'
  : decision === '신규매수 보류'
    ? 'border-amber-500/40 bg-amber-500/10 text-amber-200'
    : decision === '수익 보호'
      ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
      : 'border-sky-500/40 bg-sky-500/10 text-sky-300';

export function StockIntelligence() {
  const [portfolio, setPortfolio] = useState<Portfolio>({ total_market_value: 0, positions: [] });
  const [advisory, setAdvisory] = useState<Advisory | null>(null);
  const [query, setQuery] = useState('');
  const [highRiskOnly, setHighRiskOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const [nextPortfolio, nextAdvisory] = await Promise.all([
        fetchJson<Portfolio>(`${API_BASE_URL}/portfolio`),
        fetchJson<Advisory>(`${API_BASE_URL}/portfolio/advisory`),
      ]);
      setPortfolio(nextPortfolio); setAdvisory(nextAdvisory);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : '종목별 판단을 불러오지 못했습니다.');
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const positions = useMemo(() => new Map(
    portfolio.positions.map(position => [position.symbol.trim().toUpperCase(), position]),
  ), [portfolio.positions]);
  const cards = useMemo(() => (advisory?.daily_brief ?? [])
    .filter(card => !highRiskOnly || card.risk_level === '높음')
    .filter(card => `${card.name} ${card.symbol}`.toLowerCase().includes(query.trim().toLowerCase()))
    .sort((left, right) => {
      const l = positions.get(left.symbol.toUpperCase())?.market_value_base ?? 0;
      const r = positions.get(right.symbol.toUpperCase())?.market_value_base ?? 0;
      return r - l;
    }), [advisory?.daily_brief, highRiskOnly, positions, query]);

  return (
    <section className="h-full overflow-auto bg-background p-6">
      <div className="mx-auto flex max-w-7xl flex-col gap-5">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.2em] text-muted-foreground"><BarChart3 size={14} /> Daily investment brief</div>
            <h1 className="text-3xl font-semibold tracking-tight">종목별 판단</h1>
            <p className="mt-2 text-sm text-muted-foreground">보유 종목의 가격·실적·공시·뉴스를 근거로 매일 위험과 변경점을 정리합니다.</p>
          </div>
          <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}><RefreshCw size={14} className={cn('mr-2', loading && 'animate-spin')} />새로고침</Button>
        </header>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative min-w-64 flex-1"><Search className="absolute left-3 top-2.5 text-muted-foreground" size={15} /><Input aria-label="종목 검색" value={query} onChange={event => setQuery(event.target.value)} placeholder="종목명 또는 코드 검색" className="pl-9" /></div>
          <Button variant={highRiskOnly ? 'default' : 'outline'} size="sm" onClick={() => setHighRiskOnly(value => !value)}><ShieldAlert size={14} className="mr-2" />고위험만</Button>
          {advisory?.as_of && <span className="text-xs text-muted-foreground">판단 기준 {new Date(advisory.as_of).toLocaleString('ko-KR')}</span>}
        </div>

        {error && <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</div>}
        {!loading && !error && !(advisory?.daily_brief?.length) && <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-5 text-sm text-amber-100">새 형식의 판단 자료가 아직 없습니다. 통합 자산에서 Update를 누르면 로컬 PC가 생성합니다.</div>}

        <div className="grid gap-4 xl:grid-cols-2">
          {cards.map(card => {
            const position = positions.get(card.symbol.trim().toUpperCase());
            const weight = portfolio.total_market_value && position?.market_value_base != null
              ? position.market_value_base / portfolio.total_market_value * 100 : null;
            const view = advisory?.summary.position_views?.[card.symbol];
            return <Card key={card.symbol} className="border-border/70 bg-card/70">
              <CardHeader className="space-y-3 pb-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div><CardTitle className="text-lg">{card.name} ({card.symbol})</CardTitle>{weight != null && <div className="mt-1 text-xs text-muted-foreground">포트폴리오 {weight.toFixed(1)}%</div>}</div>
                  <div className="flex gap-2"><Badge variant="outline" className={decisionClass(card.decision)}>{card.decision}</Badge><Badge variant="secondary">근거 {card.evidence_quality}</Badge></div>
                </div>
                {view && <p className="rounded-md bg-muted/40 p-3 text-sm leading-6">{view}</p>}
              </CardHeader>
              <CardContent className="space-y-4 text-sm">
                <div className="grid grid-cols-3 gap-2 text-center"><Metric label="20일" value={metric(card.technical.return_20d_percent)} /><Metric label="변동성" value={metric(card.technical.annualized_volatility_percent)} /><Metric label="RSI" value={metric(card.technical.rsi_14, '')} /></div>
                <div className="grid gap-3 md:grid-cols-2">
                  <SignalList title="긍정 근거" signals={card.positive_signals} empty="확인된 긍정 신호 없음" positive />
                  <SignalList title="위험·악재" signals={card.negative_signals} empty="정량 위험 신호 없음" />
                </div>
                {card.filings.length > 0 && <EvidenceLinks title="최근 공시" items={card.filings} />}
                {card.news.length > 0 && <EvidenceLinks title="최근 뉴스" items={card.news.slice(0, 3)} />}
                {card.warnings.length > 0 && <div className="rounded border border-amber-500/20 bg-amber-500/5 px-3 py-2 text-xs text-amber-200">{card.warnings.join(' · ')}</div>}
              </CardContent>
            </Card>;
          })}
        </div>
        {advisory?.summary.disclaimer && <p className="pb-4 text-xs text-muted-foreground">{advisory.summary.disclaimer}</p>}
      </div>
    </section>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return <div className="rounded-md border border-border/60 p-2"><div className="text-xs text-muted-foreground">{label}</div><div className="mt-1 font-semibold tabular-nums">{value}</div></div>;
}
function SignalList({ title, signals, empty, positive = false }: { title: string; signals: string[]; empty: string; positive?: boolean }) {
  return <div><strong className={positive ? 'text-emerald-300' : 'text-red-300'}>{title}</strong><ul className="mt-1 space-y-1 text-xs text-muted-foreground">{signals.length ? signals.map(signal => <li key={signal}>• {signal}</li>) : <li>• {empty}</li>}</ul></div>;
}
function EvidenceLinks({ title, items }: { title: string; items: LinkEvidence[] }) {
  const safeItems = items.filter(item => {
    try {
      return ['http:', 'https:'].includes(new URL(item.url).protocol);
    } catch {
      return false;
    }
  });
  if (!safeItems.length) return null;
  return <div><div className="mb-2 flex items-center gap-2 font-semibold"><Newspaper size={14} />{title}</div><div className="space-y-2">{safeItems.map(item => <a key={`${item.url}-${item.title}`} href={item.url} target="_blank" rel="noreferrer" className="flex items-start justify-between gap-3 rounded border border-border/50 p-2 text-xs hover:bg-muted/50"><span><span className="block text-foreground">{item.title}</span><span className="text-muted-foreground">{item.source}{item.date ? ` · ${item.date}` : ''}</span></span><ExternalLink size={13} className="mt-0.5 shrink-0" /></a>)}</div></div>;
}
