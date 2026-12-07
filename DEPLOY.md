# collab-docs 部署指南（Docker 单机版）

> 适用：把本项目（Vue3 + FastAPI + MySQL）部署到一台 Linux 服务器。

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
- **文档在线查看**：查看端统一优先用 PDF 内嵌 `<iframe>` 原生预览（流式加载）；无 PDF 快照的 docx 回退 docx-preview 渲染。
- **文档在线编辑**：OnlyOffice（`onlyoffice` 服务）提供浏览器在线编辑。PDF 文档点「编辑」会先用 OnlyOffice 转换服务自动转为 docx 源，保存后回调后端自动转回 PDF 作为查看快照并生成新版本。

## 二、前置要求

| 项 | 要求 |
|----|------|
| 服务器 | Linux（Ubuntu 20.04+ / Debian / CentOS 7+），≥2C2G，≥20G 磁盘 |
| Docker | 20.10+ |
| Docker Compose | v2（`docker compose` 子命令） |
| 端口 | 开放 80（前端）、8888（OnlyOffice 编辑器，公网访问）、8000（后端，可关） |

## 三、快速部署（5 步）

```bash
# 1. 获取代码
git clone https://github.com/Chenxu-666/collab-docs.git
cd collab-docs

# 2. 准备环境变量（务必填写 JWT_SECRET；管理员账号默认 jingjing）
cp .env.example .env
vim .env          # 至少改 JWT_SECRET、CORS_ORIGINS、APP_BASE_URL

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

### 4.0 轻量应用服务器：先放行端口（新手最易踩坑）

腾讯云 / 阿里云「轻量应用服务器」默认带一层**防火墙 / 安全组**，即使 Docker 服务起来了、外网也访问不到，务必先在控制台放行端口：

- **80**：前端网页（**必须放行**）
- **8888**：OnlyOffice 在线编辑（启用编辑需放行）
- 可选：443（HTTPS）

入口：控制台 → 轻量应用服务器 → 你的实例 → 「防火墙」（腾讯云）/「安全组」（阿里云）→ 添加规则，放行 **TCP 80**（来源 0.0.0.0/0）。

> 验证：部署完成后，若服务器内 `curl http://127.0.0.1:80/` 正常、但本地浏览器打不开，99% 是这里没放行。

### 4.1 安装 Docker（如已安装可跳过）

Ubuntu / Debian：

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER   # 重新登录后生效，避免每次 sudo
newgrp docker
docker --version && docker compose version
```

> 说明：`get.docker.com` 会一并安装 Docker Compose v2 插件。国内服务器拉取 `mysql:8.0`、`python`、`node` 等镜像常会超时，建议配置镜像加速：

```bash
sudo mkdir -p /etc/docker
sudo tee /etc/docker/daemon.json > /dev/null <<'EOF'
{
  "registry-mirrors": [
    "https://docker.m.daocloud.io",
    "https://dockerproxy.com"
  ]
}
EOF
sudo systemctl daemon-reload
sudo systemctl restart docker
```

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
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` / `ADMIN_NAME` | 唯一管理员账号，默认 `jingjing / WENjing202623`，建议改强密码 | 建议 |
| `CORS_ORIGINS` | 允许的前端域名，多个用英文逗号分隔 | ✅ |
| `APP_BASE_URL` | 后端地址，启用 OnlyOffice 时填 `http://app:8000`（容器内网可达） | 建议 |
| `ONLYOFFICE_URL` | 浏览器访问 OnlyOffice 编辑器的公网地址，如 `http://IP:8888` | 启用编辑必填 |
| `ONLYOFFICE_SECRET` | OnlyOffice JWT 密钥，≥32 字符，须与 onlyoffice 服务 JWT_SECRET 一致 | 启用编辑必填 |
| `MYSQL_PASSWORD` | 数据库密码 | 建议 |

> **OnlyOffice 在线编辑三件事**（缺一不可）：
> 1. `ONLYOFFICE_URL` 填浏览器可访问的公网地址（`http://服务器IP:8888` 或域名）；
> 2. `APP_BASE_URL` 填 OnlyOffice 容器可达的后端地址（`http://app:8000`）；
> 3. `ONLYOFFICE_SECRET` 与 onlyoffice 服务的 `JWT_SECRET` 保持一致（≥32 字符）。
> 放行 8888 端口后，`docker compose up -d` 会一并启动 onlyoffice；首次启动需拉取约 1.6GB 镜像并初始化字体，需等待几分钟。

> ⚠️ **唯一管理员账号**：单管理员模式下，首次启动（空库）会自动创建 `ADMIN_USERNAME`（默认 `jingjing`）账号，用户端无需登录注册、只能只读浏览。若部署后登录不上，确认 `.env` 里 `ADMIN_PASSWORD` 未被改错。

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

浏览器访问 `http://服务器IP`，即可浏览公开内容（无需登录）；点右上角「管理入口」用管理员账号（默认 `jingjing / WENjing202623`）登录后维护。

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
- [ ] 管理员密码已从默认值改为强密码
- [ ] `CORS_ORIGINS` 只放正式域名，不放 `*`
- [ ] 已启用 HTTPS
- [ ] `.env` 已被 git 忽略，不会提交到仓库

## 七、数据备份

```bash
# 备份数据库（导出 SQL）
docker compose exec mysql sh -c 'mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" collab_docs' > backup_$(date +%F).sql

# 备份上传文件（pdf/图片，存于 file_data 卷）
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
| 种子数据 | 自动创建演示内容（文档/图片/避坑/标签） | 仅创建唯一管理员，不注入演示内容 |
| `ENV` | dev | prod |
