from types import SimpleNamespace

from app.backend.models.portfolio import AssetType, Currency, PortfolioPositionInput
from app.backend.services.portfolio_advisory import PortfolioAdvisoryService
from src.data.models import Price


class FakeKiwoom:
    def fetch_daily_prices(self, symbol, currency, start_date, end_date):
        return [Price(open=100+i, high=102+i, low=99+i, close=101+i, volume=1000+i, time=f'2026-06-{i+1:02d}') for i in range(25)]

    def fetch_basic_metrics(self, symbol, currency):
        return {'price_to_earnings_ratio': 10.0} if currency == 'KRW' else {}


class FakeExternalEvidence:
    def financials(self, position):
        return ({'revenue': 1000.0}, 'sec') if position.currency == Currency.USD else ({}, 'dart_not_configured')

    def news(self, position):
        return [{'title': f'{position.name} news', 'source': 'rss', 'url': 'https://example.com'}]


def test_advisory_uses_deterministic_evidence_and_calls_summarizer_once():
    positions = [
        PortfolioPositionInput(symbol='005930', name='삼성전자', asset_type=AssetType.STOCK, quantity=2, average_cost=100, current_price=120, currency=Currency.KRW, source='kiwoom', external_id='KRX:005930'),
        PortfolioPositionInput(symbol='AAPL', name='Apple', asset_type=AssetType.STOCK, quantity=1, average_cost=200, current_price=220, currency=Currency.USD, source='kiwoom', external_id='US:AAPL'),
    ]
    calls = []
    def summarize(packet):
        calls.append(packet)
        return {'overall_view': '중립', 'priority_actions': ['검토'], 'risk_notes': ['변동성'], 'position_views': {'005930': '보유', 'AAPL': '보유'}, 'disclaimer': '참고용'}

    report = PortfolioAdvisoryService(FakeKiwoom(), FakeExternalEvidence(), summarize).analyze(positions)

    assert len(calls) == 1
    assert len(report['evidence']) == 2
    assert report['evidence'][0]['technical']['observations'] == 25
    assert report['evidence'][0]['fundamentals']['price_to_earnings_ratio'] == 10.0
    assert report['evidence'][1]['fundamentals_source'] == 'sec'
    assert report['summary']['overall_view'] == '중립'


def test_advisory_marks_missing_data_instead_of_inventing_it():
    position = PortfolioPositionInput(symbol='005930', name='삼성전자', asset_type=AssetType.STOCK, quantity=2, average_cost=100, current_price=120, currency=Currency.KRW, source='kiwoom', external_id='KRX:005930')
    external = SimpleNamespace(financials=lambda _p: ({}, 'dart_not_configured'), news=lambda _p: [])
    report = PortfolioAdvisoryService(FakeKiwoom(), external, lambda _packet: {'overall_view': '데이터 부족'}).analyze([position])

    assert 'DART API 키 미설정' in report['evidence'][0]['warnings']
    assert '뉴스 데이터 없음' in report['evidence'][0]['warnings']
