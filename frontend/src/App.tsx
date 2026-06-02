import { useState, useEffect, useCallback } from "react";
import { Sidebar } from "./components/Sidebar";
import { JobCard } from "./components/JobCard";
import type { Job } from "./components/JobCard";
import { StatsView } from "./components/StatsView";
import { Search, Loader2, Info, X, BarChart3, ListFilter, ChevronDown, RotateCcw } from "lucide-react";
interface FilterOptions {
  sources: string[];
  locations: string[];
  tech_stacks: string[];
  experiences: string[];
}

// 로컬: Vite proxy 경유 (/api → localhost:8000)
// 배포: VITE_API_BASE_URL 환경변수로 Render URL 직접 지정
const API_BASE = import.meta.env.VITE_API_BASE_URL
  ? `${import.meta.env.VITE_API_BASE_URL}/api`
  : "/api";

const EXAMPLES = [
  "정보보안 관련 최신 문제를 해결해보는 경험을 해보고 싶어",
  "클라우드 인프라를 직접 설계하고 운영해보고 싶어",
  "AI 모델을 실제 서비스에 배포하는 일을 하고 싶어",
  "신입으로 백엔드 개발을 시작하고 싶어",
  "모의해킹이나 취약점 분석 업무를 해보고 싶어",
];

function App() {
  // 탭 상태: "search" | "stats"
  const [activeTab, setActiveTab] = useState<"search" | "stats">("search");

  // 필터 옵션 메타데이터
  const [filterOptions, setFilterOptions] = useState<FilterOptions>({
    sources: [],
    locations: [],
    tech_stacks: [],
    experiences: [],
  });

  // 활성화된 필터 상태
  const [selectedSources, setSelectedSources] = useState<string[]>([]);
  const [selectedLocations, setSelectedLocations] = useState<string[]>([]);
  const [selectedExperience, setSelectedExperience] = useState<string>("전체");
  const [selectedTechs, setSelectedTechs] = useState<string[]>([]);
  const [internOnly, setInternOnly] = useState<boolean>(false);

  // 인기 공고 데이터 상태
  const [popularJobs, setPopularJobs] = useState<{ [key: string]: any[] }>({});

  // 활성화된 팝오버 상태: null | "sources" | "locations" | "experience" | "techs"
  const [activePopover, setActivePopover] = useState<"sources" | "locations" | "experience" | "techs" | null>(null);

  // 기술 스택 팝오버 내부 검색어 상태
  const [techSearchQuery, setTechSearchQuery] = useState<string>("");

  // 검색어 및 페이지네이션
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [appliedQuery, setAppliedQuery] = useState<string>("");
  const [page, setPage] = useState<number>(1);
  const [totalPages, setTotalPages] = useState<number>(1);
  const [limit] = useState<number>(9); // 3x3 레이아웃 용

  // 데이터 결과 상태
  const [jobs, setJobs] = useState<Job[]>([]);
  const [totalJobs, setTotalJobs] = useState<number>(0);
  const [stats, setStats] = useState<any>(null);
  const [expandedInfo, setExpandedInfo] = useState<any>(null);

  // 로딩 및 안내 상태
  const [loading, setLoading] = useState<boolean>(false);
  const [firstVisit, setFirstVisit] = useState<boolean>(() => {
    try {
      const visited = localStorage.getItem("securit_visited");
      return !visited;
    } catch (e) {
      return false;
    }
  });
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(false);

  const dismissGuide = () => {
    try {
      localStorage.setItem("securit_visited", "true");
    } catch (e) {
      console.error(e);
    }
    setFirstVisit(false);
  };

  // 2. 필터 옵션 초기 조회
  useEffect(() => {
    const fetchMetadata = async () => {
      try {
        const res = await fetch(`${API_BASE}/filters`);
        if (res.ok) {
          const data = await res.json();
          setFilterOptions(data);
        }
      } catch (err) {
        console.error("필터 메타데이터 조회 오류:", err);
      }
    };
    fetchMetadata();
  }, []);

  // 인기 공고 데이터 로드
  useEffect(() => {
    const fetchPopular = async () => {
      try {
        const res = await fetch(`${API_BASE}/jobs/popular`);
        if (res.ok) {
          const data = await res.json();
          setPopularJobs(data);
        }
      } catch (err) {
        console.error("인기 공고 조회 오류:", err);
      }
    };
    fetchPopular();
  }, []);

  // 3. 통계 데이터 조회 (통계 탭 진입 시점 또는 전체 갱신)
  const fetchStats = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/stats`);
      if (res.ok) {
        const data = await res.json();
        setStats(data);
      }
    } catch (err) {
      console.error("통계 데이터 조회 오류:", err);
    }
  }, []);

  useEffect(() => {
    if (activeTab === "stats") {
      fetchStats();
    }
  }, [activeTab, fetchStats]);

  // 4. 공고 데이터 조회 (AbortController 사용하여 깜빡임 방지 및 중복 요청 차단)
  useEffect(() => {
    const controller = new AbortController();
    
    const loadJobs = async () => {
      setLoading(true);
      try {
        const params = new URLSearchParams();
        if (appliedQuery.trim()) {
          params.append("query", appliedQuery.trim());
        }
        selectedSources.forEach(s => params.append("sources", s));
        selectedLocations.forEach(l => params.append("locations", l));
        params.append("experience", selectedExperience);
        selectedTechs.forEach(t => params.append("tech_stacks", t));
        params.append("intern_only", String(internOnly));
        params.append("page", String(page));
        params.append("limit", String(limit));

        const res = await fetch(`${API_BASE}/jobs?${params.toString()}`, {
          signal: controller.signal
        });
        
        if (res.ok) {
          const data = await res.json();
          setJobs(data.jobs);
          setTotalJobs(data.total);
          setTotalPages(data.total_pages);
          setExpandedInfo(data.expanded_info);
          setLoading(false);
        }
      } catch (err: any) {
        if (err.name !== "AbortError") {
          console.error("공고 조회 API 호출 에러:", err);
          setLoading(false);
        }
      }
    };

    loadJobs();

    return () => {
      controller.abort();
    };
  }, [appliedQuery, page, selectedSources, selectedLocations, selectedExperience, selectedTechs, internOnly, limit]);

  // 필터가 바뀌면 1페이지로 강제 리셋
  useEffect(() => {
    setPage(1);
  }, [selectedSources, selectedLocations, selectedExperience, selectedTechs, internOnly]);

  // 검색 트리거
  const handleSearchSubmit = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setAppliedQuery(searchQuery);
    setPage(1);
    dismissGuide();
  };

  // 예시 질문 클릭 핸들러 (입력창만 채우고 즉시 검색하지 않음)
  const handleExampleClick = (ex: string) => {
    setSearchQuery(ex);
  };

  // 인기 공고 클릭 시 검색 실행
  const handlePopularSearch = (keyword: string) => {
    setSearchQuery(keyword);
    setAppliedQuery(keyword);
    setPage(1);
    dismissGuide();
  };

  // 필터 리셋
  const handleResetFilters = () => {
    setSelectedSources([]);
    setSelectedLocations([]);
    setSelectedExperience("전체");
    setSelectedTechs([]);
    setInternOnly(false);
    setSearchQuery("");
    setAppliedQuery("");
    setPage(1);
  };

  return (
    <div className="app-container">
      {/* 글로벌 헤더 */}
      <header className="main-header glass-panel">
        <div className="header-inner">
          <div className="logo-section">
            <span className="logo-badge">🔐</span>
            <h1>SecurIT <span className="text-gradient">Portal</span></h1>
          </div>
          
          <nav className="tab-navigation">
            <button 
              className={`nav-tab-btn ${activeTab === "search" ? "active" : ""}`}
              onClick={() => setActiveTab("search")}
            >
              <Search size={16} />
              <span>검색 및 탐색</span>
            </button>
            <button 
              className={`nav-tab-btn ${activeTab === "stats" ? "active" : ""}`}
              onClick={() => setActiveTab("stats")}
            >
              <BarChart3 size={16} />
              <span>대시보드 통계</span>
            </button>
          </nav>
        </div>
      </header>

      {/* 대시보드 그리드 */}
      {activeTab === "search" ? (
        <div className={`dashboard-grid ${sidebarCollapsed ? "sidebar-collapsed" : ""}`}>
          {/* 실시간 인기 공고 사이드바 */}
          <Sidebar
            popularJobs={popularJobs}
            isCollapsed={sidebarCollapsed}
            onToggleCollapse={() => setSidebarCollapsed(!sidebarCollapsed)}
            onSearchKeyword={handlePopularSearch}
          />

          {/* 메인 검색 및 컨텐츠 영역 */}
          <main className="main-content">
            {/* 첫 방문자 안내 가이드 */}
            {firstVisit && (
              <div className="onboarding-guide glass-panel animate-fade-in">
                <div className="guide-header">
                  <div className="guide-title">
                    <Info size={18} className="text-indigo" />
                    <span>검색 이용 꿀팁 가이드</span>
                  </div>
                  <button className="guide-close-btn" onClick={dismissGuide}>
                    <X size={16} />
                  </button>
                </div>
                <p>
                  💡 <b>자연어 입력을 지원합니다!</b> "인턴으로 정보보안 경험을 쌓고 싶어", 
                  "AWS 클라우드 구축을 해보고 싶어"와 같이 구체적인 문맥을 입력하시면 인공지능이 검색 의도를 파악하여 관련성 높은 공고를 찾아 드립니다.
                </p>
                <div className="guide-examples-container">
                  <span className="guide-examples-label">👉 아래의 예시 질문을 클릭하여 검색창에 입력하고, 우측의 '검색' 버튼을 눌러보세요:</span>
                  <div className="guide-examples-chips">
                    {EXAMPLES.map((ex, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => handleExampleClick(ex)}
                        className="hint-chip"
                      >
                        {ex}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {/* 검색 폼 */}
            <form onSubmit={handleSearchSubmit} className="search-form-container glass-panel">
              <div className="search-input-wrapper">
                <Search className="search-icon" size={20} />
                <input
                  type="text"
                  placeholder="예: 클라우드 인프라를 설계하고 구축하는 일을 하고 싶어"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="search-field"
                />
                <button type="submit" className="search-submit-btn" disabled={loading}>
                  {loading ? "검색 중" : "검색"}
                </button>
              </div>
              <p className="search-helper-text">
                💡 디테일한 키워드(예: 근무 조건, 개발 분야, 기술 스택)를 문장으로 입력 시 검색 정확도가 높아집니다.
              </p>
            </form>

            {/* 수평형 필터 바 */}
            <div className="filter-bar-container glass-panel">
              {activePopover && (
                <div className="popover-backdrop" onClick={() => setActivePopover(null)} />
              )}
              <div className="filter-items-group">
                {/* 1. 출처 필터 */}
                <div className="filter-item-wrapper">
                  <button
                    type="button"
                    className={`filter-dropdown-btn ${selectedSources.length > 0 ? "active" : ""}`}
                    onClick={() => setActivePopover(activePopover === "sources" ? null : "sources")}
                  >
                    <span>출처: {selectedSources.length === 0 ? "전체" : `${selectedSources[0]}${selectedSources.length > 1 ? ` 외 ${selectedSources.length - 1}개` : ""}`}</span>
                    <ChevronDown size={14} className="dropdown-arrow" />
                  </button>
                  
                  {activePopover === "sources" && (
                    <div className="filter-dropdown-menu glass-panel popover-panel">
                      <div className="popover-header">
                        <h4>출처 필터 ({selectedSources.length})</h4>
                        {selectedSources.length > 0 && (
                          <button type="button" className="popover-clear-btn" onClick={() => setSelectedSources([])}>초기화</button>
                        )}
                      </div>
                      <div className="popover-search-list max-h-56">
                        {filterOptions.sources.map((src) => {
                          const checked = selectedSources.includes(src);
                          return (
                            <label key={src} className="popover-checkbox-label">
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={() => {
                                  if (checked) {
                                    setSelectedSources(selectedSources.filter((s) => s !== src));
                                  } else {
                                    setSelectedSources([...selectedSources, src]);
                                  }
                                }}
                              />
                              <span className="checkbox-custom"></span>
                              <span className="checkbox-text">{src}</span>
                            </label>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>

                {/* 2. 근무지 필터 */}
                <div className="filter-item-wrapper">
                  <button
                    type="button"
                    className={`filter-dropdown-btn ${selectedLocations.length > 0 ? "active" : ""}`}
                    onClick={() => setActivePopover(activePopover === "locations" ? null : "locations")}
                  >
                    <span>근무지: {selectedLocations.length === 0 ? "전체" : `${selectedLocations[0]}${selectedLocations.length > 1 ? ` 외 ${selectedLocations.length - 1}개` : ""}`}</span>
                    <ChevronDown size={14} className="dropdown-arrow" />
                  </button>
                  
                  {activePopover === "locations" && (
                    <div className="filter-dropdown-menu glass-panel popover-panel">
                      <div className="popover-header">
                        <h4>근무지 필터 ({selectedLocations.length})</h4>
                        {selectedLocations.length > 0 && (
                          <button type="button" className="popover-clear-btn" onClick={() => setSelectedLocations([])}>초기화</button>
                        )}
                      </div>
                      <div className="popover-search-list max-h-56">
                        {filterOptions.locations.map((loc) => {
                          const checked = selectedLocations.includes(loc);
                          return (
                            <label key={loc} className="popover-checkbox-label">
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={() => {
                                  if (checked) {
                                    setSelectedLocations(selectedLocations.filter((l) => l !== loc));
                                  } else {
                                    setSelectedLocations([...selectedLocations, loc]);
                                  }
                                }}
                              />
                              <span className="checkbox-custom"></span>
                              <span className="checkbox-text">{loc}</span>
                            </label>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>

                {/* 3. 경력 필터 */}
                <div className="filter-item-wrapper">
                  <button
                    type="button"
                    className={`filter-dropdown-btn ${selectedExperience !== "전체" ? "active" : ""}`}
                    onClick={() => setActivePopover(activePopover === "experience" ? null : "experience")}
                  >
                    <span>경력: {selectedExperience}</span>
                    <ChevronDown size={14} className="dropdown-arrow" />
                  </button>
                  
                  {activePopover === "experience" && (
                    <div className="filter-dropdown-menu glass-panel popover-panel">
                      <div className="popover-header">
                        <h4>경력 선택</h4>
                      </div>
                      <div className="popover-radio-list">
                        {filterOptions.experiences.map((exp) => (
                          <button
                            key={exp}
                            type="button"
                            className={`popover-radio-btn ${selectedExperience === exp ? "active" : ""}`}
                            onClick={() => {
                              setSelectedExperience(exp);
                              setActivePopover(null);
                            }}
                          >
                            {exp}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>

                {/* 4. 기술 스택 필터 */}
                <div className="filter-item-wrapper">
                  <button
                    type="button"
                    className={`filter-dropdown-btn ${selectedTechs.length > 0 ? "active" : ""}`}
                    onClick={() => {
                      setActivePopover(activePopover === "techs" ? null : "techs");
                      setTechSearchQuery("");
                    }}
                  >
                    <span>기술 스택: {selectedTechs.length === 0 ? "전체" : `${selectedTechs[0]}${selectedTechs.length > 1 ? ` 외 ${selectedTechs.length - 1}개` : ""}`}</span>
                    <ChevronDown size={14} className="dropdown-arrow" />
                  </button>
                  
                  {activePopover === "techs" && (
                    <div className="filter-dropdown-menu glass-panel popover-panel tech-popover">
                      <div className="popover-header">
                        <h4>기술 스택 필터 ({selectedTechs.length})</h4>
                        {selectedTechs.length > 0 && (
                          <button type="button" className="popover-clear-btn" onClick={() => setSelectedTechs([])}>초기화</button>
                        )}
                      </div>
                      <div className="popover-search-input-wrapper">
                        <input
                          type="text"
                          placeholder="기술명 검색..."
                          value={techSearchQuery}
                          onChange={(e) => setTechSearchQuery(e.target.value)}
                          className="popover-search-input"
                        />
                      </div>
                      <div className="popover-search-list max-h-48">
                        {filterOptions.tech_stacks
                          .filter(t => t.toLowerCase().includes(techSearchQuery.toLowerCase()))
                          .map((tech) => {
                            const checked = selectedTechs.includes(tech);
                            return (
                              <label key={tech} className="popover-checkbox-label">
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  onChange={() => {
                                    if (checked) {
                                      setSelectedTechs(selectedTechs.filter((t) => t !== tech));
                                    } else {
                                      setSelectedTechs([...selectedTechs, tech]);
                                    }
                                  }}
                                />
                                <span className="checkbox-custom"></span>
                                <span className="checkbox-text">{tech}</span>
                              </label>
                            );
                          })}
                      </div>
                    </div>
                  )}
                </div>

                {/* 5. 인턴십 토글 */}
                <button
                  type="button"
                  className={`filter-toggle-btn ${internOnly ? "active" : ""}`}
                  onClick={() => setInternOnly(!internOnly)}
                >
                  인턴 공고만 보기
                </button>
              </div>

              {/* 초기화 버튼 */}
              <button type="button" className="filter-reset-btn" onClick={handleResetFilters}>
                <RotateCcw size={14} />
                <span>필터 초기화</span>
              </button>
            </div>

            {/* 자연어 분석 디버깅 패널 */}
            {expandedInfo && (
              <div className="intent-analysis-panel glass-panel animate-fade-in">
                <div className="intent-header">
                  <span className="intent-badge">AI 분석</span>
                  <h4>검색 의도 분석: <span className="text-white">{expandedInfo.summary}</span></h4>
                </div>
                <p className="intent-query">
                  💡 확장 검색 쿼리: <code>{expandedInfo.search_query}</code>
                </p>
              </div>
            )}

            {/* 로딩 표시 */}
            {loading ? (
              <div className="loading-state-spinner">
                <Loader2 size={36} className="spinner-icon animate-spin" />
                <p>채용 정보를 검색하고 관련도를 계산하는 중입니다...</p>
              </div>
            ) : (
              <>
                {/* 상단 공고 개수 요약 */}
                <div className="jobs-count-summary">
                  <h3>
                    🔍 {appliedQuery ? `"${appliedQuery}" 검색 결과 ` : "전체 공고 목록 "}
                    <span className="count-number">{totalJobs}건</span>
                  </h3>
                  {appliedQuery && (
                    <button className="clear-search-btn" onClick={() => handleExampleClick("")}>
                      검색 초기화
                    </button>
                  )}
                </div>

                {/* 3x3 공고 카드 그리드 */}
                {jobs.length > 0 ? (
                  <div className="jobs-cards-grid">
                    {jobs.map((job) => (
                      <JobCard key={job.uid} job={job} />
                    ))}
                  </div>
                ) : (
                  <div className="no-results-panel glass-panel">
                    <ListFilter size={48} className="text-muted" />
                    <h4>일치하는 채용 공고가 없습니다.</h4>
                    <p>검색 키워드를 줄이거나 사이드바의 필터를 조절하여 다시 조회해보세요.</p>
                  </div>
                )}

                {/* 페이지네이션 */}
                {totalPages > 1 && (
                  <div className="pagination-wrapper">
                    <button
                      disabled={page === 1}
                      onClick={() => setPage(p => Math.max(p - 1, 1))}
                      className="page-nav-btn"
                    >
                      이전
                    </button>
                    <div className="pages-indicator">
                      {Array.from({ length: totalPages }, (_, i) => i + 1)
                        .filter(p => Math.abs(p - page) <= 2 || p === 1 || p === totalPages)
                        .map((p, idx, arr) => {
                          const showEllipsis = idx > 0 && p - arr[idx - 1] > 1;
                          return (
                            <div key={p} style={{ display: "flex", gap: "6px" }}>
                              {showEllipsis && <span className="page-ellipsis">...</span>}
                              <button
                                onClick={() => setPage(p)}
                                className={`page-number-btn ${page === p ? "active" : ""}`}
                              >
                                {p}
                              </button>
                            </div>
                          );
                        })}
                    </div>
                    <button
                      disabled={page === totalPages}
                      onClick={() => setPage(p => Math.min(p + 1, totalPages))}
                      className="page-nav-btn"
                    >
                      다음
                    </button>
                  </div>
                )}
              </>
            )}
          </main>
        </div>
      ) : (
        // 통계 탭
        <div className="stats-tab-content">
          <StatsView stats={stats} />
        </div>
      )}
    </div>
  );
}

export default App;
