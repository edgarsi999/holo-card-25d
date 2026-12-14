@echo off
chcp 65001 >nul
echo ============================================
echo   holo-card-25d Windows Quickstart
echo ============================================
echo.
python --version >nul 2>&1 || (echo [ERROR] Python 3 not found. Please install Python 3.10+ first. & pause & exit /b 1)
ffmpeg -version >nul 2>&1 || (echo [ERROR] FFmpeg not found. Run: winget install Gyan.FFmpeg & pause & exit /b 1)

echo [1/3] Installing lightweight Python dependencies...
pip install -q -r requirements.txt

echo [2/3] Generating original 5-layer demo card...
python holo_card.py demo --out examples/demo_layers

echo [3/3] Rendering 1080p 60fps 2.5D holo card demo video...
python holo_card.py render --input examples/demo_layers --preset 1080p --out out/demo-card-1080p.mp4

echo.
echo [DONE] Video saved to: out\demo-card-1080p.mp4
echo Tip: Open web\index.html in any browser to play interactively or record directly!
pause
