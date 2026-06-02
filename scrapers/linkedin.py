"""
링크드인 코리아 스크래퍼
  - LinkedIn Jobs 비공개 API (guest endpoint)
  - IT/보안 관련 키워드로 한국 채용 공고 수집
"""

import logging
from typing import List, Dict

from bs4 import BeautifulSoup

from config import MAX_PAGES, is_it_job
from scrapers.base import BaseScraper

logger = logging.getLogger(__name__)

API_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"

SEARCH_QUERIES = {
    "정보보안 엔지니어": "information security engineer",
    "백엔드 개발자":     "backend developer",
    "DevOps 엔지니어":  "devops engineer",
    "클라우드 엔지니어": "cloud engineer",
    "보안관제":          "security operations",
    "AI 엔지니어":       "AI engineer",
    # 인턴십
    "개발 인턴":         "software engineer intern",
    "보안 인턴":         "security intern",
    "데이터 인턴":       "data engineer intern",
}

# 링크드인 직무 유형 필터
# f_JT=I: 인턴십, 없으면 전체
_INTERN_QUERIES = {"개발 인턴", "보안 인턴", "데이터 인턴"}


class LinkedInScraper(BaseScraper):
    """링크드인 코리아 채용 스크래퍼"""

    site_name = "링크드인"
    request_delay_min = 1.0
    request_delay_max = 2.5

    def scrape(self) -> List[Dict]:
        jobs: List[Dict] = []

        for label, query in SEARCH_QUERIES.items():
            for page in range(MAX_PAGES):
                params = {
                    "keywords": query,
                    "location": "South Korea",
                    "start":    page * 25,
                    "count":    25,
                    "f_TPR":    "r604800",  # 최근 1주일
                }
                # 인턴십 쿼리는 f_JT=I 필터 추가
                if label in _INTERN_QUERIES:
                    params["f_JT"] = "I"
                resp = self.get(API_URL, params=params, headers={
                    "Referer": "https://www.linkedin.com/jobs/search/",
                    "Accept": "application/json, text/html",
                    "X-Requested-With": "XMLHttpRequest",
                })
                if resp is None:
                    break

                soup = BeautifulSoup(resp.text, "lxml")
                items = soup.select("li")

                fetched = 0
                for item in items:
                    title_tag   = item.select_one("h3.base-search-card__title")
                    company_tag = item.select_one("h4.base-search-card__subtitle a")
                    loc_tag     = item.select_one("span.job-search-card__location")
                    deadline_tag = item.select_one("time")
                    link_tag    = item.select_one("a.base-card__full-link")

                    title   = title_tag.get_text(strip=True) if title_tag else ""
                    company = company_tag.get_text(strip=True) if company_tag else ""
                    loc     = loc_tag.get_text(strip=True) if loc_tag else ""
                    deadline = deadline_tag.get("datetime", "") if deadline_tag else ""
                    url     = link_tag["href"].split("?")[0] if link_tag and link_tag.has_attr("href") else ""

                    if title:
                        if not is_it_job(title):
                            continue
                        jobs.append(self._make_job(
                            title=title, company=company, location=loc,
                            experience="", deadline=deadline,
                            url=url, keyword=label,
                        ))
                        fetched += 1

                logger.info("[링크드인] '%s' 페이지 %d → %d건 누적", label, page + 1, len(jobs))

                if fetched < 25:
                    break

        return jobs
