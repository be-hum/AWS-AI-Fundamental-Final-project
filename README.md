# 🔐 SecurIT Portal — IT/보안 채용 공고 포털

국내 주요 채용 사이트에서 IT·보안 관련 공고를 자동 수집하고, 자연어 검색과 필터로 탐색할 수 있는 채용 포털입니다.

**FastAPI 백엔드 + React(Vite) 프론트엔드** 구조로 EC2에서 운영됩니다.

---

## 주요 기능

- **자연어 검색** — "정보보안 경험을 쌓고 싶어" 같은 자유로운 입력을 Gemini가 확장 후 TF-IDF 벡터 검색
- **필터** — 출처 / 근무지 / 경력 / 기술 스택 / 인턴 전용
- **통계 대시보드** — 출처별·기술스택 TOP 15·경력 분포·근무지 차트
- **11개 사이트 수집** — 사람인, 잡코리아, 원티드, 점핏, 잡플래닛, 링크드인, 랠릿, 카카오, 네이버, 토스, 쿠팡

---

## 프로젝트 구조

```
Job-Scraper/
├── main.py                   # 수집 진입점 (CLI)
├── pipeline.py               # 데이터 정제 파이프라인
├── database.py               # SQLite DB 엔진 (upsert)
├── categorizer.py            # 직무 카테고리 분류
├── normalizers.py            # 회사명·마감일·URL 정규화
├── config.py                 # 전역 설정 + is_it_job() 필터
├── utils.py                  # 공통 유틸리티
├── api.py                    # FastAPI 백엔드 (REST API)
├── requirements.txt          # 백엔드 의존성 (FastAPI, uvicorn 등)
├── requirements-scraper.txt  # 스크래핑 추가 의존성
├── .env.example              # 환경변수 예시
│
├── scrapers/
│   ├── base.py               # curl_cffi 기반 BaseScraper
│   ├── selenium_base.py      # SeleniumBase UC Mode 베이스
│   ├── selenium_scrapers.py  # Selenium 스크래퍼 5개 통합
│   │                           (JobKorea, Jobplanet, Kakao, Toss, Rallit)
│   ├── saramin.py            # 사람인 (HTML + Open API)
│   ├── wanted.py             # 원티드 (JSON API)
│   ├── jumpit.py             # 점핏 (JSON API)
│   ├── linkedin.py           # 링크드인 (HTML)
│   ├── naver.py              # 네이버 (HTML)
│   ├── coupang.py            # 쿠팡 (Greenhouse API)
│   └── registry.py           # 전체 스크래퍼 등록 테이블
│
├── frontend/                 # React + Vite 프론트엔드
│   ├── src/
│   │   ├── App.tsx           # 메인 앱 (검색·필터·페이지네이션)
│   │   ├── components/
│   │   │   ├── JobCard.tsx   # 공고 카드 컴포넌트
│   │   │   ├── Sidebar.tsx   # 인기 공고 사이드바
│   │   │   └── StatsView.tsx # 통계 대시보드 뷰
│   │   ├── App.css           # 글로벌 스타일
│   │   └── index.css
│   ├── package.json
│   └── vite.config.ts        # Vite 설정 (API 프록시: /api → :8000)
│
└── .github/
    └── workflows/
        └── scrape.yml        # GitHub Actions 자동 수집 (매일 KST 02:00)
```

---

## 지원 사이트 (11개)

| 사이트 | 방식 | Chrome 필요 |
|--------|------|:-----------:|
| 사람인 | HTML / Open API | |
| 잡코리아 | Selenium UC Mode | ✅ |
| 원티드 | JSON API | |
| 점핏 | JSON API | |
| 잡플래닛 | Selenium UC Mode | ✅ |
| 링크드인 | HTML | |
| 랠릿 | Selenium UC Mode | ✅ |
| 카카오 | Selenium UC Mode | ✅ |
| 네이버 | HTML | |
| 토스 | Selenium UC Mode | ✅ |
| 쿠팡 | Greenhouse API | |

---

## API 엔드포인트

백엔드는 `uvicorn api:app --host 0.0.0.0 --port 8000`으로 실행됩니다.

| 메서드 | 경로 | 설명 |
|--------|------|------|
| GET | `/api/jobs` | 공고 검색 + 필터 + 페이지네이션 |
| GET | `/api/filters` | 출처·근무지·기술스택·경력 옵션 |
| GET | `/api/stats` | 통계 데이터 |
| GET | `/api/jobs/popular` | 카테고리별 인기 공고 |
| GET | `/api/health` | 헬스체크 |

---

## 로컬 실행

### 1. 환경 설정

```bash
# 환경변수 설정
cp .env.example .env
# .env 파일 열어 API 키 입력
```

### 2. 백엔드 실행

```bash
pip install -r requirements.txt

# 스크래핑까지 실행할 경우 추가 설치
pip install -r requirements-scraper.txt

uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```

### 3. 공고 수집

```bash
# 전체 사이트 수집 → 정제 → DB 저장
python main.py

# 특정 사이트만
python main.py --sites 원티드 점핏 사람인

# 동시 실행 수 조절 (Selenium 사이트는 1~2 권장)
python main.py --workers 2
```

### 4. 프론트엔드 실행

```bash
cd frontend
npm install
npm run dev
```

→ http://localhost:5173 (Vite가 `/api` 요청을 `localhost:8000`으로 프록시)

---

## GitHub Actions 자동 수집

`.github/workflows/scrape.yml`이 **매일 KST 02:00 (UTC 17:00)**에 실행됩니다.

필요한 Secrets:

| Secret | 설명 |
|--------|------|
| `GEMINI_API_KEY` | Gemini 쿼리 확장 LLM |
| `GEMINI_MODEL` | 사용할 Gemini 모델 (기본: `gemini-2.0-flash-lite`) |
| `SARAMIN_API_KEY` | 사람인 Open API (없으면 HTML 폴백) |
| `SERVICE_NAME` | 크롤러 식별용 서비스명 |
| `SERVICE_CONTACT` | 크롤러 식별용 연락처 이메일 |
| `RENDER_DEPLOY_HOOK` | (선택) Render 재배포 훅 URL |

---

## 환경 변수

| 변수 | 설명 | 기본값 |
|------|------|--------|
| `GOOGLE_API_KEY` | Gemini 쿼리 확장 LLM | — |
| `GEMINI_MODEL` | 사용할 Gemini 모델 | `gemini-2.0-flash-lite` |
| `SARAMIN_API_KEY` | 사람인 Open API (없으면 HTML 폴백) | — |
| `CHROME_BINARY_PATH` | Chrome 실행파일 경로 (자동 감지 실패 시) | — |
| `CRAWL_DELAY_MIN` | 요청 간 최소 대기 (초) | `3` |
| `CRAWL_DELAY_MAX` | 요청 간 최대 대기 (초) | `7` |
| `ALLOWED_ORIGIN` | CORS 허용 추가 Origin (배포 시 프론트 URL) | — |

---

## 기술 스택

| 영역 | 라이브러리 |
|------|-----------|
| 백엔드 | `FastAPI` + `uvicorn` |
| 프론트엔드 | `React` + `TypeScript` + `Vite` |
| HTTP 요청 | `curl_cffi` (TLS 지문 모사) |
| Selenium | `SeleniumBase` UC Mode |
| 중복 제거 | `rapidfuzz` (Fuzzy Matching 90%) |
| 검색 | `scikit-learn` TF-IDF (char n-gram) |
| LLM | `google-generativeai` (Gemini) |
| DB | SQLite (`database.py` upsert) |

---

## 주의사항

- 각 사이트의 이용약관을 준수하세요.
- `--workers` 기본값은 3입니다. Selenium 사이트는 1~2 권장.
- DB 파일(`output/job_database.db`)과 로그는 `.gitignore`에 포함되어 있습니다.
