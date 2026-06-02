"""
직무 카테고리 분류기
======================
공고 제목 + 검색 키워드 기반의 룰 기반 다중 라벨 분류.

설계 원칙:
  - 한 공고가 여러 카테고리에 속할 수 있음 (다중 라벨)
  - 우선순위 매칭: 인턴 → 보안 → 데이터/AI → 시스템/임베디드 → ...
  - 비IT/기타 카테고리는 명시적으로 표기 (필터에서 제외 가능)
  - "primary"는 가장 강한 매칭 1개를 반환 (UI 카테고리 칩 용)

카테고리:
  백엔드, 프론트엔드, 풀스택, 보안, DevOps/인프라, 데이터/AI,
  모바일, 시스템/임베디드, QA, 아키텍트, 인턴, IT일반, 비IT/기타
"""

import re
from typing import List, Optional, Tuple


# ════════════════════════════════════════════════════════════════
# 카테고리 정의
# ════════════════════════════════════════════════════════════════
# 형식: "카테고리": [(우선순위, 키워드 리스트), ...]
# 우선순위가 낮을수록 먼저 매칭. 한 카테고리 안에서 OR 조건.

CATEGORIES: dict = {
    # 인턴은 직무와 별도 차원이라 가장 먼저
    "인턴": (10, [
        "인턴", "intern",
    ]),

    # 보안 — 키워드가 명확하고 도메인이 분리됨
    "보안": (20, [
        "정보보안", "사이버보안", "보안엔지니어", "보안관제",
        "security engineer", "cybersecurity", "infosec",
        "security operation", "security operations", "global security",
        "security engineering",
        "siem", "soc", "waf", "ids", "ips", "iam",
        "침해", "취약점", "모의해킹", "pentest", "penetration test",
        "forensic", "포렌식", "devsecops",
        "물리보안",
    ]),

    # 데이터/AI — Machine Learning 등 영문 추가
    "데이터/AI": (30, [
        "machine learning", "deep learning", "ml engineer", "ml ops", "mlops",
        "ai engineer", "ai/ml", "ai 엔지니어", "ai엔지니어",
        "데이터 엔지니어", "데이터엔지니어", "데이터 사이언티스트", "data scientist",
        "data engineer", "data analyst", "데이터 분석", "데이터분석",
        "데이터 운영", "데이터 담당",
        "data analytics", "data analysis", "data management",
        "search ai", "ai solution", "industrial ai", "ai광고", "ai캐릭터",
        "머신러닝", "딥러닝", "자연어처리", "nlp", "llm", "rag",
        "computer vision", "비전", "tensorflow", "pytorch",
        "추천시스템", "recommender",
    ]),

    # 시스템/임베디드 — 로봇/하드웨어 도메인
    "시스템/임베디드": (40, [
        "임베디드", "embedded", "펌웨어", "firmware",
        "로봇", "robotics", "자율주행", "autonomous",
        "반도체", "회로설계", "rtos",
        "하드웨어 엔지니어", "hw engineer", "control engineer",
        "제어 엔지니어", "제어엔지니어",
    ]),

    # 모바일
    "모바일": (50, [
        "ios", "android", "안드로이드",
        "flutter", "react native",
        "mobile developer", "모바일 개발", "모바일개발",
        "앱 개발", "앱개발", "app developer",
    ]),

    # DevOps/인프라/클라우드
    "DevOps/인프라": (60, [
        "devops", "sre", "site reliability",
        "infrastructure", "infra engineer", "인프라",
        "kubernetes", "k8s", "docker", "terraform",
        "platform engineer", "플랫폼 엔지니어", "플랫폼엔지니어",
        "cloud engineer", "클라우드 엔지니어", "클라우드엔지니어",
        "cloud architect", "aws", "gcp", "azure",
        "클라우드", "cloud",
    ]),

    # 풀스택 (백엔드/프론트보다 먼저 — 더 구체적)
    "풀스택": (70, [
        "풀스택", "fullstack", "full stack", "full-stack",
    ]),

    # 백엔드
    "백엔드": (80, [
        "백엔드", "backend", "back-end", "back end",
        "서버 개발", "서버개발", "server developer",
        "java developer", "python developer", "node.js developer",
        "php developer", "spring developer", "django",
        "node.js", "php",
    ]),

    # 프론트엔드
    "프론트엔드": (90, [
        "프론트엔드", "frontend", "front-end", "front end",
        "웹 프론트", "웹프론트", "react", "vue", "angular",
        "ui developer", "ui 개발",
    ]),

    # QA
    "QA": (100, [
        "qa engineer", "qa 엔지니어",
        "test engineer", "테스트 엔지니어", "테스트엔지니어",
        "품질 엔지니어", "품질엔지니어", "qa 자동화",
    ]),

    # 아키텍트
    "아키텍트": (110, [
        "architect", "아키텍트",
        "tech lead", "테크리드", "기술 리드",
    ]),

    # IT 일반 — 위에서 매칭 안 된 일반 SW 직군 폴백
    "IT일반": (200, [
        "software engineer", "소프트웨어 엔지니어", "소프트웨어엔지니어",
        "s/w 엔지니어", "sw 엔지니어", "sw엔지니어",
        "소프트웨어 개발", "소프트웨어개발",
        "developer", "개발자",
        "engineer", "엔지니어",
        "프로그래머", "programmer",
        "web developer", "웹 개발", "웹개발",
    ]),
}

# 비IT/기타 — IT 직군이 아닌 공고를 명시적으로 분류
NON_IT_CATEGORIES: dict = {
    "마케팅": [
        "마케터", "마케팅", "marketer", "marketing",
        "브랜드 마케", "콘텐츠 마케", "퍼포먼스 마케",
        "브랜드매니저", "브랜드 매니저",
        "이커머스", "ecommerce", "e-commerce",
        "크리에이터", "creator",
    ],
    "영업": [
        "영업", "sales", "account executive", "ae 매니저",
        "비즈니스 디벨롭먼트", "business development",
        "세일즈", "인바운드 세일즈", "세일즈 매니저", "세일즈 스페셜리스트",
        "seller service",
    ],
    "기획/PM": [
        "product manager", "프로덕트 매니저", "프로덕트매니저",
        "product owner", "프로덕트 오너", "프로덕트오너",
        "po(product",
        "서비스 기획", "서비스기획", "전략 기획", "전략기획",
        "사업 기획", "사업기획", "사업개발", "상품기획",
        "technical project manager", "technical program manager",
        "business analyst", "business development",
        "supply chain manager", "supply chain solutions",
        "business intelligence",
        "연구기획", "기획 매니저",
    ],
    "디자인": [
        "디자이너", "designer", "ux ", "ui/ux",
        "그래픽 디자인", "그래픽디자인",
    ],
    "HR/총무/재무": [
        "hr ", "인사 ", "인사담당",
        "총무", "재무", "회계", "법무",
        "compliance", "aml", "총무팀",
        "financial accountant", "financial planning",
        "finance business partner", "retail finance",
        "financial analysis",
        "리크루터", "recruiter",
        "조직문화", "복리후생",
        "office manager",
    ],
    "운영/물류": [
        "물류 ", "물류담당", "scm",
        "operations manager", "운영 매니저",
        "supply chain", "logistics",
        "customer service",
    ],
}


# ════════════════════════════════════════════════════════════════
# 분류 함수
# ════════════════════════════════════════════════════════════════

def _build_pattern(keywords: List[str]) -> re.Pattern:
    """
    키워드 리스트를 단일 정규식으로 컴파일.
    - 영문 단독 단어는 좌우에 영문/숫자가 인접한 경우만 boundary 적용
    - 한국어와 인접 가능 (예: "aml담당자"에서 aml 매칭)
    - 특수문자(+/#) 포함 키워드는 그대로 (boundary 어려움)
    """
    parts = []
    for kw in keywords:
        kw_low = kw.lower().strip()
        if not kw_low:
            continue
        if re.search(r"[가-힣]", kw_low):
            # 한국어 포함 — 단어 경계 안 씀
            parts.append(re.escape(kw_low))
        elif re.search(r"[+#/]", kw_low):
            # 특수문자 포함 — 그대로
            parts.append(re.escape(kw_low))
        else:
            # 순수 영문 — 한쪽이라도 영문/숫자가 아니면 매칭 (한국어와 결합 허용)
            # (?<![A-Za-z0-9])kw(?![A-Za-z0-9])
            parts.append(r"(?<![A-Za-z0-9])" + re.escape(kw_low) + r"(?![A-Za-z0-9])")
    return re.compile("|".join(parts), re.IGNORECASE)


# 카테고리 패턴 사전 컴파일
_CATEGORY_PATTERNS = [
    (cat, prio, _build_pattern(kws))
    for cat, (prio, kws) in sorted(CATEGORIES.items(), key=lambda x: x[1][0])
]
_NON_IT_PATTERNS = [
    (cat, _build_pattern(kws))
    for cat, kws in NON_IT_CATEGORIES.items()
]


def categorize(title: str, keyword: str = "") -> Tuple[List[str], Optional[str]]:
    """
    공고 제목과 검색 키워드를 기반으로 카테고리를 분류.

    반환값:
      (전체 매칭 카테고리 리스트, 주 카테고리)
      - 매칭 카테고리: 우선순위 순 정렬, 비IT는 별도 마커
      - 주 카테고리: 가장 우선순위 높은 IT 카테고리 1개 (없으면 비IT 카테고리, 둘 다 없으면 '미분류')

    예:
      categorize("백엔드 개발자", "백엔드")
        → (["백엔드", "IT일반"], "백엔드")
      categorize("브랜드 마케터", "")
        → (["비IT/기타:마케팅"], "비IT/기타")
      categorize("AML 담당자", "")
        → (["비IT/기타:HR/총무/재무"], "비IT/기타")
    """
    text = f"{title or ''} {keyword or ''}".lower().strip()
    if not text:
        return ([], None)

    matched: List[Tuple[int, str]] = []
    for cat, prio, pattern in _CATEGORY_PATTERNS:
        if pattern.search(text):
            matched.append((prio, cat))

    matched.sort(key=lambda x: x[0])
    it_categories = [cat for _, cat in matched]

    # IT 매칭이 없으면 비IT 검사
    if not it_categories:
        non_it = [
            f"비IT/기타:{cat}"
            for cat, pattern in _NON_IT_PATTERNS
            if pattern.search(text)
        ]
        if non_it:
            return (non_it, "비IT/기타")
        return ([], "미분류")

    primary = it_categories[0]

    # IT 카테고리 + 동시에 비IT 단어가 있으면 참고용으로 기록 (혼합)
    return (it_categories, primary)


def categorize_primary(title: str, keyword: str = "") -> str:
    """주 카테고리만 반환 (UI 칩/필터용 단일 값)."""
    _, primary = categorize(title, keyword)
    return primary or "미분류"


def categorize_all(title: str, keyword: str = "") -> List[str]:
    """매칭된 모든 카테고리 반환 (다중 라벨)."""
    cats, _ = categorize(title, keyword)
    return cats
