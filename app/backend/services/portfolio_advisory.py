import json
import math
import os
import xml.etree.ElementTree as ET
from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from urllib.parse import quote_plus, urlsplit
from zipfile import ZipFile

import httpx
from pydantic import BaseModel

from src.data.models import Price
from src.llm.copilot_cli import CopilotCLIChatModel
from src.utils.llm import extract_json_from_response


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
            try:
                external_fundamentals, external_source = self.external_evidence.financials(position)
            except Exception as error:
                external_fundamentals, external_source = {}, "external_unavailable"
                warnings.append(f"외부 재무 데이터 없음: {type(error).__name__}")
            if external_fundamentals:
                fundamentals.update(external_fundamentals)
                fundamentals_source = external_source
            try:
                news = self.external_evidence.news(position)
            except Exception as error:
                news = []
                warnings.append(f"뉴스 데이터 없음: {type(error).__name__}")
            try:
                filings = getattr(self.external_evidence, "filings", lambda _position: [])(position)
            except Exception as error:
                filings = []
                warnings.append(f"공시 데이터 없음: {type(error).__name__}")
            if external_source == "dart_not_configured":
                warnings.append("DART API 키 미설정")
            if external_source == "sec_user_agent_not_configured":
                warnings.append("SEC User-Agent 미설정")
            source_warnings = {
                "dart_mapping_unavailable": "DART 종목 매핑 데이터 없음",
                "dart_no_data": "DART 재무 데이터 없음",
                "sec_mapping_unavailable": "SEC 종목 매핑 데이터 없음",
                "sec_no_data": "SEC 재무 데이터 없음",
                "external_unavailable": "외부 재무 데이터 없음",
            }
            if external_source in source_warnings:
                warnings.append(source_warnings[external_source])
            if not news:
                warnings.append("뉴스 데이터 없음")
            evidence.append({
                "symbol": position.symbol, "name": position.name, "currency": position.currency.value,
                "quantity": position.quantity, "average_cost": position.average_cost,
                "current_price": position.current_price,
                "technical": calculate_market_evidence(prices, position.average_cost, position.current_price),
                "fundamentals": fundamentals, "fundamentals_source": fundamentals_source or external_source,
                "news": news, "filings": filings, "warnings": warnings,
            })
        packet = {"evidence": evidence, "instruction": "근거에 없는 사실은 추측하지 말고 데이터 부족으로 표시"}
        return {
            "as_of": datetime.now(UTC).isoformat(),
            "evidence": evidence,
            "daily_brief": [build_daily_decision_card(item) for item in evidence],
            "summary": self.summarizer(packet),
        }


def build_daily_decision_card(item: dict) -> dict:
    technical = item.get("technical") or {}
    fundamentals = item.get("fundamentals") or {}
    warnings = item.get("warnings") or []
    pnl = technical.get("unrealized_pnl_percent")
    volatility = technical.get("annualized_volatility_percent")
    return_20d = technical.get("return_20d_percent")
    net_income = fundamentals.get("net_income")
    roe = fundamentals.get("return_on_equity")

    positive_signals = []
    negative_signals = []
    if pnl is not None and pnl >= 10:
        positive_signals.append(f"평가수익 {pnl:.1f}%")
    elif pnl is not None and pnl <= -20:
        negative_signals.append(f"평가손실 {pnl:.1f}%")
    if return_20d is not None and return_20d >= 5:
        positive_signals.append(f"20일 추세 +{return_20d:.1f}%")
    elif return_20d is not None and return_20d <= -5:
        negative_signals.append(f"20일 추세 {return_20d:.1f}%")
    if net_income is not None and net_income > 0:
        positive_signals.append("최근 순이익 흑자")
    elif net_income is not None and net_income < 0:
        negative_signals.append("최근 보고기간 순손실")
    if roe is not None and roe < 0:
        negative_signals.append(f"ROE {roe:.1f}%")
    if volatility is not None and volatility >= 60:
        negative_signals.append(f"높은 변동성 {volatility:.1f}%")

    loss_and_weak_fundamentals = (
        pnl is not None and pnl <= -35 and
        roe is not None and roe < 0
    )
    if loss_and_weak_fundamentals:
        decision, risk_level = "비중 축소 검토", "높음"
    elif (pnl is not None and pnl <= -20) or (volatility is not None and volatility >= 60):
        decision, risk_level = "신규매수 보류", "높음"
    elif pnl is not None and pnl >= 20:
        decision, risk_level = "수익 보호", "보통"
    else:
        decision, risk_level = "보유 점검", "보통"

    observations = int(technical.get("observations") or 0)
    has_external_gap = any("미설정" in warning or "데이터 없음" in warning for warning in warnings)
    if observations >= 60 and fundamentals and not has_external_gap:
        quality = "충분"
    elif observations or fundamentals or item.get("news") or item.get("filings"):
        quality = "부분"
    else:
        quality = "부족"

    return {
        "symbol": item.get("symbol"),
        "name": item.get("name"),
        "currency": item.get("currency"),
        "decision": decision,
        "risk_level": risk_level,
        "evidence_quality": quality,
        "positive_signals": positive_signals,
        "negative_signals": negative_signals,
        "technical": technical,
        "fundamentals": fundamentals,
        "news": _safe_evidence_links(item.get("news") or []),
        "filings": _safe_evidence_links(item.get("filings") or []),
        "warnings": warnings,
    }


def _safe_evidence_links(items: list[dict]) -> list[dict]:
    safe = []
    for item in items:
        url = str(item.get("url", "")).strip()
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            continue
        safe.append({**item, "url": url})
    return safe


class ExternalEvidence:
    def __init__(self, http_client: httpx.Client | None = None):
        self.http_client = http_client or httpx.Client(timeout=10, follow_redirects=True)
        self._dart_codes: dict[str, str] | None = None
        self._sec_tickers: dict[str, int] | None = None

    def financials(self, position):
        if position.currency.value == "KRW":
            return self._dart_financials(position.symbol)
        return self._sec_financials(position.symbol)

    def _dart_financials(self, symbol: str):
        api_key = os.getenv("DART_API_KEY", "").strip()
        if not api_key:
            return {}, "dart_not_configured"
        corp_code = self._dart_corp_codes(api_key).get(symbol.zfill(6))
        if not corp_code:
            return {}, "dart_mapping_unavailable"
        account_map = {
            "매출액": "revenue", "영업수익": "revenue", "영업이익": "operating_income",
            "당기순이익": "net_income", "자산총계": "total_assets", "부채총계": "total_liabilities",
        }
        for year, report_code in _dart_report_candidates(date.today()):
            response = self.http_client.get(
                "https://opendart.fss.or.kr/api/fnlttSinglAcnt.json",
                params={"crtfc_key": api_key, "corp_code": corp_code, "bsns_year": year, "reprt_code": report_code},
            )
            response.raise_for_status()
            payload = response.json()
            if payload.get("status") == "020":
                raise RuntimeError("DART request limit reached")
            if payload.get("status") != "000":
                continue
            rows = payload.get("list", [])
            consolidated = [row for row in rows if row.get("fs_div") == "CFS"]
            if consolidated:
                rows = consolidated
            result = {}
            for row in rows:
                key = account_map.get(str(row.get("account_nm", "")).strip())
                value = _statement_number(row.get("thstrm_amount"))
                if key and value is not None and key not in result:
                    result[key] = value
            if result:
                return result, "dart"
        return {}, "dart_no_data"

    def _dart_corp_codes(self, api_key: str) -> dict[str, str]:
        if self._dart_codes is not None:
            return self._dart_codes
        self._dart_codes = {}
        response = self.http_client.get(
            "https://opendart.fss.or.kr/api/corpCode.xml", params={"crtfc_key": api_key}
        )
        response.raise_for_status()
        with ZipFile(BytesIO(response.content)) as archive:
            root = ET.fromstring(archive.read("CORPCODE.xml"))
        self._dart_codes = {
            (item.findtext("stock_code") or "").strip(): (item.findtext("corp_code") or "").strip()
            for item in root.findall(".//list") if (item.findtext("stock_code") or "").strip()
        }
        return self._dart_codes

    def _sec_financials(self, symbol: str):
        user_agent = os.getenv("SEC_USER_AGENT", "").strip()
        if not user_agent:
            return {}, "sec_user_agent_not_configured"
        cik = self._sec_cik(symbol, user_agent)
        if cik is None:
            return {}, "sec_mapping_unavailable"
        response = self.http_client.get(
            f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json",
            headers={"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"},
        )
        response.raise_for_status()
        facts = response.json().get("facts", {}).get("us-gaap", {})
        concepts = {
            "revenue": ("Revenues", "SalesRevenueNet"),
            "net_income": ("NetIncomeLoss",),
            "total_assets": ("Assets",),
            "total_liabilities": ("Liabilities",),
        }
        result = {}
        for key, candidates in concepts.items():
            entries = []
            for concept in candidates:
                units = facts.get(concept, {}).get("units", {})
                entries.extend(units.get("USD", []))
            latest = _latest_sec_fact(entries, duration=key in {"revenue", "net_income"})
            if latest:
                result[key] = float(latest["val"])
        return (result, "sec") if result else ({}, "sec_no_data")

    def _sec_cik(self, symbol: str, user_agent: str) -> int | None:
        if self._sec_tickers is None:
            self._sec_tickers = {}
            response = self.http_client.get(
                "https://www.sec.gov/files/company_tickers.json", headers={"User-Agent": user_agent}
            )
            response.raise_for_status()
            self._sec_tickers = {
                str(item.get("ticker", "")).upper(): int(item["cik_str"])
                for item in response.json().values() if item.get("ticker") and item.get("cik_str") is not None
            }
        return self._sec_tickers.get(symbol.upper())

    def filings(self, position):
        if position.currency.value == "KRW":
            return self._dart_filings(position.symbol)
        return self._sec_filings(position.symbol)

    def _dart_filings(self, symbol: str) -> list[dict]:
        api_key = os.getenv("DART_API_KEY", "").strip()
        if not api_key:
            return []
        corp_code = self._dart_corp_codes(api_key).get(symbol.zfill(6))
        if not corp_code:
            return []
        response = self.http_client.get(
            "https://opendart.fss.or.kr/api/list.json",
            params={
                "crtfc_key": api_key, "corp_code": corp_code,
                "bgn_de": (date.today() - timedelta(days=45)).strftime("%Y%m%d"),
                "end_de": date.today().strftime("%Y%m%d"), "page_count": 10,
            },
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("status") != "000":
            return []
        return [{
            "title": row.get("report_nm", "공시"), "date": row.get("rcept_dt", ""),
            "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={row.get('rcept_no', '')}", "source": "DART",
        } for row in payload.get("list", [])[:5]]

    def _sec_filings(self, symbol: str) -> list[dict]:
        user_agent = os.getenv("SEC_USER_AGENT", "").strip()
        if not user_agent:
            return []
        cik = self._sec_cik(symbol, user_agent)
        if cik is None:
            return []
        response = self.http_client.get(
            f"https://data.sec.gov/submissions/CIK{cik:010d}.json", headers={"User-Agent": user_agent}
        )
        response.raise_for_status()
        recent = response.json().get("filings", {}).get("recent", {})
        result = []
        for form, filed, accession, document in zip(
            recent.get("form", []), recent.get("filingDate", []),
            recent.get("accessionNumber", []), recent.get("primaryDocument", []),
        ):
            if form not in {"10-K", "10-Q", "8-K"}:
                continue
            accession_path = accession.replace("-", "")
            result.append({
                "title": form, "date": filed, "source": "SEC EDGAR",
                "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession_path}/{document}",
            })
            if len(result) == 5:
                break
        return result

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


def _statement_number(value) -> float | None:
    if value in (None, "", "-"):
        return None
    try:
        return float(str(value).replace(",", "").replace(" ", ""))
    except ValueError:
        return None


def _dart_report_candidates(today: date) -> list[tuple[int, str]]:
    current = today.year
    candidates: list[tuple[int, str]] = []
    if today.month >= 11:
        candidates.append((current, "11014"))
    if today.month >= 8:
        candidates.append((current, "11012"))
    if today.month >= 5:
        candidates.append((current, "11013"))
    candidates.append((current - 1, "11011"))
    return candidates


def _latest_sec_fact(entries: list[dict], duration: bool) -> dict | None:
    eligible = [
        entry for entry in entries
        if entry.get("form") in {"10-K", "10-Q"}
        and entry.get("val") is not None
        and entry.get("end")
    ]
    if not eligible:
        return None
    latest_end = max(str(entry["end"]) for entry in eligible)
    same_period = [entry for entry in eligible if str(entry["end"]) == latest_end]
    if duration:
        with_start = [entry for entry in same_period if entry.get("start")]
        if with_start:
            latest_start = max(str(entry["start"]) for entry in with_start)
            same_period = [entry for entry in with_start if str(entry["start"]) == latest_start]
    return max(same_period, key=lambda entry: str(entry.get("filed", "")))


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