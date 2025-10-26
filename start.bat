@echo off
REM DCA 回测系统启动脚本 (Windows)

echo ================================================
echo    DCA 定投回测系统 - 启动脚本
echo ================================================
echo.

REM 检查 Docker 是否运行
docker version >nul 2>&1
if %errorlevel% neq 0 (
    echo ❌ 错误: Docker 未运行
    echo 请先启动 Docker Desktop
    pause
    exit /b 1
)

REM 检查 Docker Compose 是否安装
docker-compose version >nul 2>&1
if %errorlevel% neq 0 (
    echo ❌ 错误: Docker Compose 未安装
    echo 请先安装 Docker Compose
    pause
    exit /b 1
)

echo ✅ Docker 和 Docker Compose 已就绪
echo.

REM 停止旧容器
echo 🔄 停止旧容器...
docker-compose down 2>nul

REM 构建镜像
echo.
echo 🏗️  构建 Docker 镜像...
docker-compose build --no-cache

REM 启动容器
echo.
echo 🚀 启动容器...
docker-compose up -d

REM 等待服务启动
echo.
echo ⏳ 等待服务启动...
timeout /t 5 /nobreak >nul

REM 检查容器状态
docker ps | findstr dca-backtest >nul
if %errorlevel% equ 0 (
    echo.
    echo ================================================
    echo ✅ 服务启动成功！
    echo ================================================
    echo.
    echo 📊 访问地址: http://localhost:35000
    echo.
    echo 🔍 查看日志: docker-compose logs -f dca-app
    echo 📊 查看状态: docker-compose ps
    echo 🛑 停止服务: docker-compose down
    echo.
    echo ================================================
    echo.
    echo 按任意键打开浏览器...
    pause >nul
    start http://localhost:35000
) else (
    echo.
    echo ❌ 服务启动失败，请查看日志:
    echo docker-compose logs dca-app
    pause
    exit /b 1
)
