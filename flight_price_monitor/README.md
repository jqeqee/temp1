# Flight Price Monitor (Seoul ↔ Tokyo)

Amadeus Self-Service API로 GMP/ICN ↔ HND/NRT 4개 조합의 왕복 항공권을 주기적으로 조회하고,
지금까지 본 최저가보다 더 싼 가격이 나오면 Discord 웹훅으로 알림을 보내는 스크립트.

## 셋업

1. **Amadeus API Key 발급**
   - https://developers.amadeus.com/my-apps 에서 앱 생성 → API Key/Secret 복사
   - 무료 test 환경: 월 2,000 콜
2. **Discord 웹훅 URL 발급**
   - 채널 설정 → 연동 → 웹훅 → New Webhook → URL 복사
3. **환경 변수 작성**
   ```bash
   cp .env.example .env
   # .env 안의 AMADEUS_API_KEY, AMADEUS_API_SECRET, DISCORD_WEBHOOK_URL 채우기
   ```
4. **의존성 설치**
   ```bash
   pip install -r requirements.txt
   ```

## 실행

```bash
# 1회 실행 (cron / GitHub Actions에서 사용)
python monitor.py --once

# 내부 루프 모드 (INTERVAL_MINUTES 간격)
python monitor.py
```

첫 실행 때는 현재 최저가를 baseline으로 잡고 "기준가 캡처" 알림을 1번 보냄.
이후 사이클부터는 baseline보다 싼 가격이 나올 때만 알림이 가고,
그때마다 baseline은 새 최저가로 갱신됨.

## 상태 초기화

다시 baseline을 잡고 싶으면 `state.json`을 지우거나, 안의 `min_price` 값을 직접 수정.

## 환경 변수

| 변수 | 기본값 | 설명 |
|---|---|---|
| `AMADEUS_API_KEY` | - | (필수) |
| `AMADEUS_API_SECRET` | - | (필수) |
| `AMADEUS_ENV` | `test` | `test` / `prod` |
| `DISCORD_WEBHOOK_URL` | - | (필수) |
| `DEPARTURE_DATE` | `2026-06-03` | |
| `RETURN_DATE` | `2026-06-07` | |
| `ORIGINS` | `GMP,ICN` | 출발 IATA, 콤마 구분 |
| `DESTINATIONS` | `HND,NRT` | 도착 IATA |
| `ADULTS` | `1` | |
| `TRAVEL_CLASS` | `ECONOMY` | `ECONOMY`/`PREMIUM_ECONOMY`/`BUSINESS`/`FIRST` |
| `CURRENCY` | `KRW` | |
| `NON_STOP` | `false` | `true`면 직항만 |
| `INTERVAL_MINUTES` | `60` | 루프 간격 |
| `STATE_FILE` | `state.json` | |

## 알림 내용

- 현재 최저가 / 이전 최저가 / 절감액
- 출발·도착 공항 및 항공사
- 여정 요약 (출발-도착 시각, 경유 횟수)
- Google Flights 검색 링크

## 주의

- Amadeus test 환경의 가격은 실제 판매가와 다를 수 있어 실제 구매 전에 항공사/OTA에서 재확인 필요.
- Amadeus는 직접 구매 URL을 제공하지 않아 알림에는 Google Flights 검색 링크만 첨부됨.
