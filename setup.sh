#!/bin/bash
set -e

echo "=== Job Scraper EC2 Setup (Amazon Linux 2023) ==="

# 1. 시스템 패키지 업데이트
echo "[1/6] 시스템 패키지 업데이트..."
sudo dnf update -y

# 2. 기본 패키지 설치
echo "[2/6] 기본 패키지 설치..."
sudo dnf install -y \
    python3 \
    python3-pip \
    git \
    curl \
    wget \
    unzip \
    ca-certificates

# 3. Chrome 설치 (Selenium 크롤러용)
echo "[3/6] Google Chrome 설치..."
sudo dnf install -y \
    libX11 \
    libXcomposite \
    libXcursor \
    libXdamage \
    libXext \
    libXi \
    libXtst \
    cups-libs \
    libXScrnSaver \
    libXrandr \
    alsa-lib \
    atk \
    gtk3 \
    nss \
    at-spi2-atk \
    pango \
    xorg-x11-fonts-100dpi \
    xorg-x11-fonts-75dpi \
    xorg-x11-utils \
    xorg-x11-fonts-cyrillic \
    xorg-x11-fonts-Type1 \
    xorg-x11-fonts-misc 2>/dev/null || true

wget -q -O /tmp/google-chrome.rpm https://dl.google.com/linux/direct/google-chrome-stable_current_x86_64.rpm
sudo dnf install -y /tmp/google-chrome.rpm || sudo rpm -ivh --nodeps /tmp/google-chrome.rpm
rm -f /tmp/google-chrome.rpm

# Chrome 버전 확인
google-chrome --version || google-chrome-stable --version

# 4. 프로젝트 클론
echo "[4/6] 프로젝트 클론..."
cd /home/ec2-user
if [ -d "Job-Scraper" ]; then
    echo "  이미 존재함 -> git pull"
    cd Job-Scraper && git pull
else
    git clone https://github.com/be-hmn/Job-Scraper.git
    cd Job-Scraper
fi

# 5. 가상환경 생성 및 의존성 설치
echo "[5/6] Python 가상환경 및 패키지 설치..."
python3 -m venv venv
source venv/bin/activate

pip install --upgrade pip

# Streamlit 및 대시보드 의존성
pip install -r requirements.txt

# 크롤러 의존성 (Selenium, curl_cffi 등)
pip install -r requirements-scraper.txt

deactivate

# 6. 디렉토리 생성
echo "[6/6] 필요 디렉토리 생성..."
mkdir -p /home/ec2-user/Job-Scraper/output
mkdir -p /home/ec2-user/logs

# .env 파일 확인
if [ ! -f "/home/ec2-user/Job-Scraper/.env" ]; then
    echo ""
    echo "  [주의] .env 파일이 없습니다."
    echo "  .env.example을 복사하고 API 키를 입력하세요:"
    echo "    cp /home/ec2-user/Job-Scraper/.env.example /home/ec2-user/Job-Scraper/.env"
    echo "    nano /home/ec2-user/Job-Scraper/.env"
fi

echo ""
echo "=== Setup 완료 ==="
echo "다음 단계:"
echo "  1. .env 파일 설정: cp .env.example .env && nano .env"
echo "  2. Streamlit 서비스 등록: sudo cp ~/streamlit.service /etc/systemd/system/"
echo "  3. 서비스 시작: sudo systemctl enable --now streamlit"
echo "  4. cron 등록: bash ~/setup_cron.sh"
