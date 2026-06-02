"""
데이터 정규화 모듈
==================
스크래퍼가 수집한 raw 데이터를 정제하는 공용 정규화 함수들.

처리 대상:
  - normalize_company  : 회사명 표준화 ((주), 주식회사, Inc, Corp 제거)
  - normalize_deadline : 마감일 표준화 (다양한 포맷 → ISO 8601 또는 라벨)
  - normalize_url      : URL 트래킹 파라미터 제거
"""

import re
from datetime import date, datetime, timedelta
from typing import Optional, Tuple
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


# ════════════════════════════════════════════════════════════════
# 회사명 정규화
# ════════════════════════════════════════════════════════════════

# 회사명에서 제거할 법인 표기
_COMPANY_LEGAL_PATTERNS = re.compile(
    r"\(주\)|"
    r"㈜|"
    r"주식회사|"
    r"\binc\.?\b|"
    r"\bcorp(oration)?\.?\b|"
    r"\bco\.?\s*,?\s*ltd\.?|"
    r"\bco\.?\b|"
    r"\bltd\.?\b|"
    r"\bllc\.?\b|"
    r"\bgmbh\b",
    flags=re.IGNORECASE,
)


def normalize_company(name: str) -> str:
    """
    회사명 표준화.
    예) "(주)카카오" → "카카오"
        "Coupang Corp." → "Coupang"
        "주식회사 토스" → "토스"
    """
    if not isinstance(name, str):
        return ""
    n = _COMPANY_LEGAL_PATTERNS.sub("", name)
    n = re.sub(r"\s+", " ", n).strip()
    # 양 끝의 잔여 구두점 제거 (예: "Coupang ." → "Coupang")
    n = n.strip(" .,;:-_")
    # 괄호 안에 의미 있는 내용 없거나 빈 괄호/구두점만 남으면 제거
    n = re.sub(r"\(\s*[.,;:\-_\s]*\s*\)", "", n).strip()
    n = n.strip(" .,;:-_")
    return n


# ════════════════════════════════════════════════════════════════
# 마감일 정규화
# ════════════════════════════════════════════════════════════════

# 상시채용 라벨 — 모두 "상시채용"으로 통일
_ROLLING_LABEL = "상시채용"
_ROLLING_TOKENS = ("상시", "수시", "채용시", "영입종료시", "영입 종료시")

# 잡코리아 카드의 "MM/DD(요일) 등록" — 등록일이지 마감일이 아님
_JK_REGISTERED_RE = re.compile(r"^\d{1,2}/\d{1,2}.*등록\s*$")

# D-N (사람인): D-3 = 오늘 + 3일
_D_DAY_RE = re.compile(r"^D\s*-\s*(\d+)$", re.IGNORECASE)

# YYYY-MM-DD (이미 정상)
_ISO_RE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
# YYYY.MM.DD or YYYY.MM.DD(요일)
_DOT_RE = re.compile(r"^(\d{4})\.(\d{1,2})\.(\d{1,2})")
# ~ MM/DD or ~ M/D 또는 ~ YYYY-MM-DD or ~ YYYY.MM.DD
_TILDE_RE = re.compile(r"^~\s*(\d{4})?[\-./]?(\d{1,2})[\-./](\d{1,2})")
# "오늘마감" / "내일마감" / "마감임박"
_TODAY_RE    = re.compile(r"^오늘\s*마감")
_TOMORROW_RE = re.compile(r"^내일\s*마감")
_IMMINENT_RE = re.compile(r"마감\s*임박|마감일")


def _safe_date(year: int, month: int, day: int) -> Optional[str]:
    """유효한 날짜면 YYYY-MM-DD 반환, 아니면 None"""
    try:
        return date(year, month, day).isoformat()
    except (TypeError, ValueError):
        return None


def _resolve_short_date(month: int, day: int, ref: Optional[date] = None) -> Optional[str]:
    """
    연도 없는 MM/DD를 ISO 날짜로 변환.
    오늘 기준 과거 날짜면 다음 해로 해석 (마감일이므로 미래여야 함).
    """
    today = ref or date.today()
    candidate = _safe_date(today.year, month, day)
    if candidate is None:
        return None
    if date.fromisoformat(candidate) < today:
        # 이미 지난 월/일 → 내년 해석
        candidate = _safe_date(today.year + 1, month, day)
    return candidate


def normalize_deadline(text: str, ref: Optional[date] = None) -> Tuple[str, str]:
    """
    마감일 텍스트를 표준화하여 (deadline_date, deadline_label) 튜플 반환.

    deadline_date  : ISO 8601 (YYYY-MM-DD) 또는 빈 문자열
    deadline_label : '상시채용' / '오늘마감' / '내일마감' / '마감임박' / '' (정상 날짜인 경우)

    명확한 마감일이 아니거나 등록일로 추정되면 ("", "") 반환 (값을 버림).
    """
    if not isinstance(text, str):
        return ("", "")

    raw = text.strip()
    if not raw:
        return ("", "")

    today = ref or date.today()

    # 1) 등록일 (잡코리아 카드 버그 케이스) → 마감일 아님 → 폐기
    if _JK_REGISTERED_RE.match(raw):
        return ("", "")

    # 2) 상시채용 류
    if any(tok in raw for tok in _ROLLING_TOKENS):
        return ("", _ROLLING_LABEL)

    # 3) 오늘/내일 마감
    if _TODAY_RE.match(raw):
        return (today.isoformat(), "오늘마감")
    if _TOMORROW_RE.match(raw):
        return ((today + timedelta(days=1)).isoformat(), "내일마감")

    # 4) D-N 형식 (사람인)
    m = _D_DAY_RE.match(raw)
    if m:
        days_left = int(m.group(1))
        target = today + timedelta(days=days_left)
        label = "오늘마감" if days_left == 0 else (
                "내일마감" if days_left == 1 else (
                "마감임박" if days_left <= 3 else ""))
        return (target.isoformat(), label)

    # 5) YYYY-MM-DD
    m = _ISO_RE.match(raw)
    if m:
        iso = _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if iso:
            return (iso, "")

    # 6) YYYY.MM.DD
    m = _DOT_RE.match(raw)
    if m:
        iso = _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if iso:
            return (iso, "")

    # 7) ~ MM/DD 또는 ~ YYYY-MM-DD
    m = _TILDE_RE.match(raw)
    if m:
        year_str, month, day = m.group(1), int(m.group(2)), int(m.group(3))
        if year_str:
            iso = _safe_date(int(year_str), month, day)
        else:
            iso = _resolve_short_date(month, day, today)
        if iso:
            return (iso, "")

    # 8) 마감임박 라벨만 있는 케이스
    if _IMMINENT_RE.search(raw):
        return ("", "마감임박")

    # 9) 미상 — 폐기 (근거 없는 텍스트는 마감일로 보존하지 않음)
    return ("", "")


# ════════════════════════════════════════════════════════════════
# URL 정규화
# ════════════════════════════════════════════════════════════════

# 트래킹 파라미터 (제거 대상)
_TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "ref", "referer", "referrer", "fbclid", "gclid", "msclkid", "src",
}


def normalize_url(url: str) -> str:
    """
    URL에서 트래킹 파라미터를 제거하고 fragment를 잘라낸다.
    사이트별 ID 파라미터(rec_idx, gh_jid 등)는 보존한다.
    """
    if not isinstance(url, str) or not url.strip():
        return ""

    try:
        parsed = urlparse(url.strip())
        # 쿼리에서 트래킹 파라미터만 제거
        kept = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=False)
                if k.lower() not in _TRACKING_PARAMS]
        new_query = urlencode(kept, doseq=True)
        cleaned = parsed._replace(query=new_query, fragment="")
        return urlunparse(cleaned)
    except Exception:
        return url.strip()
