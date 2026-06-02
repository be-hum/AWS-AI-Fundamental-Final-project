import React, { useState } from "react";
import { ChevronLeft, ChevronRight, TrendingUp, Search, Eye } from "lucide-react";

export interface PopularJob {
  uid: string;
  title: string;
  company: string;
  url: string;
  location: string;
  source: string;
  deadline: string;
  views: number;
  rank: number;
}

interface SidebarProps {
  popularJobs: { [key: string]: PopularJob[] };
  isCollapsed: boolean;
  onToggleCollapse: () => void;
  onSearchKeyword: (keyword: string) => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  popularJobs,
  isCollapsed,
  onToggleCollapse,
  onSearchKeyword,
}) => {
  const categories = [
    "보안 엔지니어",
    "모의해킹 / 취약점",
    "보안관제 / CERT",
    "컨설팅 / 개인정보",
  ];

  const [activeCategory, setActiveCategory] = useState<string>("보안 엔지니어");

  const currentJobs = popularJobs[activeCategory] || [];

  // 랭크 배지 색상 클래스 가져오기
  const getRankBadgeClass = (rank: number) => {
    if (rank === 1) return "rank-badge gold";
    if (rank === 2) return "rank-badge silver";
    if (rank === 3) return "rank-badge bronze";
    return "rank-badge default";
  };

  return (
    <aside className={`sidebar-container glass-panel ${isCollapsed ? "collapsed" : ""}`}>
      {/* 1. 축소된 상태 (Collapsed) */}
      {isCollapsed ? (
        <div className="collapsed-sidebar-inner">
          <button className="collapse-toggle-btn" onClick={onToggleCollapse} title="인기 공고 펼치기">
            <ChevronRight size={18} />
          </button>
          
          <div className="collapsed-trending-icon" title="실시간 인기 공고">
            <TrendingUp size={22} className="brand-icon" />
          </div>

          <div className="collapsed-rank-list">
            {currentJobs.map((job) => (
              <a
                key={job.uid}
                href={job.url}
                target="_blank"
                rel="noopener noreferrer"
                className={`collapsed-rank-badge-item ${getRankBadgeClass(job.rank)}`}
                title={`[${job.company}] ${job.title} (${job.views} views)`}
              >
                {job.rank}
              </a>
            ))}
          </div>
        </div>
      ) : (
        /* 2. 확장된 상태 (Expanded) */
        <div className="expanded-sidebar-inner">
          <div className="sidebar-header">
            <div className="title-area">
              <TrendingUp className="brand-icon" size={22} />
              <h2>실시간 인기 공고</h2>
            </div>
            <button className="collapse-toggle-btn" onClick={onToggleCollapse} title="사이드바 접기">
              <ChevronLeft size={16} />
            </button>
          </div>

          <hr className="sidebar-divider" />

          {/* 직무 카테고리 탭 (2x2 그리드) */}
          <div className="category-tabs-grid">
            {categories.map((cat) => (
              <button
                key={cat}
                className={`category-tab-btn ${activeCategory === cat ? "active" : ""}`}
                onClick={() => setActiveCategory(cat)}
              >
                {cat}
              </button>
            ))}
          </div>

          <hr className="sidebar-divider" />

          {/* 인기 공고 리스트 */}
          <div className="popular-jobs-list">
            {currentJobs.length > 0 ? (
              currentJobs.map((job) => (
                <div key={job.uid} className="popular-job-card">
                  <div className="popular-job-card-header">
                    <span className={getRankBadgeClass(job.rank)}>{job.rank}</span>
                    <span className="popular-job-company">{job.company}</span>
                    <button
                      className="popular-job-search-btn"
                      onClick={() => onSearchKeyword(job.company)}
                      title="이 기업으로 검색"
                    >
                      <Search size={12} />
                    </button>
                  </div>
                  
                  <a
                    href={job.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="popular-job-title"
                    title={job.title}
                  >
                    {job.title}
                  </a>

                  <div className="popular-job-footer">
                    <span className="popular-job-view">
                      <Eye size={12} style={{ marginRight: "3px" }} />
                      {job.views.toLocaleString()} views
                    </span>
                    {job.location && (
                      <span className="popular-job-location">{job.location}</span>
                    )}
                  </div>
                </div>
              ))
            ) : (
              <div className="popular-jobs-empty">인기 공고가 없습니다.</div>
            )}
          </div>
        </div>
      )}
    </aside>
  );
};
