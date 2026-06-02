import React from "react";
import { BarChart3, Database, Clock, Lightbulb } from "lucide-react";

interface StatsData {
  total: number;
  by_source: { [key: string]: number };
  by_source_raw: { [key: string]: number };
  by_location: { [key: string]: number };
  by_keyword: { [key: string]: number };
  deadline_soon: number;
  top_tech?: { [key: string]: number };
  exp_dist?: { [key: string]: number };
}

interface StatsViewProps {
  stats: StatsData | null;
}

export const StatsView: React.FC<StatsViewProps> = ({ stats }) => {
  if (!stats) {
    return (
      <div className="stats-loading glass-panel animate-fade-in">
        <p>통계 데이터를 불러오는 중입니다...</p>
      </div>
    );
  }

  // 최댓값 추출 (퍼센트 계산용)
  const maxSource = Math.max(...Object.values(stats.by_source), 1);
  const maxTech = stats.top_tech ? Math.max(...Object.values(stats.top_tech), 1) : 1;
  const maxLoc = Math.max(...Object.values(stats.by_location), 1);

  // 경력 맵 한국어 가독성 매핑
  const formatExpLabel = (val: string) => {
    const num = parseInt(val);
    if (isNaN(num)) return val;
    if (num === -1) return "경력 무관";
    if (num === 0) return "신입 / 인턴";
    return `${num}년차`;
  };

  return (
    <div className="stats-dashboard-container animate-fade-in">
      {/* 1. 요약 카드 행 */}
      <div className="stats-summary-grid">
        <div className="stat-summary-card glass-panel card-glow-indigo">
          <div className="summary-icon bg-indigo-glass">
            <Database size={24} className="text-indigo" />
          </div>
          <div className="summary-info">
            <h3>{stats.total.toLocaleString()}</h3>
            <p>수집된 전체 채용 공고</p>
          </div>
        </div>

        <div className="stat-summary-card glass-panel card-glow-rose">
          <div className="summary-icon bg-rose-glass">
            <Clock size={24} className="text-rose" />
          </div>
          <div className="summary-info">
            <h3>{stats.deadline_soon.toLocaleString()}</h3>
            <p>마감일 기재 공고</p>
          </div>
        </div>

        <div className="stat-summary-card glass-panel card-glow-amber">
          <div className="summary-icon bg-amber-glass">
            <Lightbulb size={24} className="text-amber" />
          </div>
          <div className="summary-info">
            <h3>{Object.keys(stats.by_source_raw).length}</h3>
            <p>활성 데이터 소스 채널</p>
          </div>
        </div>
      </div>

      {/* 2. 상세 지표 그리드 */}
      <div className="stats-details-grid">
        {/* 채용 출처 분포 */}
        <div className="detail-chart-card glass-panel">
          <div className="card-title">
            <BarChart3 size={18} className="text-purple" />
            <h3>채용 소스 채널 점유율</h3>
          </div>
          <div className="chart-bar-list">
            {Object.entries(stats.by_source).map(([source, count]) => {
              const pct = (count / stats.total) * 100;
              return (
                <div key={source} className="chart-bar-item">
                  <div className="bar-label-group">
                    <span className="bar-name">{source}</span>
                    <span className="bar-val">{count}건 ({pct.toFixed(1)}%)</span>
                  </div>
                  <div className="progress-track">
                    <div 
                      className="progress-fill fill-gradient-purple" 
                      style={{ width: `${(count / maxSource) * 100}%` }}
                    ></div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* 인기 기술 스택 상위 10개 */}
        {stats.top_tech && (
          <div className="detail-chart-card glass-panel">
            <div className="card-title">
              <BarChart3 size={18} className="text-indigo" />
              <h3>인기 요구 기술 스택 (Top 10)</h3>
            </div>
            <div className="chart-bar-list">
              {Object.entries(stats.top_tech).slice(0, 10).map(([tech, count]) => {
                const pct = (count / stats.total) * 100;
                return (
                  <div key={tech} className="chart-bar-item">
                    <div className="bar-label-group">
                      <span className="bar-name font-mono">{tech}</span>
                      <span className="bar-val">{count}건 ({pct.toFixed(1)}%)</span>
                    </div>
                    <div className="progress-track">
                      <div 
                        className="progress-fill fill-gradient-indigo" 
                        style={{ width: `${(count / maxTech) * 100}%` }}
                      ></div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* 근무지 분포 Top 5 */}
        <div className="detail-chart-card glass-panel">
          <div className="card-title">
            <BarChart3 size={18} className="text-emerald" />
            <h3>근무지역 선호도 (Top 5)</h3>
          </div>
          <div className="chart-bar-list">
            {Object.entries(stats.by_location).slice(0, 5).map(([loc, count]) => {
              const pct = (count / stats.total) * 100;
              return (
                <div key={loc} className="chart-bar-item">
                  <div className="bar-label-group">
                    <span className="bar-name">{loc}</span>
                    <span className="bar-val">{count}건 ({pct.toFixed(1)}%)</span>
                  </div>
                  <div className="progress-track">
                    <div 
                      className="progress-fill fill-gradient-emerald" 
                      style={{ width: `${(count / maxLoc) * 100}%` }}
                    ></div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* 경력요건 분포 */}
        {stats.exp_dist && (
          <div className="detail-chart-card glass-panel">
            <div className="card-title">
              <BarChart3 size={18} className="text-cyan" />
              <h3>수집된 연차 경력 분포</h3>
            </div>
            <div className="chart-bar-list">
              {Object.entries(stats.exp_dist)
                .sort((a, b) => parseInt(a[0]) - parseInt(b[0]))
                .map(([exp, count]) => {
                  const pct = (count / stats.total) * 100;
                  const label = formatExpLabel(exp);
                  return (
                    <div key={exp} className="chart-bar-item">
                      <div className="bar-label-group">
                        <span className="bar-name">{label}</span>
                        <span className="bar-val">{count}건 ({pct.toFixed(1)}%)</span>
                      </div>
                      <div className="progress-track">
                        <div 
                          className="progress-fill fill-gradient-cyan" 
                          style={{ width: `${pct}%` }}
                        ></div>
                      </div>
                    </div>
                  );
                })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
