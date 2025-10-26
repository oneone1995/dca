#!/bin/bash

# DCA 回测系统启动脚本

set -e

echo "================================================"
echo "   DCA 定投回测系统 - 启动脚本"
echo "================================================"
echo ""

# 检查 Docker 是否安装
if ! command -v docker &> /dev/null; then
    echo "❌ 错误: Docker 未安装"
    echo "请先安装 Docker: https://docs.docker.com/get-docker/"
    exit 1
fi

# 检查 Docker Compose 是否安装
if ! command -v docker-compose &> /dev/null; then
    echo "❌ 错误: Docker Compose 未安装"
    echo "请先安装 Docker Compose: https://docs.docker.com/compose/install/"
    exit 1
fi

echo "✅ Docker 和 Docker Compose 已安装"
echo ""

# 停止旧容器
echo "🔄 停止旧容器..."
docker-compose down 2>/dev/null || true

# 构建镜像
echo ""
echo "🏗️  构建 Docker 镜像..."
docker-compose build --no-cache

# 启动容器
echo ""
echo "🚀 启动容器..."
docker-compose up -d

# 等待服务启动
echo ""
echo "⏳ 等待服务启动..."
sleep 5

# 检查容器状态
if [ "$(docker ps -q -f name=dca-backtest)" ]; then
    echo ""
    echo "================================================"
    echo "✅ 服务启动成功！"
    echo "================================================"
    echo ""
    echo "📊 访问地址: http://localhost:35000"
    echo ""
    echo "🔍 查看日志: docker-compose logs -f dca-app"
    echo "📊 查看状态: docker-compose ps"
    echo "🛑 停止服务: docker-compose down"
    echo ""
    echo "================================================"
else
    echo ""
    echo "❌ 服务启动失败，请查看日志:"
    echo "docker-compose logs dca-app"
    exit 1
fi
