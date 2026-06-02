"""Central registry for all supported job scrapers."""

from typing import Dict, Set, Type

from scrapers.base import BaseScraper
from scrapers.coupang import CoupangScraper
from scrapers.jumpit import JumpitScraper
from scrapers.linkedin import LinkedInScraper
from scrapers.naver import NaverScraper
from scrapers.saramin import SaraminScraper
from scrapers.selenium_base import SeleniumBaseScraper
from scrapers.selenium_scrapers import (
    JobKoreaScraper,
    JobplanetScraper,
    KakaoScraper,
    RallitScraper,
    TossScraper,
)
from scrapers.wanted import WantedScraper


SCRAPER_CLASSES: tuple[Type[BaseScraper], ...] = (
    SaraminScraper,
    JobKoreaScraper,
    WantedScraper,
    JumpitScraper,
    JobplanetScraper,
    LinkedInScraper,
    RallitScraper,
    KakaoScraper,
    NaverScraper,
    TossScraper,
    CoupangScraper,
)

ALL_SCRAPERS: Dict[str, Type[BaseScraper]] = {
    scraper_cls.site_name: scraper_cls
    for scraper_cls in SCRAPER_CLASSES
}

BROWSER_SCRAPER_NAMES: Set[str] = {
    scraper_cls.site_name
    for scraper_cls in SCRAPER_CLASSES
    if issubclass(scraper_cls, SeleniumBaseScraper)
}

