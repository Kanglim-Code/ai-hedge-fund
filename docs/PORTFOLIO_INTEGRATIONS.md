# 키움증권·빗썸 조회 전용 포트폴리오 연결

이 기능은 금융 API를 **조회 전용**으로 사용해 보유 주식, 코인, KRW 현금을 로컬 포트폴리오 DB로 동기화합니다. 주문·매도·출금 API는 호출하지 않습니다.

## 현재 지원 범위

| 공급자 | 조회 내용 | 원화폐 | 제약 |
|---|---|---|---|
| 키움 REST 국내 | 국내주식 계좌평가 잔고 `kt00018` | KRW | `/api/dostk/acnt` |
| 키움 REST 미국 | 미국주식 원장잔고 `ust21070` | USD | `/api/us/acnt`, 응답의 `exch_rate` 자동 저장 |
| 빗썸 API 2.0 | 전체 자산 `/v1/accounts`, KRW 티커 `/v1/ticker` | KRW | 보유 KRW는 현금, 코인은 KRW 평가 |
| 수동 포지션 | 주식·코인·현금 | KRW, USD, JPY | 환율이 없는 통화는 기준통화 합계에서 제외 |

국내주식과 미국주식은 키움 공식 문서대로 서로 다른 API를 호출합니다. 미국주식 응답의 USD 원금액을 보존하면서 `exch_rate`, `evlt_amt_krw` 등 키움의 KRW 평가 정보를 이용합니다. 별도의 환율 조회 `ust31301`(`/api/us/exchange`)도 제공되지만 실제 환전용 매수·매도 적용환율이므로, 보유자산 평가는 원장잔고 응답의 종목별 `exch_rate`를 우선 사용합니다.

- 키움 REST API: https://openapi.kiwoom.com/
- 빗썸 전체 자산 조회: https://apidocs.bithumb.com/v2.1.0/reference/전체-자산-조회
- 빗썸 인증: https://apidocs.bithumb.com/docs/인증-헤더-만들기

## 1. API 권한 발급

### 키움증권

1. 키움 REST API 사용을 신청합니다.
2. 처음에는 모의투자 App Key/Secret으로 검증합니다.
3. 이 프로젝트는 토큰 발급과 계좌 잔고 조회만 호출합니다.

### 빗썸

1. API 키를 만들 때 **자산 조회 권한만** 허용합니다.
2. 주문 및 출금 권한은 비활성화합니다.
3. 가능하면 허용 IP를 현재 PC의 공인 IP로 제한합니다.

## 2. 로컬 환경변수 설정

프로젝트 루트에서 `.env.example`을 `.env`로 복사한 뒤 본인 PC에서만 값을 입력합니다.

```bash
cp .env.example .env
```

```dotenv
PORTFOLIO_BASE_CURRENCY=KRW
FX_USD_KRW=<수동·비키움 USD 포지션에 사용할 선택적 예비 환율>
FX_JPY_KRW=<1 JPY의 KRW 환율>

KIWOOM_APP_KEY=<로컬에서 입력>
KIWOOM_SECRET_KEY=<로컬에서 입력>
KIWOOM_MOCK=true

BITHUMB_ACCESS_KEY=<로컬에서 입력>
BITHUMB_SECRET_KEY=<로컬에서 입력>
```

- 실제 키를 채팅, 이슈, 로그 또는 Git에 붙여 넣지 마세요.
- `.env`는 `.gitignore`에 포함돼 있습니다.
- `VITE_` 환경변수에 Secret을 넣지 마세요. 금융 API 호출은 백엔드에서만 수행합니다.
- 키움 미국주식은 동기화 시 키움 응답의 환율을 자동 저장하므로 `FX_USD_KRW` 없이도 KRW로 환산됩니다.
- `FX_USD_KRW`는 수동 USD 포지션 등 키움 환율이 없는 데이터의 예비 환율입니다.
- JPY는 현재 키움 미국주식 API 범위에 포함되지 않으므로 `FX_JPY_KRW`가 없으면 원화폐 합계만 표시하고 KRW 통합 합계에서 제외합니다.

## 3. DB 마이그레이션과 실행

```bash
cd app/backend
../../.venv/Scripts/python.exe -m alembic upgrade head
cd ../..
.venv/Scripts/python.exe -m uvicorn app.backend.main:app --host 127.0.0.1 --port 8000
```

기존 앱이 `Base.metadata.create_all()`로 DB를 만들었지만 Alembic revision이 비어 있는 경우에는 기존 스키마를 다시 생성하려다 실패할 수 있습니다. **테이블이 이미 존재하는 기존 로컬 DB에서만** 다음과 같이 현재 포트폴리오 기반 revision을 표시한 뒤 새 migration을 적용합니다.

```bash
cd app/backend
../../.venv/Scripts/python.exe -m alembic stamp e6f89a0b2c3d
../../.venv/Scripts/python.exe -m alembic upgrade head
```

현재 개발 DB에는 위 절차를 적용했으며 최신 revision `f8b01c2d4e5f`까지 반영합니다. 새 빈 DB나 revision이 이미 있는 DB에는 임의로 `stamp`하지 마세요.

별도 터미널에서:

```bash
cd app/frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

대시보드 `http://127.0.0.1:5173`에서 **통합 자산 → 계좌 동기화**를 누릅니다.

## API

- `GET /portfolio/connections`: 키 노출 없이 공급자 설정 여부 조회
- `POST /portfolio/sync`: 설정된 키움·빗썸 계좌를 조회 전용으로 동기화
- `GET /portfolio`: 기준통화 합계, 원화폐별 합계, 환율 누락 및 포지션 조회

특정 공급자만 동기화할 수 있습니다.

```json
{ "sources": ["bithumb"] }
```

외부 동기화는 `source + external_id`를 식별자로 사용합니다. 따라서 동일 종목의 수동 포지션과 키움/빗썸 포지션을 구분하며, 선택한 공급자의 과거 스냅샷만 교체합니다.

## USD와 향후 JPY 설계

- 포지션의 `quantity`, `average_cost`, `current_price`, `market_value`는 원화폐를 그대로 보존합니다.
- `market_value_base` 등 기준통화 환산값은 별도로 계산합니다.
- 현재 지원 통화 enum은 `KRW`, `USD`, `JPY`이며 키움 국내·미국 계좌는 각각 KRW·USD로 자동 분리됩니다.
- 시장(`KRX`, 향후 `NASDAQ`/`NYSE`/`TSE`)과 통화를 별도 식별자로 유지할 수 있도록 외부 ID를 공급자 시장 코드와 결합합니다.
- 향후 일본주식 커넥터는 JPY 원화폐를 보존하고 `FX_JPY_KRW`로 KRW 기준 통합 금액을 계산합니다.
