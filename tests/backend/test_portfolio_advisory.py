import json

import httpx

from app.backend.integrations.kiwoom import KiwoomClient
from app.backend.services.portfolio_advisory import calculate_market_evidence
from src.data.models import Price


def test_kiwoom_fetches_domestic_daily_prices_and_basic_metrics():
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == '/oauth2/token':
            return httpx.Response(200, json={'token': 'token'})
        if request.headers['api-id'] == 'ka10081':
            assert request.url.path == '/api/dostk/chart'
            assert json.loads(request.content) == {'stk_cd': '005930', 'base_dt': '20260812', 'upd_stkpc_tp': '1'}
            return httpx.Response(200, json={'stk_dt_pole_chart_qry': [
                {'dt': '20260812', 'open_pric': '+71000', 'high_pric': '+73000', 'low_pric': '+70000', 'cur_prc': '+72000', 'trde_qty': '1000'},
                {'dt': '20260811', 'open_pric': '+70000', 'high_pric': '+72000', 'low_pric': '+69000', 'cur_prc': '+71000', 'trde_qty': '900'},
            ], 'return_code': 0}, headers={'cont-yn': 'N'})
        assert request.headers['api-id'] == 'ka10001'
        assert request.url.path == '/api/dostk/stkinfo'
        return httpx.Response(200, json={
            'stk_cd': '005930', 'stk_nm': '삼성전자', 'per': '12.3', 'pbr': '1.4', 'eps': '5800',
            'roe': '11.2', 'bps': '51000', 'sale_amt': '3000000', 'bus_pro': '250000', 'cup_nga': '200000',
            'return_code': 0,
        })

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        client = KiwoomClient('key', 'secret', http_client=http_client)
        prices = client.fetch_daily_prices('005930', 'KRW', '2026-05-01', '2026-08-12')
        metrics = client.fetch_basic_metrics('005930', 'KRW')

    assert [price.time for price in prices] == ['2026-08-11', '2026-08-12']
    assert prices[-1].close == 72000
    assert metrics['price_to_earnings_ratio'] == 12.3
    assert metrics['operating_income'] == 250000


def test_kiwoom_fetches_us_daily_prices_by_trying_documented_exchanges():
    exchanges = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == '/oauth2/token':
            return httpx.Response(200, json={'token': 'token'})
        body = json.loads(request.content)
        exchanges.append(body['stex_tp'])
        if body['stex_tp'] == 'NY':
            return httpx.Response(200, json={'result_list': [
                {'dt': '20260812', 'open_pric': '220.0', 'high_pric': '225.0', 'low_pric': '218.0', 'cur_prc': '224.0', 'acc_trde_qty': '100'},
            ], 'return_code': 0}, headers={'cont-yn': 'N'})
        return httpx.Response(200, json={'result_list': [], 'return_code': 1903, 'return_msg': '종목 정보가 없습니다'}, headers={'cont-yn': 'N'})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        prices = KiwoomClient('key', 'secret', http_client=http_client).fetch_daily_prices(
            'AAPL', 'USD', '2026-05-01', '2026-08-12'
        )

    assert exchanges == ['ND', 'NY']
    assert prices[0].close == 224.0


def test_calculate_market_evidence_is_deterministic_and_reports_short_history():
    prices = [
        Price(open=100 + i, high=102 + i, low=99 + i, close=101 + i, volume=1000 + i, time=f'2026-07-{i + 1:02d}')
        for i in range(20)
    ]
    evidence = calculate_market_evidence(prices, average_cost=105, current_price=120)

    assert evidence['data_status'] == 'partial'
    assert evidence['observations'] == 20
    assert evidence['return_20d_percent'] > 0
    assert evidence['unrealized_pnl_percent'] > 0
    assert evidence['rsi_14'] is not None
