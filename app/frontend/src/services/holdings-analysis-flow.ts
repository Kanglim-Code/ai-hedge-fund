import { MarkerType } from '@xyflow/react';

import { CreateFlowRequest } from '@/services/flow-service';

export interface AnalysisHolding {
  id: number;
  symbol: string;
  name: string;
  asset_type: 'stock' | 'crypto' | 'cash';
  quantity: number;
  average_cost: number;
  current_price: number;
  currency: 'KRW' | 'USD' | 'JPY';
  source: string;
}

const ANALYSTS = [
  { key: 'fundamentals_analyst', name: 'Fundamentals Analyst' },
  { key: 'valuation_analyst', name: 'Valuation Analyst' },
  { key: 'technical_analyst', name: 'Technical Analyst' },
  { key: 'news_sentiment_analyst', name: 'News Sentiment Analyst' },
  { key: 'warren_buffett', name: 'Warren Buffett' },
  { key: 'nassim_taleb', name: 'Nassim Taleb' },
] as const;

function suffix(): string {
  return Math.random().toString(36).slice(2, 8).padEnd(6, '0');
}

export function buildHoldingsAnalysisFlow(holdings: AnalysisHolding[]): CreateFlowRequest {
  const stocks = holdings.filter(holding =>
    holding.source === 'kiwoom' && holding.asset_type === 'stock' && holding.quantity > 0,
  );
  if (stocks.length === 0) throw new Error('분석할 키움 보유주식이 없습니다.');

  const inputId = `portfolio-start-node_${suffix()}`;
  const managerId = `portfolio_manager_${suffix()}`;
  const positions = stocks.map(holding => ({
    ticker: holding.symbol,
    quantity: String(holding.quantity),
    tradePrice: String(holding.average_cost),
  }));

  const input = {
    id: inputId,
    type: 'portfolio-start-node',
    position: { x: 0, y: 250 },
    data: {
      name: 'Portfolio Input',
      description: '키움 보유주식에서 자동으로 생성된 분석 입력입니다.',
      status: 'Idle',
      internal_state: {
        positions,
        initialCash: '0',
        runMode: 'single',
      },
    },
  };
  const analystNodes = ANALYSTS.map((analyst, index) => ({
    id: `${analyst.key}_${suffix()}`,
    type: 'agent-node',
    position: { x: 430, y: index * 190 - 220 },
    data: { name: analyst.name, description: '보유주식 자동 분석', status: 'Idle' },
  }));
  const manager = {
    id: managerId,
    type: 'portfolio-manager-node',
    position: { x: 860, y: 250 },
    data: {
      name: 'Portfolio Manager',
      description: '분석가 의견을 종합해 보유 포트폴리오 보고서를 생성합니다.',
      status: 'Idle',
    },
  };
  const edge = (source: string, target: string) => ({
    id: `${source}-${target}`,
    source,
    target,
    markerEnd: { type: MarkerType.ArrowClosed },
  });
  const edges = analystNodes.flatMap(node => [edge(inputId, node.id), edge(node.id, managerId)]);
  const nodeStates = { [inputId]: input.data.internal_state };

  return {
    name: '내 보유주식 분석',
    description: `${stocks.length}개 키움 보유주식 자동 분석 플로우`,
    nodes: [input, ...analystNodes, manager],
    edges,
    viewport: { x: 60, y: 40, zoom: 0.65 },
    data: { nodeStates },
    tags: ['portfolio', 'kiwoom', 'auto-analysis'],
  };
}
