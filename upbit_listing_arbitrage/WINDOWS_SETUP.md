# Windows 24/7 Setup Guide

새 Claude Code 세션이 이 저장소를 Windows 데스크탑에서 열었을 때 사용하는
설치 가이드. **수동 단계만 사용자에게 부탁하고 나머지는 Claude가 자동
실행**할 수 있도록 정리되어 있다.

---

## 새 세션 Claude를 위한 지침

다음 순서대로 진행:

1. **저장소 클론 확인**
   ```powershell
   cd $env:USERPROFILE
   git clone https://github.com/jqeqee/temp1.git
   cd temp1
   git checkout claude/upbit-arbitrage-strategy-Amr5X
   ```
   (이미 클론되어 있으면 스킵)

2. **사용자에게 부탁할 수동 작업 (병렬로 안내)**:
   - [ ] Python 3.10+ 설치 (https://python.org → "Add Python to PATH" 체크)
   - [ ] Gate.io API Key 발급 (https://www.gate.io/myaccount/api_key_manage)
     - 권한: **Spot Trade + Margin Trade + Wallet (Read)** ✅
     - **Withdraw 권한 절대 끄기** ❌
     - IP whitelist에 본인 공인 IP (https://ifconfig.me 확인) 추가
   - [ ] Discord Webhook URL 생성 (서버 → 채널 설정 → 연동 → 웹후크)

3. **자동 설치 (Claude가 실행)**:
   ```powershell
   cd upbit_listing_arbitrage
   .\setup.ps1
   ```

4. **`.env` 채우기 안내**: 위 세 가지 값을 메모장으로 `upbit_listing_arbitrage\.env`에 입력하라고 사용자에게 부탁.

5. **검증 (Claude가 실행)**:
   ```powershell
   ..\.venv\Scripts\Activate.ps1
   python -m pytest upbit_listing_arbitrage\tests -q
   python -m upbit_listing_arbitrage.tools.test_discord
   ```
   Discord 채널에 테스트 메시지가 떴는지 사용자에게 확인.

6. **드라이런 30초 (Claude가 실행)**:
   ```powershell
   $env:DRY_RUN="true"
   python -m upbit_listing_arbitrage.main
   ```
   30초간 로그 관찰 후 Ctrl+C. "Gate warmup OK" / "Refreshed Upbit network table" 라인이 보이면 정상.

7. **자동시작 등록 (사용자 확인 필요)**:
   `task_scheduler.xml`을 사용자 경로에 맞게 수정 → 가져오기.
   ```powershell
   $xml = Get-Content task_scheduler.xml -Raw
   $xml = $xml -replace '__REPO_ROOT__', (Resolve-Path ..).Path
   $xml | Out-File -Encoding Unicode task_scheduler_resolved.xml
   schtasks /Create /XML task_scheduler_resolved.xml /TN "UpbitListingBot"
   ```
   관리자 권한 PowerShell이 필요할 수 있음. 안 되면 사용자에게 "작업
   스케줄러"를 GUI로 열어서 `task_scheduler_resolved.xml` 가져오기를 부탁.

8. **전원 옵션 확인 (사용자 작업)**:
   - 설정 → 시스템 → 전원 → 절전 모드 = **사용 안 함**
   - 디스플레이 끄기는 OK
   - Windows Update 활성 시간 설정 (재부팅 회피)

9. **실거래 전환 안내**:
   며칠 동안 알림이 정상 도착하면 `.env`에서 `DRY_RUN=false`로 바꾸고
   Gate.io에 USDT를 cross margin 계좌에 입금하라고 사용자에게 안내.

---

## 사용자가 직접 따라할 수 있는 요약 (Claude 없이)

1. PowerShell을 **관리자 권한**으로 연다.
2. ```powershell
   cd $env:USERPROFILE
   git clone https://github.com/jqeqee/temp1.git
   cd temp1\upbit_listing_arbitrage
   .\setup.ps1
   ```
3. 메모장으로 `.env`를 열어 Gate API Key/Secret + Discord Webhook URL 입력
4. `.\run_bot.bat` 실행해서 콘솔 로그 확인 (Ctrl+C로 종료)
5. 작업 스케줄러 GUI에서 `task_scheduler_resolved.xml` 가져오기
6. 전원 옵션 → 절전 끄기

---

## 트러블슈팅

- **`python` 명령이 없다**: Python 설치 시 "Add to PATH" 체크 안 한 것.
  Python 재설치 또는 환경변수에 `C:\Users\<USER>\AppData\Local\Programs\Python\Python311\` 추가.
- **`PSSecurityException`** (스크립트 실행 차단): PowerShell에서
  `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` 실행.
- **`pip install` 실패 (timeout)**: 회사망/VPN이면 `pip install --proxy ...` 또는 VPN 해제.
- **uvloop install fail**: 정상. Windows에서는 uvloop가 자동 스킵됨.
  (requirements.txt에 `sys_platform != "win32"` 마커가 있음)
- **Gate API 401**: API Key의 IP whitelist에 현재 공인 IP가 들어있는지 확인.
- **Discord 알림 안 옴**: webhook URL 끝에 슬래시/공백 없는지, 채널 권한 OK인지.
- **상장 공지 안 잡힘**: 업비트 공지 빈도가 낮음(주 0~3회). 며칠 기다리거나
  `tools/replay_test.py`로 합성 공지 주입 (필요 시 Claude에게 만들어달라고 요청).
