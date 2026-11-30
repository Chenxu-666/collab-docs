# collab-docs 部署指南（Docker 单机版）

> 适用：把本项目（Vue3 + FastAPI + MySQL + 可选 OnlyOffice）部署到一台 Linux 服务器。

## 一、架构总览

```
浏览器
   │  80/443
   ▼
┌─────────────┐   /api/*    ┌──────────────┐      ┌─────────────┐
│  web (Nginx) │ ─────────► │  app (FastAPI)│ ───► │  mysql:3306 │
│  静态 dist   │            │   :8000       │      └─────────────┘
└─────────────┘             └──────────────┘
                                  │ 可选
                                  ▼
                           ┌──────────────────┐
                           │ onlyoffice :8888 │ 协同编辑引擎
                           └──────────────────┘
```

- **web**：Nginx 托管前端构建产物 `dist`，并把 `/api/*` 反向代理到 `app:8000`（同源访问，前端无需跨域配置）。
- **app**：FastAPI 后端，健康检查 `GET /api/health`，业务路由 `/api/v1/*`。
- **mysql**：数据库，数据持久化在 `mysql_data` 卷。
- **onlyoffice**：可选，未配置时前端自动降级为「预览 + 下载」。默认不随 `docker compose up -d` 启动（镜像超 4GB、吃内存，不适合轻量服务器），需要时用 `docker compose --profile onlyoffice up -d` 单独拉起。

## 二、前置要求

| 项 | 要求 |
|----|------|
| 服务器 | Linux（Ubuntu 20.04+ / Debian / CentOS 7+），≥2C2G，≥20G 磁盘 |
| Docker | 20.10+ |
| Docker Compose | v2（`docker compose` 子命令） |
| 端口 | 开放 80（前端）、8000（后端，可关）、8888（OnlyOffice，可选） |

## 三、快速部署（5 步）

```bash
# 1. 获取代码
git clone https://github.com/Chenxu-666/collab-docs.git
cd collab-docs

# 2. 准备环境变量（务必填写 JWT_SECRET 与初始管理员密码）
cp .env.example .env
vim .env          # 至少改 JWT_SECRET、INITIAL_SUPER_ADMIN_PASSWORD、CORS_ORIGINS、APP_BASE_URL

# 3. 构建并启动
docker compose up -d --build

# 4. 查看状态与日志
docker compose ps
docker compose logs -f app

# 5. 验证
curl http://127.0.0.1:8000/api/health   # 期望 {"status":"ok","database":"up",...}
# 浏览器打开 http://服务器IP  即可看到前端，用初始超管登录
```

## 四、详细步骤

### 4.1 安装 Docker（如已安装可跳过）

Ubuntu / Debian：

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER   # 重新登录后生效，避免每次 sudo
newgrp docker
docker --version && docker compose version
```

> 说明：`get.docker.com` 会一并安装 Docker Compose v2 插件。国内服务器若拉取慢，可配置镜像加速（编辑 `/etc/docker/daemon.json` 后 `systemctl restart docker`）。

### 4.2 获取代码

两种方式任选：

```bash
# 方式 A：服务器直接 git clone（推荐）
git clone https://github.com/Chenxu-666/collab-docs.git
cd collab-docs

# 方式 B：本地上传（用 Xshell/Xftp 或 scp）
# 本地把整个项目打包上传到服务器后解压即可
```

### 4.3 配置环境变量

```bash
cp .env.example .env
```

`.env` 中需要重点修改的项：

| 变量 | 说明 | 必填 |
|------|------|------|
| `JWT_SECRET` | 长度 ≥32 字符随机串，`openssl rand -base64 48` 生成 | ✅ |
| `INITIAL_SUPER_ADMIN_USERNAME` / `PASSWORD` / `NAME` | 首次启动（空库）创建的超管，密码 ≥12 位 | ✅（首次） |
| `CORS_ORIGINS` | 允许的前端域名，多个用英文逗号分隔 | ✅ |
| `APP_BASE_URL` | 后端对外地址（`http://IP` 或域名） | 建议 |
| `MYSQL_PASSWORD` | 数据库密码 | 建议 |
| `ONLYOFFICE_URL` | 启用协同编辑时填 `http://IP:8888` | 可选 |

> ⚠️ **首次启动前必须填好初始管理员**。生产环境（`ENV=prod`）空库**不会**创建 README 里的演示账号 `001/002`，那只是本地开发（SQLite + `ENV=dev`）的种子数据。若首次启动时未提供管理员，后端会打印告警且不建账号，届时需要补填后重启一次。

### 4.4 构建与启动

```bash
docker compose up -d --build
```

- 首次构建需要几分钟（前端 `npm ci` 安装依赖 + 构建，后端 `pip install`）。
- 启动顺序：mysql → app → web，`depends_on` 已保证；若 app 因 mysql 尚未就绪而失败，`restart: unless-stopped` 会自动重试。

### 4.5 验证

```bash
# 后端健康检查
curl http://127.0.0.1:8000/api/health

# 前端是否可达（应返回 index.html）
curl -I http://127.0.0.1:80/

# 通过前端反代访问后端 API（同源）
curl http://127.0.0.1:80/api/health
```

浏览器访问 `http://服务器IP`，用初始超管登录；首次登录会被要求修改密码。

## 五、配置域名 + HTTPS（推荐）

用 Caddy 一行搞定自动 HTTPS：

```bash
# 先把 web 的 80 端口改掉，避免与 Caddy 冲突（可选）
# docker compose 里 web 的 ports 改为 "127.0.0.1:8080:80"

# 安装 Caddy 后编写 Caddyfile
# Caddyfile：
# your-domain.com {
#     reverse_proxy 127.0.0.1:8080
# }

# 启动后 Caddy 自动申请并续期 Let's Encrypt 证书
```

配置域名后，记得同步更新 `.env` 里的 `CORS_ORIGINS` 和 `APP_BASE_URL`，再 `docker compose up -d` 重启。

## 六、生产安全检查清单

- [ ] `JWT_SECRET` 已换成 ≥32 字符随机串，且不等于示例值
- [ ] `MYSQL_PASSWORD` 已修改，且 mysql 的 3306 端口未对外暴露
- [ ] 初始超管密码 ≥12 位，登录后立即改密
- [ ] `CORS_ORIGINS` 只放正式域名，不放 `*`
- [ ] 已启用 HTTPS
- [ ] `.env` 已被 git 忽略，不会提交到仓库

## 七、数据备份

```bash
# 备份数据库（导出 SQL）
docker compose exec mysql sh -c 'mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" collab_docs' > backup_$(date +%F).sql

# 备份上传文件（docx/pdf/图片，存于 file_data 卷）
docker run --rm -v collab-docs_file_data:/data -v $(pwd)/backup:/backup alpine tar czf /backup/files_$(date +%F).tar.gz -C /data .
```

建议配合 `crontab` 每日备份，并异地保存。

## 八、更新部署

```bash
cd collab-docs
git pull
docker compose up -d --build   # 前后端代码/依赖变更时重新构建
```

## 九、常见问题排查

| 现象 | 排查 |
|------|------|
| 前端打开白屏 / 404 | `docker compose logs web`，确认 dist 已构建；SPA 路由需 Nginx `try_files`（已内置） |
| 登录报 500 / 数据库错误 | `docker compose logs app`；确认 mysql 已就绪（`docker compose ps`） |
| 健康检查 503 database down | mysql 未起或连接串错误，看 `docker compose logs mysql` |
| 上传文件失败 | 确认 `file_data` 卷挂载正常、磁盘空间充足 |
| 前端 `npm run build` 类型报错 | 服务器 node 版本与锁文件不一致；可临时改 Dockerfile 用 `npx vite build` 跳过 typecheck |
| 想直接访问后端调试 | 已映射 `8000:8000`，可 `curl http://IP:8000/api/health`（生产可注释掉该端口） |

## 十、与本地开发的区别

| | 本地开发 | 服务器部署 |
|--|---------|-----------|
| 数据库 | SQLite（`collab_docs.db`） | MySQL（docker 容器） |
| 后端启动 | `python run.py` | uvicorn（容器内） |
| 前端启动 | `npm run dev`（5173，Vite 代理 /api） | Nginx 托管 dist + 反代 /api |
| 种子数据 | 自动创建 `001/002` 演示账号 | 仅按 `.env` 创建初始超管 |
| `ENV` | dev | prod |
