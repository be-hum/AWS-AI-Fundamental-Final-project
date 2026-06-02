"""
SQLite 데이터베이스 엔진
========================
파일: output/job_database.db

테이블: postings
  uid         TEXT PRIMARY KEY  — 회사명+제목+링크 SHA-256
  title       TEXT              — 공고 제목
  company     TEXT              — 회사명
  company_normalized TEXT        — 정규화된 회사명
  description TEXT              — 검색용 통합 텍스트 (_search_text)
  link        TEXT              — 공고 URL
  location    TEXT              — 근무지
  source      TEXT              — 출처 사이트
  keyword     TEXT              — 검색 키워드
  deadline    TEXT              — 마감일 (텍스트)
  deadline_date      TEXT       — 마감일 (YYYY-MM-DD)
  deadline_label     TEXT       — 마감일 라벨 ('상시채용' 등)
  min_exp     INTEGER           — 최소 경력 (신입=0, 무관=-1, 미기재=NULL)
  max_exp     INTEGER           — 최대 경력
  tech_stack  TEXT              — 기술 스택 (JSON 배열)
  category    TEXT              — 주 카테고리 (직무 분류)
  categories_all TEXT           — 전체 카테고리 (JSON 배열, 다중 라벨)
  posted_date TEXT              — 수집 일시 (ISO 8601)
  updated_at  TEXT              — 마지막 업데이트 일시

Upsert 전략:
  - 신규 uid → INSERT (posted_date 기록)
  - 기존 uid → 마감일이 더 최신이면 deadline + updated_at만 갱신
"""

import json
import logging
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Generator, List, Optional

import pandas as pd

logger = logging.getLogger(__name__)

# __file__ 기반 절대 경로 — 어느 디렉터리에서 실행해도 동일하게 동작
# database.py는 프로젝트 루트에 위치하므로 dirname(__file__)이 곧 루트
_ROOT   = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(_ROOT, "output", "job_database.db")

# ── DDL ──────────────────────────────────────────────────────────
_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS postings (
    uid                TEXT    PRIMARY KEY,
    title              TEXT    NOT NULL,
    company            TEXT,
    company_normalized TEXT,
    description        TEXT,
    link               TEXT,
    location           TEXT,
    source             TEXT,
    keyword            TEXT,
    deadline           TEXT,
    deadline_date      TEXT,
    deadline_label     TEXT,
    min_exp            INTEGER,
    max_exp            INTEGER,
    tech_stack         TEXT,
    category           TEXT,
    categories_all     TEXT,
    posted_date        TEXT    NOT NULL,
    updated_at         TEXT    NOT NULL
);
"""

_CREATE_INDEX_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_source             ON postings(source);",
    "CREATE INDEX IF NOT EXISTS idx_location           ON postings(location);",
    "CREATE INDEX IF NOT EXISTS idx_min_exp            ON postings(min_exp);",
    "CREATE INDEX IF NOT EXISTS idx_deadline           ON postings(deadline);",
    "CREATE INDEX IF NOT EXISTS idx_deadline_date      ON postings(deadline_date);",
    "CREATE INDEX IF NOT EXISTS idx_company_normalized ON postings(company_normalized);",
    "CREATE INDEX IF NOT EXISTS idx_category           ON postings(category);",
]

# 기존 DB에 누락된 컬럼이 있으면 자동 추가 (idempotent)
_MIGRATIONS = [
    ("company_normalized", "ALTER TABLE postings ADD COLUMN company_normalized TEXT"),
    ("deadline_date",      "ALTER TABLE postings ADD COLUMN deadline_date      TEXT"),
    ("deadline_label",     "ALTER TABLE postings ADD COLUMN deadline_label     TEXT"),
    ("category",           "ALTER TABLE postings ADD COLUMN category           TEXT"),
    ("categories_all",     "ALTER TABLE postings ADD COLUMN categories_all     TEXT"),
]


# ════════════════════════════════════════════════════════════════
# 연결 관리
# ════════════════════════════════════════════════════════════════

@contextmanager
def get_connection(db_path: str = DB_PATH) -> Generator[sqlite3.Connection, None, None]:
    """SQLite 연결 컨텍스트 매니저"""
    parent = os.path.dirname(os.path.abspath(db_path))
    os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row  # 컬럼명으로 접근 가능
    conn.execute("PRAGMA journal_mode=WAL;")   # 동시 읽기 성능 향상
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ════════════════════════════════════════════════════════════════
# 초기화
# ════════════════════════════════════════════════════════════════

def init_db(db_path: str = DB_PATH) -> None:
    """DB 파일 및 테이블 초기화 (없으면 생성, 있으면 컬럼/인덱스 보강)"""
    with get_connection(db_path) as conn:
        conn.execute(_CREATE_TABLE_SQL)

        # 기존 DB에 누락된 컬럼이 있으면 추가
        existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(postings)")}
        for col_name, alter_sql in _MIGRATIONS:
            if col_name not in existing_cols:
                conn.execute(alter_sql)
                logger.info("DB 컬럼 추가: %s", col_name)

        for idx_sql in _CREATE_INDEX_SQL:
            conn.execute(idx_sql)
    logger.info("DB 초기화 완료: %s", db_path)


# ════════════════════════════════════════════════════════════════
# DataFrame → DB 변환 헬퍼
# ════════════════════════════════════════════════════════════════

def _row_to_record(row: pd.Series, now: str) -> dict:
    """DataFrame 행을 DB 레코드 dict로 변환"""
    # tech_stack: 리스트 → JSON 문자열
    tech = row.get("tech_stack", [])
    if isinstance(tech, list):
        tech_json = json.dumps(tech, ensure_ascii=False)
    elif isinstance(tech, str) and tech.startswith("["):
        tech_json = tech  # 이미 JSON 문자열
    else:
        tech_json = "[]"

    # min_exp / max_exp: pandas Int64 → Python int or None
    def _to_int(val) -> Optional[int]:
        try:
            return None if pd.isna(val) else int(val)
        except (TypeError, ValueError):
            return None

    # 정규화된 URL이 있으면 우선 사용
    url = (
        str(row.get("공고URL_정규화", "") or "").strip()
        or str(row.get("공고URL", "") or "").strip()
    )

    # 카테고리 — 다중 라벨은 JSON 직렬화
    cats_all = row.get("카테고리_전체", [])
    if isinstance(cats_all, list):
        cats_json = json.dumps(cats_all, ensure_ascii=False)
    elif isinstance(cats_all, str) and cats_all.startswith("["):
        cats_json = cats_all
    else:
        cats_json = "[]"

    return {
        "uid":                str(row.get("uid", "") or ""),
        "title":              str(row.get("공고제목", "") or ""),
        "company":            str(row.get("회사명", "") or ""),
        "company_normalized": str(row.get("회사명_정규화", "") or ""),
        "description":        str(row.get("_search_text", "") or ""),
        "link":               url,
        "location":           str(row.get("근무지", "") or ""),
        "source":             str(row.get("출처", "") or ""),
        "keyword":            str(row.get("검색키워드", "") or ""),
        "deadline":           str(row.get("마감일", "") or ""),
        "deadline_date":      str(row.get("마감일_날짜", "") or ""),
        "deadline_label":     str(row.get("마감일_라벨", "") or ""),
        "min_exp":            _to_int(row.get("min_exp")),
        "max_exp":            _to_int(row.get("max_exp")),
        "tech_stack":         tech_json,
        "category":           str(row.get("카테고리", "") or "미분류"),
        "categories_all":     cats_json,
        "posted_date":        now,
        "updated_at":         now,
    }


# ════════════════════════════════════════════════════════════════
# Upsert
# ════════════════════════════════════════════════════════════════

_INSERT_OR_IGNORE_SQL = """
INSERT OR IGNORE INTO postings
    (uid, title, company, company_normalized, description, link, location,
     source, keyword, deadline, deadline_date, deadline_label,
     min_exp, max_exp, tech_stack, category, categories_all,
     posted_date, updated_at)
VALUES
    (:uid, :title, :company, :company_normalized, :description, :link, :location,
     :source, :keyword, :deadline, :deadline_date, :deadline_label,
     :min_exp, :max_exp, :tech_stack, :category, :categories_all,
     :posted_date, :updated_at);
"""

_UPDATE_DEADLINE_SQL = """
UPDATE postings
SET    deadline       = :deadline,
       deadline_date  = :deadline_date,
       deadline_label = :deadline_label,
       updated_at     = :updated_at
WHERE  uid = :uid
  AND  (
       (deadline_date IS NULL OR deadline_date = '' OR deadline_date < :deadline_date)
       OR (deadline IS NULL OR deadline = '')
  );
"""


def upsert_jobs(df: pd.DataFrame, db_path: str = DB_PATH) -> tuple[int, int]:
    """
    DataFrame의 공고를 DB에 Upsert한다.

    전략:
    - 신규 uid → INSERT (posted_date 기록)
    - 기존 uid → 마감일이 더 최신이면 deadline + updated_at만 갱신

    반환값: (inserted_count, updated_count)
    """
    if df.empty:
        return 0, 0

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    records = [_row_to_record(row, now) for _, row in df.iterrows()]

    # uid 없는 레코드 제외
    records = [r for r in records if r["uid"]]

    if not records:
        return 0, 0

    with get_connection(db_path) as conn:
        # ── 1) 기존 uid 일괄 조회 (단 1회 SELECT) ──────────────
        uid_list = [r["uid"] for r in records]
        placeholders = ",".join("?" * len(uid_list))
        existing_uids: set[str] = {
            row[0]
            for row in conn.execute(
                f"SELECT uid FROM postings WHERE uid IN ({placeholders})", uid_list
            ).fetchall()
        }

        new_records    = [r for r in records if r["uid"] not in existing_uids]
        update_records = [r for r in records if r["uid"] in existing_uids]

        # ── 2) 신규 배치 INSERT ─────────────────────────────────
        if new_records:
            conn.executemany(_INSERT_OR_IGNORE_SQL, new_records)

        # ── 3) 마감일 배치 UPDATE (total_changes 델타로 실제 수 추적) ──
        updated = 0
        if update_records:
            before_changes = conn.execute("SELECT total_changes()").fetchone()[0]
            conn.executemany(_UPDATE_DEADLINE_SQL, update_records)
            after_changes = conn.execute("SELECT total_changes()").fetchone()[0]
            updated = after_changes - before_changes

    inserted = len(new_records)
    skipped  = len(update_records) - updated

    logger.info(
        "DB Upsert 완료 [%s]: 신규 %d건 / 마감일 갱신 %d건 / 변경없음 %d건 (총 처리 %d건)",
        os.path.basename(db_path), inserted, updated, skipped, len(records),
    )
    return inserted, updated


# ════════════════════════════════════════════════════════════════
# 조회
# ════════════════════════════════════════════════════════════════

def query_jobs(
    db_path: str = DB_PATH,
    sources: Optional[List[str]] = None,
    location: Optional[str] = None,
    min_exp: Optional[int] = None,
    max_exp: Optional[int] = None,
    keyword: Optional[str] = None,
    categories: Optional[List[str]] = None,
    exclude_non_it: bool = False,
    tech_any: Optional[List[str]] = None,
    deadline_after: Optional[str] = None,
    only_active_deadline: bool = False,
    limit: int = 5000,
) -> pd.DataFrame:
    """
    SQL 필터로 공고를 조회하여 DataFrame으로 반환한다.
    search_engine.py의 하이브리드 검색 + 대시보드 필터에서 사용.

    매개변수:
      sources        : 출처 사이트 IN 절
      location       : 근무지 LIKE
      min_exp        : 신청자 경력 (이 값 ≤ 공고 min_exp 인 공고)
      max_exp        : 동일하게 max_exp 매칭
      keyword        : 제목/회사명/설명 LIKE 통합 검색
      categories     : ['백엔드', '데이터/AI'] 같은 카테고리 IN 절
      exclude_non_it : True면 category가 '비IT/기타'인 공고 제외
      tech_any       : 기술 키워드 OR 매칭 (tech_stack JSON 문자열에 LIKE)
      deadline_after : 'YYYY-MM-DD' — 이 날짜 이후 마감 공고만
      only_active_deadline : True면 deadline_label이 '상시채용'이거나 deadline_date >= today
      limit          : 최대 반환 건수
    """
    init_db(db_path)
    conditions: List[str] = []
    params: List = []

    if sources:
        placeholders = ",".join("?" * len(sources))
        conditions.append(f"source IN ({placeholders})")
        params.extend(sources)

    if location:
        conditions.append("location LIKE ?")
        params.append(f"%{location}%")

    if min_exp is not None:
        conditions.append("(min_exp IS NULL OR min_exp <= ?)")
        params.append(min_exp)

    if max_exp is not None:
        conditions.append("(max_exp IS NULL OR max_exp >= ?)")
        params.append(max_exp)

    if keyword:
        conditions.append("(title LIKE ? OR description LIKE ? OR company LIKE ?)")
        params.extend([f"%{keyword}%"] * 3)

    if categories:
        # 주 카테고리 IN 절
        placeholders = ",".join("?" * len(categories))
        conditions.append(f"category IN ({placeholders})")
        params.extend(categories)

    if exclude_non_it:
        conditions.append("(category IS NULL OR category != '비IT/기타')")

    if tech_any:
        # tech_stack은 JSON 문자열 — 각 키워드를 LIKE OR로 결합
        tech_clauses = ["tech_stack LIKE ?" for _ in tech_any]
        conditions.append("(" + " OR ".join(tech_clauses) + ")")
        params.extend([f'%"{t}"%' for t in tech_any])

    if deadline_after:
        conditions.append("(deadline_date IS NOT NULL AND deadline_date >= ?)")
        params.append(deadline_after)

    if only_active_deadline:
        from datetime import date as _date
        today = _date.today().isoformat()
        conditions.append(
            "(deadline_label = '상시채용' "
            " OR (deadline_date IS NOT NULL AND deadline_date >= ?)"
            " OR (deadline_date IS NULL AND deadline_label IS NULL))"
        )
        params.append(today)

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    sql   = f"SELECT * FROM postings {where} ORDER BY posted_date DESC LIMIT ?"
    params.append(limit)

    with get_connection(db_path) as conn:
        df = pd.read_sql_query(sql, conn, params=params)

    # JSON 컬럼 복원
    if "tech_stack" in df.columns:
        df["tech_stack"] = df["tech_stack"].apply(_parse_tech_stack_json)
    if "categories_all" in df.columns:
        df["categories_all"] = df["categories_all"].apply(_parse_tech_stack_json)

    return df


def query_jobs_paged(
    db_path: str = DB_PATH,
    page: int = 1,
    page_size: int = 20,
    order_by: str = "posted_date",
    order_dir: str = "DESC",
    **filters,
) -> tuple:
    """
    필터 + 페이지네이션 조회.

    매개변수:
      page       : 1-based 페이지 번호
      page_size  : 페이지당 건수
      order_by   : 정렬 컬럼 (posted_date / deadline_date / company_normalized)
      order_dir  : 'ASC' / 'DESC'
      **filters  : query_jobs와 동일한 필터 매개변수 (limit 제외)

    반환값:
      (DataFrame, total_count, total_pages)
    """
    init_db(db_path)
    # 정렬 컬럼 화이트리스트 (SQL 인젝션 방지)
    allowed_order = {
        "posted_date", "deadline_date", "company_normalized",
        "category", "title", "updated_at",
    }
    if order_by not in allowed_order:
        order_by = "posted_date"
    order_dir = "DESC" if order_dir.upper() != "ASC" else "ASC"

    page = max(1, page)
    page_size = max(1, min(200, page_size))  # 상한 200
    offset = (page - 1) * page_size

    # 1) 전체 카운트 (필터만 동일하게 적용)
    conditions, params = _build_where(**filters)
    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    with get_connection(db_path) as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM postings {where_sql}", params
        ).fetchone()[0]

        # NULL이 뒤로 가도록 ORDER BY 처리
        null_clause = f"{order_by} IS NULL, " if order_dir == "ASC" else f"{order_by} IS NULL, "
        page_sql = (
            f"SELECT * FROM postings {where_sql} "
            f"ORDER BY {null_clause}{order_by} {order_dir} "
            f"LIMIT ? OFFSET ?"
        )
        df = pd.read_sql_query(page_sql, conn, params=params + [page_size, offset])

    # JSON 컬럼 복원
    if "tech_stack" in df.columns:
        df["tech_stack"] = df["tech_stack"].apply(_parse_tech_stack_json)
    if "categories_all" in df.columns:
        df["categories_all"] = df["categories_all"].apply(_parse_tech_stack_json)

    total_pages = max(1, (total + page_size - 1) // page_size)
    return df, total, total_pages


def _build_where(
    sources: Optional[List[str]] = None,
    location: Optional[str] = None,
    min_exp: Optional[int] = None,
    max_exp: Optional[int] = None,
    keyword: Optional[str] = None,
    categories: Optional[List[str]] = None,
    exclude_non_it: bool = False,
    tech_any: Optional[List[str]] = None,
    deadline_after: Optional[str] = None,
    only_active_deadline: bool = False,
) -> tuple:
    """query_jobs와 동일한 WHERE 조건을 (conditions, params) 튜플로 반환"""
    conditions: List[str] = []
    params: List = []

    if sources:
        placeholders = ",".join("?" * len(sources))
        conditions.append(f"source IN ({placeholders})")
        params.extend(sources)
    if location:
        conditions.append("location LIKE ?")
        params.append(f"%{location}%")
    if min_exp is not None:
        conditions.append("(min_exp IS NULL OR min_exp <= ?)")
        params.append(min_exp)
    if max_exp is not None:
        conditions.append("(max_exp IS NULL OR max_exp >= ?)")
        params.append(max_exp)
    if keyword:
        conditions.append("(title LIKE ? OR description LIKE ? OR company LIKE ?)")
        params.extend([f"%{keyword}%"] * 3)
    if categories:
        placeholders = ",".join("?" * len(categories))
        conditions.append(f"category IN ({placeholders})")
        params.extend(categories)
    if exclude_non_it:
        conditions.append("(category IS NULL OR category != '비IT/기타')")
    if tech_any:
        tech_clauses = ["tech_stack LIKE ?" for _ in tech_any]
        conditions.append("(" + " OR ".join(tech_clauses) + ")")
        params.extend([f'%"{t}"%' for t in tech_any])
    if deadline_after:
        conditions.append("(deadline_date IS NOT NULL AND deadline_date >= ?)")
        params.append(deadline_after)
    if only_active_deadline:
        from datetime import date as _date
        today = _date.today().isoformat()
        conditions.append(
            "(deadline_label = '상시채용' "
            " OR (deadline_date IS NOT NULL AND deadline_date >= ?)"
            " OR (deadline_date IS NULL AND deadline_label IS NULL))"
        )
        params.append(today)

    return conditions, params


def _parse_tech_stack_json(val: str) -> list:
    """DB에서 읽은 tech_stack JSON 문자열을 리스트로 변환"""
    if not isinstance(val, str) or not val.strip():
        return []
    try:
        result = json.loads(val)
        return result if isinstance(result, list) else []
    except (json.JSONDecodeError, ValueError):
        return []


def count_jobs(db_path: str = DB_PATH) -> int:
    """DB 전체 공고 수 반환"""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT COUNT(*) FROM postings").fetchone()
        return row[0] if row else 0


def get_sources(db_path: str = DB_PATH) -> List[str]:
    """DB에 저장된 출처 목록 반환"""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT DISTINCT source FROM postings ORDER BY source"
        ).fetchall()
        return [r[0] for r in rows if r[0]]


def get_categories(db_path: str = DB_PATH, include_non_it: bool = True) -> List[tuple]:
    """
    DB에 저장된 카테고리 목록을 (이름, 건수) 순으로 반환.
    UI 카테고리 칩 / 필터 옵션 생성에 사용.
    """
    init_db(db_path)
    with get_connection(db_path) as conn:
        sql = (
            "SELECT category, COUNT(*) FROM postings "
            "WHERE category IS NOT NULL AND category != '' "
        )
        if not include_non_it:
            sql += "AND category != '비IT/기타' "
        sql += "GROUP BY category ORDER BY COUNT(*) DESC"
        return [(r[0], r[1]) for r in conn.execute(sql).fetchall()]


def get_tech_keywords(db_path: str = DB_PATH, top_n: int = 30) -> List[tuple]:
    """
    DB 전체 공고의 tech_stack 키워드 빈도 Top N 반환 (이름, 건수).
    UI 기술스택 필터 옵션에 사용.
    """
    init_db(db_path)
    from collections import Counter
    counter: Counter = Counter()
    with get_connection(db_path) as conn:
        for (val,) in conn.execute(
            "SELECT tech_stack FROM postings WHERE tech_stack IS NOT NULL"
        ):
            techs = _parse_tech_stack_json(val)
            counter.update(techs)
    return counter.most_common(top_n)


def get_locations(db_path: str = DB_PATH, top_n: int = 20) -> List[tuple]:
    """근무지 빈도 Top N (이름, 건수). 빈 값 제외."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT location, COUNT(*) FROM postings "
            "WHERE location IS NOT NULL AND location != '' "
            "GROUP BY location ORDER BY COUNT(*) DESC LIMIT ?",
            (top_n,),
        ).fetchall()
        return [(r[0], r[1]) for r in rows]


def get_db_stats(db_path: str = DB_PATH) -> dict:
    """DB 통계 반환 (대시보드 통계 탭용)"""
    init_db(db_path)
    with get_connection(db_path) as conn:
        total = conn.execute("SELECT COUNT(*) FROM postings").fetchone()[0]
        by_source = dict(conn.execute(
            "SELECT source, COUNT(*) FROM postings GROUP BY source ORDER BY COUNT(*) DESC"
        ).fetchall())
        by_category = dict(conn.execute(
            "SELECT category, COUNT(*) FROM postings "
            "WHERE category IS NOT NULL AND category != '' "
            "GROUP BY category ORDER BY COUNT(*) DESC"
        ).fetchall())
        intern_count = conn.execute(
            "SELECT COUNT(*) FROM postings WHERE category = '인턴' "
            "OR title LIKE '%인턴%' OR title LIKE '%intern%'"
        ).fetchone()[0]
        has_deadline_date = conn.execute(
            "SELECT COUNT(*) FROM postings "
            "WHERE deadline_date IS NOT NULL AND deadline_date != ''"
        ).fetchone()[0]
        rolling_count = conn.execute(
            "SELECT COUNT(*) FROM postings WHERE deadline_label = '상시채용'"
        ).fetchone()[0]

    return {
        "total":              total,
        "by_source":          by_source,
        "by_category":        by_category,
        "intern_count":       intern_count,
        "has_deadline_date":  has_deadline_date,
        "rolling_count":      rolling_count,
        # 하위 호환
        "has_deadline":       has_deadline_date + rolling_count,
    }
