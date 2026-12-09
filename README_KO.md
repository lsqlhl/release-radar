<p align="center">
  <a href="README.md">简体中文</a> ·
  <a href="README_EN.md">English</a> ·
  <a href="README_JA.md">日本語</a> ·
  <b>한국어</b> ·
  <a href="README_ES.md">Español</a> ·
  <a href="README_RU.md">Русский</a>
</p>

# 🛰 release-radar

**GitHub 스타 저장소 릴리스 모니터링 + WeChat / Telegram 푸시**. GitHub에서 Star한 모든 저장소를 자동으로 추적하고, 새 릴리스가 게시되면 「저장소 이름 + 버전 + 게시 시각 + 변경 로그 + Release 링크」를 WeChat이나 Telegram으로 즉시 보내드립니다.

> English: A self-hosted watcher that monitors all your GitHub starred repos for new releases and pushes version, release notes and links to WeCom (personal WeChat), ServerChan, PushPlus or Telegram.

## ✨ 주요 기능

- 🔄 **스타 자동 동기화** — GitHub의 모든 Star를 주기적으로 가져옵니다. 새로 Star한 저장소는 자동으로 감시 대상에 추가되고, Star를 해제하면 자동 제거
- 📦 **기본 전체 감시, 자유로운 ON/OFF** — 저장소별 알림 스위치, 검색, 일괄 활성화/비활성화, ⭐ 우선 고정, 숨기기
- 🔔 **상세한 알림** — 버전, 게시 시각(현지 시간대), 변경 로그(행 수 제한 설정 가능), Release 직접 링크, `v1.4.296 → v1.4.297` 형태의 버전 변화
- ⚡ **두 가지 푸시 모드** — 실시간 즉시 전송 / 정시 다이제스트(예: 매일 08:00·20:00에 1건으로 통합). 우선 고정 저장소는 다이제스트 모드에서도 실시간 전송
- 🌐 **내장 번역** — 영어 변경 로그를 중국어로 자동 번역(MyMemory 무료 API / 바이두 Baidu Translate API, 캐시 내장)
- 📄 **다이제스트 파일화** — 상세 내용을 `.md` 파일 1개(WeCom 파일 메시지) + 요약 텍스트 1건으로 압축해 채팅 도배 방지
- 📮 **멀티 채널** — 기업 위챗(WeCom) 자체 앱(개인 WeChat 직배달) / WeCom 그룹 로봇 / ServerChan / PushPlus / Telegram. 웹 UI에서 자유롭게 조합·전환
- 🔧 **완전 시각화 설정** — GitHub 토큰, 전체 채널 자격 증명, 모드·주기·다이제스트 시각을 모두 웹 설정 화면에서 입력. 저장 즉시 적용, 키는 마스킹 표시
- 🔍 **강력한 저장소 목록** — 즉시 검색(이름/설명/URL), 스타 수·업데이트 시각·마지막 확인 시각 정렬, 행별 최신 로그 접기 보기, 일괄 선택 모드
- 💰 **API 쿼터 절약** — ETag 조건부 요청으로 304는 소비 0. 쿼터 부족 시 자동 일시 중지
- 🛡 **보안** — 로그인 시도 제한(무차별 대입 방지), 서버 측 세션 쿠키(HttpOnly, 실제 토큰은 브라우저에 저장하지 않음), 보안 헤더
- 🐳 **단일 컨테이너 배포** — `docker compose up -d --build` 한 번이면 끝. 데이터는 모두 `data/` 볼륨, 백업은 폴더 복사

## 🚀 빠른 시작 (Docker 권장)

```bash
# 1. 코드 확보(git clone 또는 zip 압축 해제) 후 프로젝트 폴더로 이동
cd release-radar

# 2. 설정 파일 생성(필수 항목은 패널 토큰뿐)
cp .env.example .env
sed -i "s/^ADMIN_TOKEN=.*/ADMIN_TOKEN=$(openssl rand -hex 16)/" .env

# 3. 실행
docker compose up -d --build

# 4. 관리 패널 열기
#    http://<서버IP>:8620 (포트는 RR_PORT로 변경 가능)
#    첫 접속 시 ADMIN_TOKEN 입력
# 5. 이후는 모두 설정 화면에서 시각적으로 구성:
#    GitHub 토큰 → 저장 후 스타 동기화
#    채널(WeCom / ServerChan / PushPlus / Telegram) → 자격 증명 입력 → 저장 → 테스트 전송
```

**원클릭 설치기**(소스 내장, 추가 다운로드 불필요): Release 첨부의 `install.sh`를 서버에 올리고 `bash install.sh` 실행 — 소스 복원(`/opt/release-radar`) → 무작위 `ADMIN_TOKEN` 생성 → 컨테이너 빌드·기동 → 패널 URL·토큰 출력까지 자동.

운영 명령:

```bash
docker compose logs -f release-radar   # 로그
docker compose restart                 # .env 변경 적용
docker compose up -d --build           # 코드 업데이트 후 재빌드
# 백업: data/ 폴더를 통째로 복사하면 끝
```

> 서버가 없어도 Docker가 돌아가는 환경(NAS, 라즈베리파이, 홈서버, VPS)이면 어디든 됩니다. `api.github.com`과 알림 채널 API에 접근만 되면 충분합니다.

## ⚙️ 설정 참조

### `.env` (이 항목들만)

| 변수 | 필수 | 설명 |
|---|---|---|
| `ADMIN_TOKEN` | ✅ | 패널/API 접근 토큰. 긴 무작위 문자열 권장(`openssl rand -hex 16`) |
| `RR_PORT` | — | 호스트 포트 매핑, 기본 8620 |
| `TIMEZONE` | — | 기본 Asia/Shanghai. 다이제스트 시각과 표시 시간에 영향 |
| `QUOTA_GUARD_MIN` | — | GitHub 잔여 쿼터가 이 값 미만이면 검색 라운드 생략(기본 50, 0 = 끔) |
| `MYMEMORY_EMAIL` | — | MyMemory 계정 이메일. 일일 번역 한도가 약 5k → 50k 문자로 확대 |
| `BASE_IMAGE` | — | Docker 베이스 이미지. Docker Hub 접근 불가 시 미러 지정 |
| `PIP_INDEX_URL` | — | pip 미러(예: 칭화대). pypi.org가 느리거나 차단된 경우 지정 |
| `GITHUB_API` | — | 고급: GitHub Enterprise Server에서 변경 |

> 그 외 모든 것 — GitHub 토큰, 5개 채널의 자격 증명과 ON/OFF, 푸시 모드(실시간/다이제스트), 확인·스타 동기화 주기, 다이제스트 시각, 프리릴리스 처리, 로그 행 수 제한, 첫날 베이스라인 푸시, 다이제스트 파일화 여부, 번역 제공자 — 은 **웹 설정 화면**에서 구성하며 즉시 적용됩니다.
> 구버전에서 `.env`에 넣던 자격 증명(`GITHUB_TOKEN` / `WECOM_*` / `SERVERCHAN_SENDKEY` / `PUSHPLUS_TOKEN` / `TG_*`)은 첫 기동 시 자동 가져오기됩니다.

## 🔑 GitHub 토큰

1. <https://github.com/settings/tokens> → **Generate new token (classic)**
2. 공개 저장소만 감시한다면 권한 체크는 **불필요**. 개인 저장소의 스타도 감시할 경우에만 `repo` 체크
3. 발급된 `ghp_…`를 설정 화면 → GitHub 토큰에 붙여넣고 저장(즉시 적용). 이어서 「저장 후 스타 동기화」를 누르면 전체 스타가 수집됩니다

**쿼터 기준**:

| 모드 | 한도 | 비고 |
|---|---|---|
| 토큰 없음 | 60 req/h | 간단한 체험용 |
| 토큰 있음 | 5000 req/h | 1000개 저장소도 12분 내 1회전 가능 |
| ETag 304 적중 | **0 소비** | 대부분의 폴링은 304. 실제 소비는 0에 수렴 |

잔여 쿼터가 `QUOTA_GUARD_MIN` 미만이면 해당 라운드를 자동 건너뜁니다. 패널 상단에 현재 쿼터가 실시간 표시됩니다.

## 📮 채널 설정 가이드

### ① 기업 위챗(WeCom) 자체 앱 (추천: 무료·건수 무제한·개인 WeChat 직배달)

1. <https://work.weixin.qq.com>에서 WeCom 등록(개인 등록 가능, 사업자등록증 불필요)
2. 관리 콘솔 → **앱 관리** → **앱 생성**(이름 자유) → `AgentId`와 `Secret` 기록
3. **내 기업** → **기업 정보** → `기업ID(CorpID)` 기록
4. **신뢰 IP**: 앱 페이지 → Enterprise Trusted IP → 서버 IP 추가. 「먼저 신뢰 도메인 또는 수신 메시지 URL을 설정하세요」라는 안내가 뜨면: **평문 모드** 선택 → Token + EncodingAESKey 생성 → 패널의 WeCom 카드(콜백 필드)에 입력 → URL은 `http://<서버IP>:8620/wecom_callback` → 저장하면 즉시 검증 통과 → 이후 신뢰 IP 설정이 완료됨
5. **핵심 단계**: 관리 콘솔 → 내 기업 → **WeChat 플러그인**의 QR 코드를 개인 WeChat으로 스캔해 「微工作台」 팔로우 — 이후 메시지가 **개인 WeChat으로 직접** 전달됩니다
6. 패널에 CorpID / AgentId / Secret 입력(수신자 기본 `@all`) → 저장 → **테스트 전송**

메시지 형식 선택 가능: **텍스트**(개인 WeChat에서도 보임, 권장) / Markdown 카드(WeCom 앱 전용. 개인 WeChat에서는 「지원하지 않는 메시지 유형」으로 표시).

### ② WeCom 그룹 로봇

그룹 채팅 → … → 그룹 로봇 → 추가 → Webhook URL을 패널에 입력. ※그룹 메시지는 개인 WeChat에서 보이지 않습니다.

### ③ ServerChan

<https://sct.ftqq.com> → WeChat 로그인 → SendKey 복사. 무료 한도 5건/일. **다이제스트 모드**와 병용 권장.

### ④ PushPlus

<https://pushplus.plus> → WeChat 로그인 → 토큰 복사.

### ⑤ Telegram

@BotFather로 Bot을 만들어 토큰 획득 → Bot에게 메시지 1건 전송 → `https://api.telegram.org/bot<TOKEN>/getUpdates`에서 `chat.id` 확인. 두 항목을 패널에 입력.
⚠️ 서버가 `api.telegram.org`에 접근 가능해야 합니다(중국 본토 서버는 대부분 차단됨).

## 🖥 웹 패널

- **저장소** — 감시 대상 목록. 스위치 = 알림 ON/OFF, ⭐ = 우선(다이제스트 중에도 실시간), 이름/설명/URL 통합 검색, 스타 수·업데이트 시각·마지막 확인 시각 정렬, 일괄 선택(활성화/비활성화/숨기기), `owner/repo` 수동 추가, 「스타 동기화」「지금 확인」버튼, 행별 ⭐스타 수·최신 태그·코드 푸시 시각·마지막 확인 시각·접기식 최신 로그(원클릭 번역)
- **히스토리** — 모든 전송 기록: 채널, 결과, 실패 사유. 미전송 메시지는 다음 다이제스트에서 재전송
- **설정** — 푸시 모드, 확인·스타 동기화 주기, 다이제스트 시각, 프리릴리스 처리, 로그 행 수, 첫날 베이스라인 푸시, GitHub 토큰, 번역 서비스(MyMemory / Baidu)와 가이드, 전체 채널의 자격 증명·스위치·원클릭 테스트 — 모두 즉시 적용

## 🔁 푸시 모드

| | 실시간(기본) | 다이제스트 |
|---|---|---|
| 트리거 | 새 릴리스 발견 즉시 전송 | 지정 시각에 1~수건으로 통합 |
| 적합한 경우 | 스타가 적음·즉시성 중시 | 스타가 많음·알림 홍수 방지 |
| 혼용 | ⭐ 우선 저장소는 항상 실시간 | 다이제스트 전환 후 일반 저장소는 일일 리포트로 |

**다이제스트 출력**(파일 모드 기본): 상세 → `.md` 파일 1개(요약 표 + 전체 저장소 로그 + 링크)를 WeCom 파일 메시지로 전송 → 이어서 요약 텍스트 1건. 설정에서 언제든 텍스트 분할 모드로 되돌릴 수 있습니다.

## ❓ FAQ

- **메시지가 안 옴?** 먼저 「히스토리」 확인: 기록 있음 = 전송 단계 문제(설정 화면 「테스트 전송」으로 진단), 기록 없음 = 아직 새 릴리스 미발견(「지금 확인」 실행).
- **Release 없이 태그만 만드는 저장소는?** 현재 버전은 GitHub Releases 기준(대부분의 프로젝트 커버). 태그 전용 저장소용 `tags.atom` 폴백은 로드맵에 있음.
- **자격 증명을 바꿨는데 적용 안 됨?** 웹 설정은 즉시 적용. `.env`에는 `ADMIN_TOKEN`만 있으며 이것만 재시작이 필요. API는 키를 항상 마스킹해 반환.
- **데이터는 어디에? 백업/이전은?** 모두 `data/` 안(SQLite). 폴더 복사 = 백업, 새 호스트에 두면 = 이전 완료.
- **패널에 「GitHub 쿼터 부족」 표시?** 토큰 없이는 아웃바운드 IP 기준 60 req/h 공유. 토큰을 설정하세요(5000 req/h). 특수 네트워크는 `QUOTA_GUARD_MIN`으로 조정(0 = 끔).
- **`python:3.12-slim`을 못 받아옴(중국 등)?** `.env`에 `BASE_IMAGE=docker.m.daocloud.io/library/python:3.12-slim`, `PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple` 설정(기본값은 공식 소스 유지).

## 🛠 로컬 개발 (Docker 없이)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # 편집
uvicorn app.main:app --host 127.0.0.1 --port 8620
```

Python ≥ 3.10. 코드 구조: `app/main.py`(웹/API, 인증·세션) · `scheduler.py`(동기화/확인/다이제스트) · `github.py`(ETag 캐시 API 클라이언트) · `notify.py`(채널·메시지 조립) · `translate.py`(MyMemory/Baidu 번역+캐시) · `db.py`(SQLite) · `static/index.html`(단일 파일 프런트엔드).

## 🗺 로드맵

- [ ] 태그 전용 저장소 폴백 감시(tags.atom)
- [ ] GitHub Actions 서버리스 모드
- [ ] 멀티 유저 / 멀티 계정
- [ ] 주간 다이제스트 리포트

## 📄 라이선스

[MIT](LICENSE)
