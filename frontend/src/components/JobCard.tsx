import React from "react";
import { ExternalLink, MapPin, Briefcase } from "lucide-react";

export interface Job {
  uid: string;
  title: string;
  company: string;
  location: string;
  experience: string;
  deadline: string;
  url: string;
  source: string;
  tech_stack: string[];
  relevance: number | null;
}

interface JobCardProps {
  job: Job;
}

// 대표 기업 도메인 매핑 테이블
const BRAND_DOMAINS: { [key: string]: string } = {
  카카오: "kakao.com",
  kakao: "kakao.com",
  토스: "toss.im",
  toss: "toss.im",
  비바리퍼블리카: "toss.im",
  네이버: "naver.com",
  naver: "naver.com",
  쿠팡: "coupang.com",
  coupang: "coupang.com",
  라인: "linepluscorp.com",
  line: "linepluscorp.com",
  삼성: "samsung.com",
  samsung: "samsung.com",
  sk: "sk.com",
  sk텔레콤: "sktelecom.com",
  nc: "ncsoft.com",
  ncsoft: "ncsoft.com",
  엔씨소프트: "ncsoft.com",
  lg: "lg.com",
  lg전자: "lge.co.kr",
  안랩: "ahnlab.com",
  ahnlab: "ahnlab.com",
};

// 회사명을 해시하여 일관된 HSL 컬러를 생성하는 함수 (폴백 아바타용)
const getCompanyColor = (name: string): string => {
  let hash = 0;
  for (let i = 0; i < name.length; i++) {
    hash = name.charCodeAt(i) + ((hash << 5) - hash);
  }
  const h = Math.abs(hash) % 360;
  // 너무 밝거나 너무 어둡지 않게 채도 60%, 밝기 40% 설정
  return `hsl(${h}, 60%, 40%)`;
};

// 이니셜 추출 함수
const getCompanyInitials = (name: string): string => {
  const cleanName = name.replace(/\(주\)/g, "").trim();
  if (/^[a-zA-Z]/.test(cleanName)) {
    // 영문인 경우 첫 두 글자 대문자
    return cleanName.substring(0, 2).toUpperCase();
  }
  // 한글인 경우 첫 글자와 두번째 글자 자음/모음 그대로 표시
  return cleanName.substring(0, 2);
};

export const JobCard: React.FC<JobCardProps> = ({ job }) => {
  const { title, company, location, experience, deadline, url, source, tech_stack, relevance } = job;

  // 회사명 기준 매핑된 도메인 확인
  const cleanCompanyLower = company.replace(/\(주\)/g, "").trim().toLowerCase();
  let domain = "";
  for (const [key, val] of Object.entries(BRAND_DOMAINS)) {
    if (cleanCompanyLower.includes(key)) {
      domain = val;
      break;
    }
  }

  const logoUrl = domain ? `https://logo.clearbit.com/${domain}` : null;
  const fallbackBg = getCompanyColor(company);
  const initials = getCompanyInitials(company);

  // 유사도에 따른 추천 배지 포맷
  const renderRelevanceBadge = () => {
    if (relevance === null || relevance === undefined) return null;
    
    const formattedScore = relevance.toFixed(1);
    
    if (relevance >= 80) {
      return (
        <span className="badge-relevance high">
          🎯 매우 관련 있음 ({formattedScore}%)
        </span>
      );
    } else if (relevance >= 60) {
      return (
        <span className="badge-relevance medium">
          🎯 관련 있음 ({formattedScore}%)
        </span>
      );
    } else {
      return (
        <span className="badge-relevance low">
          🎯 참고용 ({formattedScore}%)
        </span>
      );
    }
  };

  // 마감일 포맷팅 헬퍼
  const getFormattedDeadline = (rawDeadline: string): { text: string; isUrgent: boolean; isRolling: boolean } => {
    if (!rawDeadline) return { text: "상시", isUrgent: false, isRolling: true };
    const dl = rawDeadline.trim();
    
    // 1. 상시 채용 판별
    if (dl.includes("상시") || dl.includes("채용시") || dl.includes("상시채용") || dl === "") {
      return { text: "상시", isUrgent: false, isRolling: true };
    }
    
    // 2. ~MM.DD 또는 MM/DD 추출
    let text = dl;
    const tildeMatch = dl.match(/~(\d{2})\.(\d{2})/);
    const slashMatch = dl.match(/(\d{2})\/(\d{2})/);
    const dashMatch = dl.match(/(\d{4})-(\d{2})-(\d{2})/);
    
    if (tildeMatch) {
      text = `~${tildeMatch[1]}.${tildeMatch[2]}`;
    } else if (slashMatch) {
      text = `~${slashMatch[1]}.${slashMatch[2]}`;
    } else if (dashMatch) {
      text = `~${dashMatch[2]}.${dashMatch[3]}`;
    }
    
    // 3. 임박 여부 판별 (오늘/내일 텍스트 포함 또는 날짜 차이 계산)
    const lowerDl = dl.toLowerCase();
    let isUrgent = lowerDl.includes("오늘") || lowerDl.includes("내일") || lowerDl.includes("임박");
    
    // 현재 날짜 2026-05-21 기준으로 임박한 일정(5월 21일~24일) 계산
    if (text.startsWith("~")) {
      const dateParts = text.substring(1).split(".");
      if (dateParts.length === 2) {
        const month = parseInt(dateParts[0], 10);
        const day = parseInt(dateParts[1], 10);
        if (month === 5 && day >= 21 && day <= 24) {
          isUrgent = true;
        }
      }
    }
    
    return { text, isUrgent, isRolling: false };
  };

  // 마감일 긴급성 판단 및 포맷
  const renderDeadlineBadge = () => {
    const { text, isUrgent, isRolling } = getFormattedDeadline(deadline);
    
    if (isUrgent) {
      return (
        <span className="badge-deadline urgent">
          🔥 마감 임박 ({text})
        </span>
      );
    } else if (isRolling) {
      return (
        <span className="badge-deadline rolling">
          📅 상시
        </span>
      );
    } else {
      return (
        <span className="badge-deadline normal">
          📅 {text}
        </span>
      );
    }
  };

  return (
    <div className="job-card-wrapper animate-fade-in">
      <div className="job-card-inner">
        {/* 상단: 회사 로고 & 정보 */}
        <div className="card-header">
          <div className="logo-container">
            {logoUrl ? (
              <img 
                src={logoUrl} 
                alt={`${company} logo`} 
                className="company-logo-img"
                onError={(e) => {
                  // 이미지 로드 실패 시 아바타 폴백 처리
                  (e.target as HTMLImageElement).style.display = 'none';
                  const sibling = (e.target as HTMLImageElement).nextElementSibling;
                  if (sibling) (sibling as HTMLDivElement).style.display = 'flex';
                }}
              />
            ) : null}
            <div 
              className="company-logo-fallback" 
              style={{ 
                backgroundColor: fallbackBg,
                display: logoUrl ? 'none' : 'flex' 
              }}
            >
              {initials}
            </div>
          </div>
          <div className="company-info">
            <h4 className="company-name">{company}</h4>
            <div className="source-label">{source}</div>
          </div>
        </div>

        {/* 중단: 공고 제목 */}
        <h3 className="job-title-text" title={title}>
          {title}
        </h3>

        {/* 메타 정보 */}
        <div className="job-metadata-list">
          <div className="metadata-item">
            <MapPin className="meta-icon" size={14} />
            <span>{location || "근무지 미기재"}</span>
          </div>
          <div className="metadata-item">
            <Briefcase className="meta-icon" size={14} />
            <span>{experience || "경력 무관"}</span>
          </div>
        </div>

        {/* 배지 그룹: 유사도 & 마감일 */}
        <div className="badges-group">
          {renderRelevanceBadge()}
          {renderDeadlineBadge()}
        </div>

        {/* 기술 스택 */}
        {tech_stack && tech_stack.length > 0 && (
          <div className="tech-stack-container">
            {tech_stack.slice(0, 4).map((tech, index) => (
              <span key={index} className="tech-tag">
                {tech}
              </span>
            ))}
            {tech_stack.length > 4 && (
              <span className="tech-tag-more">+{tech_stack.length - 4}</span>
            )}
          </div>
        )}

        {/* 하단: 액션 버튼 */}
        <div className="card-footer">
          <a href={url} target="_blank" rel="noopener noreferrer" className="view-link-btn">
            공고 보기
            <ExternalLink size={14} style={{ marginLeft: "6px" }} />
          </a>
        </div>
      </div>
    </div>
  );
};
