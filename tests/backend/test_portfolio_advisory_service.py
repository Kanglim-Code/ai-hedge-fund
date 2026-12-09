from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile

from app.backend.models.portfolio import AssetType, Currency, PortfolioPositionInput
from app.backend.services.portfolio_advisory import (
    ExternalEvidence,
    PortfolioAdvisoryService,
    build_daily_decision_card,
)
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


def test_external_disclosure_failure_does_not_abort_daily_report():
    position = PortfolioPositionInput(symbol='AAPL', name='Apple', asset_type=AssetType.STOCK, quantity=1, average_cost=100, current_price=90, currency=Currency.USD, source='kiwoom', external_id='US:AAPL')
    external = SimpleNamespace(
        financials=lambda _p: (_ for _ in ()).throw(RuntimeError('SEC unavailable')),
        news=lambda _p: [],
        filings=lambda _p: (_ for _ in ()).throw(RuntimeError('SEC unavailable')),
    )

    report = PortfolioAdvisoryService(FakeKiwoom(), external, lambda _packet: {'overall_view': '데이터 부족'}).analyze([position])

    assert report['daily_brief'][0]['evidence_quality'] == '부분'
    assert '외부 재무 데이터 없음: RuntimeError' in report['evidence'][0]['warnings']
    assert '공시 데이터 없음: RuntimeError' in report['evidence'][0]['warnings']


def test_advisory_builds_daily_decision_cards_from_evidence():
    risky = PortfolioPositionInput(symbol='RISK', name='위험기업', asset_type=AssetType.STOCK, quantity=10, average_cost=200, current_price=100, currency=Currency.KRW, source='kiwoom', external_id='KRX:RISK')
    external = SimpleNamespace(
        financials=lambda _p: ({'net_income': -100.0, 'return_on_equity': -30.0}, 'dart'),
        news=lambda _p: [{'title': '위험기업 실적 악화', 'source': 'rss', 'url': 'https://example.com/risk'}],
        filings=lambda _p: [{'title': '분기보고서', 'date': '2026-12-08', 'url': 'https://example.com/filing'}],
    )

    report = PortfolioAdvisoryService(FakeKiwoom(), external, lambda _packet: {'overall_view': '점검'}).analyze([risky])

    card = report['daily_brief'][0]
    assert card['symbol'] == 'RISK'
    assert card['name'] == '위험기업'
    assert card['decision'] == '비중 축소 검토'
    assert card['risk_level'] == '높음'
    assert card['evidence_quality'] == '부분'
    assert '최근 보고기간 순손실' in card['negative_signals']
    assert card['filings'][0]['title'] == '분기보고서'
    assert report['as_of']


def test_daily_card_drops_non_http_evidence_links():
    card = build_daily_decision_card({
        'symbol': 'SAFE', 'name': '안전기업', 'currency': 'KRW',
        'technical': {}, 'fundamentals': {}, 'warnings': [],
        'news': [
            {'title': 'unsafe', 'source': 'rss', 'url': 'javascript:alert(1)'},
            {'title': 'safe', 'source': 'rss', 'url': 'https://example.com/news'},
        ],
        'filings': [{'title': 'unsafe', 'source': 'dart', 'url': 'data:text/html,bad'}],
    })

    assert [item['title'] for item in card['news']] == ['safe']
    assert card['filings'] == []


def test_missing_external_source_is_explicitly_marked():
    position = PortfolioPositionInput(symbol='AAPL', name='Apple', asset_type=AssetType.STOCK, quantity=1, average_cost=100, current_price=90, currency=Currency.USD, source='kiwoom', external_id='US:AAPL')
    external = SimpleNamespace(financials=lambda _p: ({}, 'sec_no_data'), news=lambda _p: [], filings=lambda _p: [])

    report = PortfolioAdvisoryService(FakeKiwoom(), external, lambda _packet: {'overall_view': '데이터 부족'}).analyze([position])

    assert 'SEC 재무 데이터 없음' in report['evidence'][0]['warnings']


class EvidenceResponse:
    def __init__(self, payload=None, content=b''):
        self.payload = payload
        self.content = content

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class EvidenceHttp:
    def __init__(self, dart_zip=b''):
        self.dart_zip = dart_zip

    def get(self, url, **kwargs):
        if url.endswith('company_tickers.json'):
            return EvidenceResponse({'0': {'ticker': 'AAPL', 'cik_str': 320193}})
        if '/companyfacts/' in url:
            return EvidenceResponse({'facts': {'us-gaap': {
                'Revenues': {'units': {'USD': [
                    {'val': 999.0, 'form': '10-Q', 'filed': '2026-11-01', 'start': '2026-01-01', 'end': '2026-09-30'},
                    {'val': 123.0, 'form': '10-Q', 'filed': '2026-11-01', 'start': '2026-07-01', 'end': '2026-09-30'},
                ]}},
                'NetIncomeLoss': {'units': {'USD': [{'val': 10.0, 'form': '10-Q', 'filed': '2026-11-01', 'start': '2026-07-01', 'end': '2026-09-30'}]}},
            }}})
        if '/submissions/' in url:
            return EvidenceResponse({'filings': {'recent': {
                'form': ['10-Q'], 'filingDate': ['2026-11-01'], 'accessionNumber': ['0000320193-26-000001'],
                'primaryDocument': ['report.htm'],
            }}})
        if url.endswith('corpCode.xml'):
            return EvidenceResponse(content=self.dart_zip)
        if url.endswith('fnlttSinglAcnt.json'):
            return EvidenceResponse({'status': '000', 'list': [
                {'account_nm': '매출액', 'thstrm_amount': '1,000'},
                {'account_nm': '당기순이익', 'thstrm_amount': '-100'},
            ]})
        if url.endswith('list.json'):
            return EvidenceResponse({'status': '000', 'list': [
                {'report_nm': '분기보고서', 'rcept_dt': '20261208', 'rcept_no': '20261208000001'},
            ]})
        raise AssertionError(url)


def test_sec_evidence_loads_company_facts_and_recent_filings(monkeypatch):
    monkeypatch.setenv('SEC_USER_AGENT', 'AI Finance test@example.com')
    position = PortfolioPositionInput(symbol='AAPL', name='Apple', asset_type=AssetType.STOCK, quantity=1, average_cost=100, current_price=120, currency=Currency.USD, source='kiwoom', external_id='US:AAPL')
    evidence = ExternalEvidence(EvidenceHttp())

    financials, source = evidence.financials(position)
    filings = evidence.filings(position)

    assert source == 'sec'
    assert financials['revenue'] == 123.0
    assert financials['net_income'] == 10.0
    assert filings[0]['title'] == '10-Q'
    assert filings[0]['url'].startswith('https://www.sec.gov/Archives/edgar/data/320193/')


def test_dart_evidence_maps_stock_code_and_loads_disclosures(monkeypatch):
    monkeypatch.setenv('DART_API_KEY', 'test-key')
    archive = BytesIO()
    with ZipFile(archive, 'w') as zipped:
        zipped.writestr('CORPCODE.xml', '<result><list><corp_code>00126380</corp_code><corp_name>삼성전자</corp_name><stock_code>005930</stock_code></list></result>')
    position = PortfolioPositionInput(symbol='005930', name='삼성전자', asset_type=AssetType.STOCK, quantity=1, average_cost=100, current_price=120, currency=Currency.KRW, source='kiwoom', external_id='KRX:005930')
    evidence = ExternalEvidence(EvidenceHttp(archive.getvalue()))

    financials, source = evidence.financials(position)
    filings = evidence.filings(position)

    assert source == 'dart'
    assert financials['revenue'] == 1000.0
    assert financials['net_income'] == -100.0
    assert filings[0]['title'] == '분기보고서'
    assert filings[0]['url'].endswith('20261208000001')
