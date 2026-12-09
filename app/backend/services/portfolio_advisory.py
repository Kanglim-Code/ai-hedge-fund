import math
import json
import os
from datetime import date, timedelta
from urllib.parse import quote_plus

import httpx
from pydantic import BaseModel

from src.llm.copilot_cli import CopilotCLIChatModel
from src.utils.llm import extract_json_from_response

from src.data.models import Price


class PortfolioAdvisoryService:
    def __init__(self, market_data, external_evidence, summarizer):
        self.market_data = market_data
        self.external_evidence = external_evidence
        self.summarizer = summarizer

    def analyze(self, positions) -> dict:
        evidence = []
        end_date = date.today()
        start_date = end_date - timedelta(days=365)
        for position in positions:
            warnings = []
            try:
                prices = self.market_data.fetch_daily_prices(
                    position.symbol, position.currency.value, start_date.isoformat(), end_date.isoformat()
                )
            except Exception as error:
                prices = []
                warnings.append(f"키움 차트 데이터 없음: {type(error).__name__}")
            try:
                fundamentals = self.market_data.fetch_basic_metrics(position.symbol, position.currency.value)
            except Exception as error:
                fundamentals = {}
                warnings.append(f"키움 기초지표 없음: {type(error).__name__}")
            fundamentals_source = "kiwoom" if fundamentals else ""
            external_fundamentals, external_source = self.external_evidence.financials(position)
            if external_fundamentals:
                fundamentals.update(external_fundamentals)
                fundamentals_source = external_source
            news = self.external_evidence.news(position)
            if external_source == "dart_not_configured":
                warnings.append("DART API 키 미설정")
            if external_source == "sec_user_agent_not_configured":
                warnings.append("SEC User-Agent 미설정")
            if not news:
                warnings.append("뉴스 데이터 없음")
            evidence.append({
                "symbol": position.symbol, "name": position.name, "currency": position.currency.value,
                "quantity": position.quantity, "average_cost": position.average_cost,
                "current_price": position.current_price,
                "technical": calculate_market_evidence(prices, position.average_cost, position.current_price),
                "fundamentals": fundamentals, "fundamentals_source": fundamentals_source or external_source,
                "news": news, "warnings": warnings,
            })
        packet = {"evidence": evidence, "instruction": "근거에 없는 사실은 추측하지 말고 데이터 부족으로 표시"}
        return {"evidence": evidence, "summary": self.summarizer(packet)}


class ExternalEvidence:
    def __init__(self, http_client: httpx.Client | None = None):
        self.http_client = http_client or httpx.Client(timeout=10, follow_redirects=True)

    def financials(self, position):
        if position.currency.value == "KRW":
            return ({}, "dart_not_configured" if not os.getenv("DART_API_KEY") else "dart_mapping_unavailable")
        if not os.getenv("SEC_USER_AGENT"):
            return {}, "sec_user_agent_not_configured"
        return {}, "sec_mapping_unavailable"

    def news(self, position):
        query = quote_plus(f'"{position.name}" OR "{position.symbol}" stock')
        url = f"https://news.google.com/rss/search?q={query}&hl=ko&gl=KR&ceid=KR:ko"
        try:
            response = self.http_client.get(url)
            response.raise_for_status()
            import xml.etree.ElementTree as ET
            root = ET.fromstring(response.content)
            return [
                {"title": item.findtext("title") or "", "source": "Google News RSS", "url": item.findtext("link") or ""}
                for item in root.findall(".//item")[:5]
            ]
        except Exception:
            return []


class AdvisorySummary(BaseModel):
    overall_view: str
    priority_actions: list[str]
    risk_notes: list[str]
    position_views: dict[str, str]
    disclaimer: str


def summarize_with_copilot(packet: dict) -> dict:
    compact_evidence = []
    for item in packet.get("evidence", []):
        compact_evidence.append({
            "symbol": item.get("symbol"),
            "name": item.get("name"),
            "quantity": item.get("quantity"),
            "average_cost": item.get("average_cost"),
            "current_price": item.get("current_price"),
            "technical": item.get("technical"),
            "fundamentals": item.get("fundamentals"),
            "fundamentals_source": item.get("fundamentals_source"),
            "news_titles": [news.get("title", "")[:160] for news in item.get("news", [])[:2]],
            "warnings": item.get("warnings"),
        })
    prompt = (
        "당신은 읽기 전용 포트폴리오 자문 요약기입니다. 주문을 실행하거나 단정하지 마세요. "
        "제공된 증거만 사용하고 누락은 데이터 부족이라고 쓰세요. 다음 JSON 스키마만 반환하세요: "
        '{"overall_view":str,"priority_actions":[str],"risk_notes":[str],'
        '"position_views":{"symbol":str},"disclaimer":str}. 증거: '
        + json.dumps(compact_evidence, ensure_ascii=False, default=str, separators=(",", ":"))
    )
    response = CopilotCLIChatModel(timeout_seconds=300).invoke(prompt)
    parsed = extract_json_from_response(response.content)
    if not parsed:
        raise RuntimeError("Copilot CLI 응답에서 JSON을 찾지 못했습니다.")
    return AdvisorySummary(**parsed).model_dump()


def build_advisory_report(positions, settings) -> dict:
    if not settings.kiwoom_app_key or not settings.kiwoom_secret_key:
        raise RuntimeError("키움 API가 설정되지 않았습니다.")
    from app.backend.integrations.kiwoom import KiwoomClient
    client = KiwoomClient(settings.kiwoom_app_key, settings.kiwoom_secret_key, settings.kiwoom_mock)
    external = ExternalEvidence()
    try:
        return PortfolioAdvisoryService(client, external, summarize_with_copilot).analyze(positions)
    finally:
        client.close()
        external.http_client.close()


def calculate_market_evidence(
    prices: list[Price], average_cost: float, current_price: float
) -> dict[str, float | int | str | None]:
    closes = [price.close for price in prices]
    returns = [closes[index] / closes[index - 1] - 1 for index in range(1, len(closes)) if closes[index - 1]]
    gains = [max(value, 0.0) for value in returns[-14:]]
    losses = [max(-value, 0.0) for value in returns[-14:]]
    avg_gain = sum(gains) / len(gains) if gains else 0.0
    avg_loss = sum(losses) / len(losses) if losses else 0.0
    rsi = 100.0 if avg_loss == 0 and avg_gain else (100 - 100 / (1 + avg_gain / avg_loss) if avg_loss else None)
    return_20d = (closes[-1] / closes[-20] - 1) * 100 if len(closes) >= 20 and closes[-20] else None
    volatility = None
    if len(returns) > 1:
        mean = sum(returns) / len(returns)
        variance = sum((value - mean) ** 2 for value in returns) / (len(returns) - 1)
        volatility = math.sqrt(variance) * math.sqrt(252) * 100
    return {
        "data_status": "complete" if len(prices) >= 60 else "partial",
        "observations": len(prices),
        "return_20d_percent": return_20d,
        "annualized_volatility_percent": volatility,
        "rsi_14": rsi,
        "unrealized_pnl_percent": ((current_price / average_cost) - 1) * 100 if average_cost else None,
    }