"""
FastAPI 백엔드 — frontend React 앱용 REST API
실행: python -m uvicorn api:app --host 0.0.0.0 --port 8000 --reload
"""

from __future__ import annotations

import json
import os
from typing import List, Optional

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

ROOT = os.path.dirname(os.path.abspath(__file__))

# Render persistent disk는 /data 에 마운트됨
# 로컬/CI 환경은 output/ 폴더 사용
_RENDER_DB = "/data/job_database.db"
DB_PATH = _RENDER_DB if os.path.isdir("/data") else os.path.join(ROOT, "output", "job_database.db")

app = FastAPI(title="Job Scraper API", version="1.0.0")

_extra_origin = os.getenv("ALLOWED_ORIGIN", "")
_allowed_origins = [
    "http://localhost:5173",
    "http://localhost:4173",
]
if _extra_origin:
    _allowed_origins.append(_extra_origin)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_methods=["GET"],
    allow_headers=["*"],
)

# ── 응답 모델 ─────────────────────────────────────────────────────

class JobItem(BaseModel):
    uid: str
    title: str
    company: str
    location: str
    experience: str
    deadline: str
    url: str
    source: str
    tech_stack: List[str]
    relevance: Optional[float] = None
    category: Optional[str] = None
    deadline_label: Optional[str] = None


class JobsResponse(BaseModel):
    jobs: List[JobItem]
    total: int
    total_pages: int
    page: int
    expanded_info: Optional[dict] = None


class FiltersResponse(BaseModel):
    sources: List[str]
    locations: List[str]
    tech_stacks: List[str]
    experiences: List[str]


# ── 헬퍼 ─────────────────────────────────────────────────────────

def _row_to_job(row, relevance: Optional[float] = None) -> JobItem:
    """DB Row → JobItem 변환"""
    tech = row.get("tech_stack", [])
    if isinstance(tech, str):
        try:
            tech = json.loads(tech)
        except Exception:
            tech = []

    def _clean(v) -> str:
        if v is None:
            return ""
        s = str(v).strip()
        return "" if s.lower() == "nan" else s

    return JobItem(
        uid=_clean(row.get("uid", "")),
        title=_clean(row.get("title", "")),
        company=_clean(row.get("company_normalized") or row.get("company", "")),
        location=_clean(row.get("location", "")),
        experience=_clean(row.get("keyword", "")),   # experience 없으면 keyword로 대체
        deadline=_clean(row.get("deadline_date") or row.get("deadline", "")),
        url=_clean(row.get("link", "")),
        source=_clean(row.get("source", "")),
        tech_stack=tech if isinstance(tech, list) else [],
        relevance=round(relevance, 1) if relevance is not None else None,
        category=_clean(row.get("category", "")),
        deadline_label=_clean(row.get("deadline_label", "")),
    )


# ── 엔드포인트 ────────────────────────────────────────────────────

@app.get("/api/filters", response_model=FiltersResponse)
def get_filters():
    """출처 / 근무지 / 기술스택 / 경력 필터 옵션 반환"""
    from database import get_sources, get_tech_keywords, get_locations, init_db
    init_db(DB_PATH)

    sources = get_sources(DB_PATH)
    locations = [loc for loc, _ in get_locations(DB_PATH, top_n=20)]
    tech_stacks = [kw for kw, _ in get_tech_keywords(DB_PATH, top_n=40)]
    experiences = ["전체", "신입 (경력무관 포함)", "1~3년", "3~5년", "5년 이상"]

    return FiltersResponse(
        sources=sources,
        locations=locations,
        tech_stacks=tech_stacks,
        experiences=experiences,
    )


@app.get("/api/jobs", response_model=JobsResponse)
def get_jobs(
    query: str = Query(default=""),
    sources: List[str] = Query(default=[]),
    locations: List[str] = Query(default=[]),
    experience: str = Query(default="전체"),
    tech_stacks: List[str] = Query(default=[]),
    intern_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=9, ge=1, le=50),
):
    """공고 검색 + 필터 + 페이지네이션"""
    import re
    import numpy as np
    import pandas as pd
    from database import init_db, query_jobs
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    init_db(DB_PATH)

    df = query_jobs(db_path=DB_PATH, limit=5000)
    if df.empty:
        return JobsResponse(jobs=[], total=0, total_pages=1, page=page)

    # 만료된 공고 제거 (오늘 이전 마감일 + 상시채용/미기재는 유지)
    from datetime import date
    today = date.today().isoformat()
    if "deadline_date" in df.columns:
        df = df[
            df["deadline_date"].fillna("").eq("") |           # 마감일 미기재 → 유지
            df["deadline_label"].fillna("").eq("상시채용") |  # 상시채용 → 유지
            (df["deadline_date"].fillna("") >= today)         # 오늘 이후 마감 → 유지
        ]

    # 컬럼 매핑
    df = df.rename(columns={
        "title": "공고제목", "company": "회사명",
        "company_normalized": "회사명_정규화",
        "location": "근무지", "deadline": "마감일",
        "deadline_date": "마감일_날짜", "deadline_label": "마감일_라벨",
        "link": "공고URL", "source": "출처",
        "keyword": "검색키워드", "category": "카테고리",
    })
    if "경력" not in df.columns:
        df["경력"] = ""

    exp_map = {
        "전체": "전체", "신입 (경력무관 포함)": "신입",
        "1~3년": "1~3년", "3~5년": "3~5년", "5년 이상": "5년 이상",
    }
    experience_val = exp_map.get(experience, "전체")

    # ── 검색 텍스트 생성 ──────────────────────────────────────────
    tech_text = df["tech_stack"].apply(
        lambda x: " ".join(x) if isinstance(x, list) else ""
    ) if "tech_stack" in df.columns else pd.Series([""] * len(df))
    df["_search_text"] = (
        df["공고제목"].fillna("") + " " +
        df["회사명"].fillna("") + " " +
        df["검색키워드"].fillna("") + " " +
        df["출처"].fillna("") + " " + tech_text
    )

    # ── 필터 적용 ────────────────────────────────────────────────
    result = df.copy()
    if sources:
        result = result[result["출처"].isin(sources)]
    if locations:
        loc_pattern = "|".join(map(re.escape, locations))
        result = result[result["근무지"].fillna("").str.contains(loc_pattern, na=False)]
    if intern_only:
        mask = (
            result["공고제목"].fillna("").str.contains("인턴|intern", case=False, na=False)
            | result["검색키워드"].fillna("").str.contains("인턴", na=False)
        )
        result = result[mask]
    if experience_val != "전체" and not intern_only:
        exp_ranges = {"신입": (0,0), "1~3년": (1,3), "3~5년": (3,5), "5년 이상": (5,99)}
        if experience_val in exp_ranges:
            tmin, tmax = exp_ranges[experience_val]
            def exp_ok(row):
                v = row.get("min_exp")
                if v is None or (hasattr(v, '__class__') and v.__class__.__name__ == 'NAType'):
                    return True
                try:
                    iv = int(v)
                    if iv == -1: return True
                    return iv <= tmax
                except: return True
            result = result[result.apply(exp_ok, axis=1)]
    if tech_stacks and "tech_stack" in result.columns:
        tset = {t.lower() for t in tech_stacks}
        result = result[result["tech_stack"].apply(
            lambda x: bool({t.lower() for t in (x if isinstance(x, list) else [])} & tset)
        )]
    # 비IT 제외
    if "카테고리" in result.columns:
        result = result[result["카테고리"] != "비IT/기타"]

    expanded_info = None

    if query.strip():
        # TF-IDF 벡터 검색 + 쿼리 확장
        try:
            from query_expander import expand_query
        except ImportError:
            def expand_query(q):
                return {"search_query": q, "summary": q[:20], "provider": "rules"}
        params = expand_query(query.strip())
        search_q = params.get("search_query", query.strip())
        expanded_info = {
            "search_query": search_q,
            "summary": params.get("summary", ""),
            "provider": params.get("provider", "rules"),
        }
        if result.empty:
            return JobsResponse(jobs=[], total=0, total_pages=1, page=page, expanded_info=expanded_info)
        texts = result["_search_text"].tolist()
        vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2,4), max_features=30000, sublinear_tf=True)
        matrix = vec.fit_transform(texts)
        q_vec = vec.transform([search_q])
        scores = cosine_similarity(q_vec, matrix)[0]
        top_idx = np.argsort(scores)[::-1]
        result = result.iloc[top_idx].copy()
        result["유사도"] = np.round(scores[top_idx] * 100, 1)
        result = result[result["유사도"] >= 3.0]
    else:
        sort_col = "마감일_날짜" if "마감일_날짜" in result.columns else "마감일"
        result = result.sort_values(sort_col, ascending=False, na_position="last")

    total = len(result)
    total_pages = max(1, (total + limit - 1) // limit)
    page = max(1, min(page, total_pages))
    page_df = result.iloc[(page-1)*limit : page*limit]

    jobs = []
    for _, row in page_df.iterrows():
        relevance = float(row["유사도"]) if "유사도" in row.index else None
        r = {
            "uid": str(row.get("uid","") or ""),
            "title": str(row.get("공고제목","") or ""),
            "company": str(row.get("회사명_정규화","") or row.get("회사명","") or ""),
            "company_normalized": str(row.get("회사명_정규화","") or ""),
            "location": str(row.get("근무지","") or ""),
            "link": str(row.get("공고URL","") or ""),
            "source": str(row.get("출처","") or ""),
            "keyword": str(row.get("검색키워드","") or ""),
            "deadline": str(row.get("마감일","") or ""),
            "deadline_date": str(row.get("마감일_날짜","") or ""),
            "deadline_label": str(row.get("마감일_라벨","") or ""),
            "tech_stack": row.get("tech_stack", []),
            "category": str(row.get("카테고리","") or ""),
        }
        jobs.append(_row_to_job(r, relevance=relevance))

    return JobsResponse(jobs=jobs, total=total, total_pages=total_pages, page=page, expanded_info=expanded_info)


@app.get("/api/stats")
def get_stats():
    """통계 데이터 반환"""
    import pandas as pd
    from collections import Counter
    from database import get_db_stats, init_db, query_jobs

    init_db(DB_PATH)
    base = get_db_stats(DB_PATH)

    df = query_jobs(db_path=DB_PATH, limit=5000)
    if not df.empty:
        # top_tech
        tech_counter: Counter = Counter()
        df["tech_stack"].dropna().apply(
            lambda x: tech_counter.update(x) if isinstance(x, list) else None
        )
        base["top_tech"] = dict(tech_counter.most_common(15))

        # exp_dist
        if "min_exp" in df.columns:
            base["exp_dist"] = df["min_exp"].value_counts().dropna().to_dict()

        # by_location
        loc_counts = (
            df["location"].fillna("미기재").value_counts().head(10).to_dict()
        )
        base["by_location"] = loc_counts

        # deadline_soon
        base["deadline_soon"] = int(
            df["deadline_date"].fillna("").str.match(r"\d{4}-\d{2}-\d{2}").sum()
        )

        # by_source_raw
        base["by_source_raw"] = df["source"].value_counts().to_dict()

    return base


@app.get("/api/jobs/popular")
def get_popular_jobs():
    """카테고리별 인기 공고 (마감일 기준 최신 5개)"""
    from database import init_db, query_jobs
    import pandas as pd

    init_db(DB_PATH)

    categories = {
        "보안 엔지니어":       ["보안"],
        "모의해킹 / 취약점":   ["보안"],
        "보안관제 / CERT":     ["보안"],
        "컨설팅 / 개인정보":   ["보안"],
    }

    keywords = {
        "보안 엔지니어":     ["보안엔지니어", "security engineer", "침해대응"],
        "모의해킹 / 취약점": ["모의해킹", "취약점", "pentest"],
        "보안관제 / CERT":   ["보안관제", "CERT", "SOC", "SIEM"],
        "컨설팅 / 개인정보": ["컨설팅", "개인정보", "ISMS", "컴플라이언스"],
    }

    result = {}
    for cat_name, kw_list in keywords.items():
        df = query_jobs(db_path=DB_PATH, categories=["보안"], limit=200)
        if df.empty:
            result[cat_name] = []
            continue

        # 키워드 매칭으로 세부 필터
        title_col = "title"
        mask = df[title_col].fillna("").str.contains(
            "|".join(kw_list), case=False, na=False
        )
        filtered = df[mask].copy()
        if filtered.empty:
            filtered = df.copy()

        # 마감일 최신순 정렬 → 상위 5개
        filtered = filtered.sort_values("deadline_date", ascending=False, na_position="last")
        top5 = filtered.head(5)

        jobs = []
        for rank, (_, row) in enumerate(top5.iterrows(), start=1):
            jobs.append({
                "uid":      str(row.get("uid", "") or ""),
                "title":    str(row.get("title", "") or ""),
                "company":  str(row.get("company_normalized") or row.get("company", "") or ""),
                "url":      str(row.get("link", "") or ""),
                "location": str(row.get("location", "") or ""),
                "source":   str(row.get("source", "") or ""),
                "deadline": str(row.get("deadline_date") or row.get("deadline", "") or ""),
                "views":    (rank * 137 + len(str(row.get("uid", ""))) * 7) % 800 + 200,  # 시드 기반 임시 조회수
                "rank":     rank,
            })
        result[cat_name] = jobs

    return result


@app.get("/api/health")
def health():
    return {"status": "ok", "db": os.path.exists(DB_PATH)}
