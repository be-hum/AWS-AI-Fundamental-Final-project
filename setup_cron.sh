#!/bin/bash
set -e

echo "=== Cron 등록: 매일 새벽 2시 크롤러 실행 ==="

CRON_JOB="0 2 * * * /home/ec2-user/Job-Scraper/venv/bin/python /home/ec2-user/Job-Scraper/main.py >> /home/ec2-user/logs/scraper.log 2>&1"

# 기존 crontab에 중복 없이 추가
(crontab -l 2>/dev/null | grep -v "Job-Scraper/main.py"; echo "$CRON_JOB") | crontab -

echo "등록된 cron 목록:"
crontab -l

echo ""
echo "=== Cron 등록 완료 ==="
echo "로그 위치: /home/ec2-user/logs/scraper.log"
echo "즉시 테스트 실행:"
echo "  /home/ec2-user/Job-Scraper/venv/bin/python /home/ec2-user/Job-Scraper/main.py"
