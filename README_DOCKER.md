# DCA 定投回测系统 - Docker 部署指南

## 📦 项目结构

```
dca/
├── dca.py                          # 主应用程序
├── templates/                      # HTML 模板
│   └── index.html
├── requirements.txt                # Python 依赖
├── Dockerfile                      # Docker 镜像构建文件
├── docker-compose.yml              # Docker Compose 配置
├── .dockerignore                   # Docker 忽略文件
└── README_DOCKER.md               # 本文档
```

## 🚀 快速开始

### 方法一：使用 Docker Compose（推荐）

1. **构建并启动容器**
   ```bash
   docker-compose up -d
   ```

2. **访问应用**

   打开浏览器访问：http://localhost:35000

3. **查看日志**
   ```bash
   docker-compose logs -f dca-app
   ```

4. **停止容器**
   ```bash
   docker-compose down
   ```

### 方法二：使用 Docker 命令

1. **构建镜像**
   ```bash
   docker build -t dca-backtest:latest .
   ```

2. **运行容器**
   ```bash
   docker run -d \
     --name dca-backtest \
     -p 35000:35000 \
     --restart unless-stopped \
     dca-backtest:latest
   ```

3. **访问应用**

   打开浏览器访问：http://localhost:35000

4. **停止容器**
   ```bash
   docker stop dca-backtest
   docker rm dca-backtest
   ```

## 🔧 配置说明

### 端口配置

默认端口：`35000`

修改端口（在 docker-compose.yml 中）：
```yaml
ports:
  - "8080:35000"  # 宿主机端口:容器端口
```

### 环境变量

在 docker-compose.yml 中可配置以下环境变量：

```yaml
environment:
  - FLASK_ENV=production     # 运行模式：development / production
  - TZ=Asia/Shanghai         # 时区设置
```

### 资源限制

在 docker-compose.yml 中调整资源配置：

```yaml
deploy:
  resources:
    limits:
      cpus: '2.0'           # CPU 限制
      memory: 2G            # 内存限制
    reservations:
      cpus: '0.5'           # CPU 保留
      memory: 512M          # 内存保留
```

## 🛠️ 常用命令

### 查看容器状态
```bash
docker-compose ps
```

### 查看实时日志
```bash
docker-compose logs -f dca-app
```

### 重启容器
```bash
docker-compose restart dca-app
```

### 进入容器
```bash
docker-compose exec dca-app bash
```

### 查看资源使用
```bash
docker stats dca-backtest
```

### 清理未使用的资源
```bash
# 清理停止的容器
docker container prune

# 清理未使用的镜像
docker image prune

# 清理所有未使用的资源
docker system prune -a
```

## 🔄 更新应用

### 方法一：使用 Docker Compose
```bash
# 停止并删除容器
docker-compose down

# 重新构建镜像
docker-compose build --no-cache

# 启动新容器
docker-compose up -d
```

### 方法二：使用 Docker 命令
```bash
# 停止并删除旧容器
docker stop dca-backtest
docker rm dca-backtest

# 删除旧镜像
docker rmi dca-backtest:latest

# 重新构建
docker build -t dca-backtest:latest .

# 运行新容器
docker run -d --name dca-backtest -p 35000:35000 dca-backtest:latest
```

## 🐛 故障排查

### 容器无法启动

1. **查看容器日志**
   ```bash
   docker-compose logs dca-app
   ```

2. **检查端口占用**
   ```bash
   # Linux/Mac
   lsof -i :35000

   # Windows
   netstat -ano | findstr :35000
   ```

3. **检查容器状态**
   ```bash
   docker-compose ps
   docker inspect dca-backtest
   ```

### 应用运行缓慢

1. **检查资源使用**
   ```bash
   docker stats dca-backtest
   ```

2. **增加资源限制**（编辑 docker-compose.yml）
   ```yaml
   deploy:
     resources:
       limits:
         cpus: '4.0'
         memory: 4G
   ```

3. **重启容器**
   ```bash
   docker-compose restart dca-app
   ```

### 股息数据下载失败

这通常是网络问题，可以：

1. **检查容器网络连接**
   ```bash
   docker-compose exec dca-app ping -c 4 finance.yahoo.com
   ```

2. **查看详细日志**
   ```bash
   docker-compose logs -f dca-app
   ```

3. **重启容器重试**
   ```bash
   docker-compose restart dca-app
   ```

## 📊 健康检查

应用内置了健康检查机制：

```yaml
healthcheck:
  test: ["CMD", "python", "-c", "import requests; requests.get('http://localhost:35000', timeout=5)"]
  interval: 30s        # 每 30 秒检查一次
  timeout: 10s         # 超时时间
  retries: 3           # 重试次数
  start_period: 40s    # 启动等待时间
```

查看健康状态：
```bash
docker inspect --format='{{.State.Health.Status}}' dca-backtest
```

## 🔐 生产环境部署

### 1. 使用 Gunicorn（推荐）

编辑 Dockerfile，取消注释最后一行：
```dockerfile
# 注释掉开发服务器
# CMD ["python", "dca.py"]

# 使用生产服务器
CMD ["gunicorn", "--bind", "0.0.0.0:35000", "--workers", "4", "--timeout", "300", "dca:app"]
```

### 2. 使用反向代理（Nginx）

创建 nginx.conf：
```nginx
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://dca-app:35000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_connect_timeout 300s;
        proxy_send_timeout 300s;
        proxy_read_timeout 300s;
    }
}
```

更新 docker-compose.yml：
```yaml
services:
  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
    volumes:
      - ./nginx.conf:/etc/nginx/conf.d/default.conf
    depends_on:
      - dca-app
    networks:
      - dca-network

  dca-app:
    # ... 现有配置
    expose:
      - "35000"
    # ports 改为 expose，不直接暴露端口
```

### 3. 启用 HTTPS（可选）

使用 Let's Encrypt 和 Certbot：
```bash
docker run -it --rm \
  -v /etc/letsencrypt:/etc/letsencrypt \
  certbot/certbot certonly --standalone \
  -d your-domain.com
```

## 🌐 网络配置

### 自定义网络

docker-compose.yml 已配置独立网络：
```yaml
networks:
  dca-network:
    driver: bridge
```

### 连接到现有网络
```yaml
networks:
  default:
    external:
      name: existing-network-name
```

## 💾 数据持久化

### 日志持久化

docker-compose.yml 已配置日志卷：
```yaml
volumes:
  - ./logs:/app/logs
```

### 缓存持久化（可选）
```yaml
volumes:
  - ./cache:/app/cache
  - ./data:/app/data
```

## 📈 性能优化

### 1. 多阶段构建（优化镜像大小）

当前 Dockerfile 已使用 `python:3.11-slim`，如需进一步优化：
```dockerfile
# 第一阶段：构建
FROM python:3.11-slim as builder
WORKDIR /app
COPY requirements.txt .
RUN pip install --user --no-cache-dir -r requirements.txt

# 第二阶段：运行
FROM python:3.11-slim
WORKDIR /app
COPY --from=builder /root/.local /root/.local
COPY dca.py .
COPY templates/ templates/
ENV PATH=/root/.local/bin:$PATH
CMD ["python", "dca.py"]
```

### 2. 构建缓存优化

使用 BuildKit：
```bash
DOCKER_BUILDKIT=1 docker build -t dca-backtest:latest .
```

### 3. Worker 数量调整

根据 CPU 核心数调整 Gunicorn worker 数量：
```
workers = (2 × CPU 核心数) + 1
```

例如 4 核 CPU：
```bash
CMD ["gunicorn", "--bind", "0.0.0.0:35000", "--workers", "9", "--timeout", "300", "dca:app"]
```

## 🔒 安全建议

1. **不以 root 运行**（已配置）
   ```dockerfile
   USER appuser
   ```

2. **最小化镜像**
   - 使用 slim 基础镜像
   - 清理 apt 缓存

3. **定期更新依赖**
   ```bash
   pip list --outdated
   pip install --upgrade -r requirements.txt
   ```

4. **扫描漏洞**
   ```bash
   docker scan dca-backtest:latest
   ```

## 📝 环境要求

- Docker: 20.10+
- Docker Compose: 2.0+
- 内存: 最低 512MB，推荐 2GB
- CPU: 最低 1 核，推荐 2 核

## 🆘 获取帮助

如遇到问题：

1. 查看日志：`docker-compose logs -f`
2. 检查容器状态：`docker-compose ps`
3. 查看资源使用：`docker stats`
4. 检查网络连接：`docker network inspect dca-network`

## 📚 相关文档

- [Docker 官方文档](https://docs.docker.com/)
- [Docker Compose 文档](https://docs.docker.com/compose/)
- [Flask 部署指南](https://flask.palletsprojects.com/en/latest/deploying/)
- [Gunicorn 文档](https://docs.gunicorn.org/)

---

**祝使用愉快！** 🎉
