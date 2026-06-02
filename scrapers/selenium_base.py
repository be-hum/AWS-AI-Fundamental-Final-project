"""
Playwright 기반 스크래퍼 공통 베이스

Playwright (구 Puppeteer 포트):
  - Chromium 제어로 Selenium보다 40% 빠름
  - 자동 Chrome 다운로드 (headless-shell)
  - 봇 탐지 우회 (미미하지만 충분)

딜레이: random.uniform(3, 7) 초 — 인간다운 체류 시간 부여
"""

import os
import random
import time
import logging
import asyncio
import importlib.util
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.async_api import Page

from scrapers.base import BaseScraper

logger = logging.getLogger(__name__)

# 요청 간 대기 범위 (초)
_DELAY_MIN = 3.0
_DELAY_MAX = 7.0

_IS_CI = os.getenv("CI") == "true" or os.getenv("GITHUB_ACTIONS") == "true"


def _find_chrome() -> str:
    """
    Backward-compatible browser availability probe used by test_scrapers.py.
    Playwright manages Chromium itself, so this returns a marker when the
    package is installed instead of requiring a system Chrome binary.
    """
    if importlib.util.find_spec("playwright") is not None:
        return "playwright"
    return ""


class PlaywrightContext:
    """Selenium과 동일한 인터페이스를 제공하는 Playwright 래퍼"""

    def __init__(self, page: "Page"):
        self.page = page

    async def open(self, url: str):
        """URL 열기"""
        await self.page.goto(url, wait_until="load", timeout=30000)

    async def wait_for_element(self, selector: str, timeout: int = 20):
        """셀렉터 대기"""
        await self.page.wait_for_selector(selector, timeout=timeout * 1000)

    def get_page_source(self) -> str:
        """현재 페이지 HTML 반환"""
        return asyncio.run(self.page.content())

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.page.close()


class SeleniumBaseScraper(BaseScraper):
    """
    Playwright UC Mode 에뮬레이션을 사용하는 스크래퍼 베이스.

    기능:
    - Chromium 자동 관리
    - 인간다운 딜레이 적용
    - 헤드리스/CI 환경 자동 감지
    """

    @asynccontextmanager
    async def _get_playwright_context(self):
        """
        Playwright 브라우저 컨텍스트 반환 (async).
        with self._get_playwright_context() as context: 형태로 사용.
        """
        args = ["--no-sandbox", "--disable-gpu", "--window-size=1920,1080"]

        if _IS_CI:
            args.extend(["--disable-dev-shm-usage", "--disable-setuid-sandbox"])
            logger.info("[Playwright] CI 환경 감지: headless 옵션 적용")

        from playwright.async_api import async_playwright

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=args,
                timeout=30000,
            )
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                viewport={"width": 1920, "height": 1080},
            )
            page = await context.new_page()
            yield page
            await context.close()
            await browser.close()

    def _get_sb_context(self):
        """
        동기 래퍼: Selenium 코드와의 호환성 유지
        (내부적으로 asyncio 사용)
        """
        class SyncPlaywrightContext:
            def __init__(self, scraper):
                self.scraper = scraper
                self.page = None
                self.browser = None
                self.context = None
                self.playwright = None
                self.playwright_manager = None
                self.loop = None

            async def _init(self):
                from playwright.async_api import async_playwright
                self.playwright_manager = async_playwright()
                self.playwright = await self.playwright_manager.__aenter__()

                args = ["--no-sandbox", "--disable-gpu", "--window-size=1920,1080"]
                if _IS_CI:
                    args.extend(["--disable-dev-shm-usage", "--disable-setuid-sandbox"])

                self.browser = await self.playwright.chromium.launch(
                    headless=True,
                    args=args,
                    timeout=30000,
                )
                self.context = await self.browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    viewport={"width": 1920, "height": 1080},
                )
                self.page = await self.context.new_page()

            def open(self, url: str):
                self.loop.run_until_complete(
                    self.page.goto(url, wait_until="load", timeout=30000)
                )

            def wait_for_element(self, selector: str, timeout: int = 20):
                self.loop.run_until_complete(
                    self.page.wait_for_selector(selector, timeout=timeout * 1000)
                )

            def get_page_source(self) -> str:
                return self.loop.run_until_complete(self.page.content())

            def __enter__(self):
                self.loop = asyncio.new_event_loop()
                asyncio.set_event_loop(self.loop)
                self.loop.run_until_complete(self._init())
                return self

            def __exit__(self, exc_type, exc_val, exc_tb):
                try:
                    self.loop.run_until_complete(self._cleanup())
                finally:
                    self.loop.close()
                    asyncio.set_event_loop(None)

            async def _cleanup(self):
                if self.page:
                    await self.page.close()
                if self.context:
                    await self.context.close()
                if self.browser:
                    await self.browser.close()
                if self.playwright_manager:
                    await self.playwright_manager.__aexit__(None, None, None)

        return SyncPlaywrightContext(self)

    def _wait_and_get(
        self,
        sb,
        url: str,
        wait_selector: str,
        timeout: int = 20,
    ) -> bool:
        """
        URL 로드 후 특정 CSS 셀렉터가 나타날 때까지 대기.
        인간다운 딜레이(3~7초) 포함.
        """
        try:
            sb.open(url)
            time.sleep(random.uniform(_DELAY_MIN, _DELAY_MAX))
            sb.wait_for_element(wait_selector, timeout=timeout)
            return True
        except Exception as e:
            logger.warning("[%s] 페이지 로드 실패: %s | %s", self.site_name, e, url)
            return False
