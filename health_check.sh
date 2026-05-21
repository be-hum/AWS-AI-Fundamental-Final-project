#!/bin/bash

# ==============================================
# Job Scraper Health Check
# EC2 재시작 후 서비스 상태 확인
# ==============================================

PASS=0
FAIL=0

check() {
    local label="$1"
    local result="$2"  # 0=pass, 1=fail
    local detail="$3"

    if [ "$result" -eq 0 ]; then
        echo "  [OK]   $label"
        PASS=$((PASS + 1))
    else
        echo "  [FAIL] $label"
        [ -n "$detail" ] && echo "         -> $detail"
        FAIL=$((FAIL + 1))
    fi
}

echo "=== Job Scraper Health Check ($(date '+%Y-%m-%d %H:%M:%S')) ==="
echo ""

# 1. Streamlit 서비스 상태
echo "[1] Systemd 서비스"
systemctl is-active --quiet streamlit
check "streamlit.service 실행 중" $? "sudo systemctl start streamlit"

systemctl is-enabled --quiet streamlit
check "streamlit.service 자동시작 활성화" $? "sudo systemctl enable streamlit"

# 2. 포트 8501 리스닝 확인
echo ""
echo "[2] 네트워크"
ss -tlnp 2>/dev/null | grep -q ':8501' || netstat -tlnp 2>/dev/null | grep -q ':8501'
check "포트 8501 리스닝" $? "Streamlit이 아직 기동 중이거나 실패했을 수 있음"

# HTTP 응답 확인 (로컬)
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" --max-time 5 http://localhost:8501 2>/dev/null)
[ "$HTTP_CODE" = "200" ]
check "HTTP 200 응답 (localhost:8501)" $? "응답코드: $HTTP_CODE"

# 3. 파일/디렉토리 확인
echo ""
echo "[3] 파일 시스템"
[ -f "/home/ec2-user/Job-Scraper/.env" ]
check ".env 파일 존재" $? "cp .env.example .env 후 API 키 입력 필요"

[ -d "/home/ec2-user/Job-Scraper/output" ]
check "output/ 디렉토리 존재" $? "mkdir -p /home/ec2-user/Job-Scraper/output"

[ -d "/home/ec2-user/logs" ]
check "logs/ 디렉토리 존재" $? "mkdir -p /home/ec2-user/logs"

[ -f "/home/ec2-user/Job-Scraper/venv/bin/python" ]
check "가상환경(venv) 존재" $? "python3 -m venv /home/ec2-user/Job-Scraper/venv"

# 4. Chrome 설치 확인 (Selenium용)
echo ""
echo "[4] Chrome"
command -v google-chrome &>/dev/null || command -v google-chrome-stable &>/dev/null
check "Google Chrome 설치됨" $? "bash setup.sh 재실행 또는 수동 설치 필요"

# 5. Cron 등록 확인
echo ""
echo "[5] Cron"
crontab -l 2>/dev/null | grep -q "Job-Scraper/main.py"
check "크롤러 cron 등록됨" $? "bash setup_cron.sh 실행 필요"

# 6. DB 파일 확인
echo ""
echo "[6] 데이터베이스"
DB_PATH="/home/ec2-user/Job-Scraper/output/job_database.db"
if [ -f "$DB_PATH" ]; then
    DB_SIZE=$(du -sh "$DB_PATH" 2>/dev/null | cut -f1)
    check "SQLite DB 파일 존재 (크기: $DB_SIZE)" 0
else
    check "SQLite DB 파일 존재" 1 "크롤러 최초 실행 후 생성됨 (정상)"
fi

# 결과 요약
echo ""
echo "============================================"
echo "결과: ${PASS}개 통과 / $((PASS + FAIL))개 항목"
if [ "$FAIL" -eq 0 ]; then
    echo "상태: 정상"
else
    echo "상태: ${FAIL}개 항목 확인 필요"
fi
echo "============================================"

# 서비스 로그 (실패 시 최근 10줄)
if [ "$FAIL" -gt 0 ]; then
    echo ""
    echo "--- Streamlit 서비스 최근 로그 ---"
    sudo journalctl -u streamlit -n 10 --no-pager 2>/dev/null || true
fi
