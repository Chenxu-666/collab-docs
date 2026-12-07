# 装修共享网站（精简版 v3.0）

基于 Vue3 + FastAPI 的装修资料共享网站。文档、参考图片、避坑经验三类内容集中共享；**用户端无需登录、只读浏览，管理员单一账号维护**，响应式多端。

## 功能

- 🔑 单管理员：唯一账号维护（默认 `jingjing / WENjing202623`），用户端无需登录注册
- 👁 用户端只读：首页 / 文档 / 图片库 / 避坑清单，仅展示已发布内容
- 📄 文档管理：上传（Word/PDF）、**标签**（可复用）、改名、**替换**（生成新版本）、删除、发布/撤回、**在线查看**、**在线编辑（PDF/Word 均可）**、版本回滚、下载
- 🖼️ 图片库：相册分类 + **自定义标签**（标签可复用、上传时点击选择）、灯箱大图、批量上传（png/jpg/jpeg，单张 ≤20MB）
- ⚠️ 避坑项：阶段/分类/风险等级、置顶、关联图片与文档、逐条维护
- 🗑 回收站：软删除 + 恢复 + 彻底删除
- 📱 响应式：PC + 手机端（用户端 / 管理端双路由）

## 目录结构

```
collab-docs/
├─ backend/          FastAPI 后端（app/api/v1 分模块）
├─ frontend/         Vue3 前端（用户端 + /admin 管理端）
├─ docker-compose.yml
├─ DEPLOY.md         部署指南
└─ README.md
```

## 快速启动（本地开发）

### 1. 启动后端

```bash
cd backend
pip install -r requirements.txt
python run.py
# 后端运行于 http://localhost:8000，首次启动自动建表并写入种子数据
```

### 2. 启动前端

```bash
cd frontend
npm install
npm run dev
# 前端运行于 http://localhost:5173（已代理 /api 到 8000）
```

### 3. 登录

| 角色 | 账号 | 密码 |
|------|------|------|
| 管理员 | jingjing | WENjing202623 |

- 用户端（公开首页）无需登录，只能只读浏览已发布内容。
- 管理员点右上角「管理入口」登录后进入管理端维护。

## 用户端 / 管理端

- 用户端：`http://localhost:5173/`（公开只读，展示已发布内容）
- 管理端：`http://localhost:5173/admin`（管理员登录后进入，可上传/替换/删除/发布/撤回）

## 在线查看 / 在线编辑文档

- 支持 Word(.docx) 与 PDF 上传：查看端统一优先用 PDF 内嵌 `<iframe>` 原生预览（流式加载、秒开），docx 无 PDF 快照时回退 docx-preview 渲染。
- **在线编辑（PDF/Word 均可）**：管理端点「编辑」时，PDF 会先用 OnlyOffice 转换服务自动转为可编辑的 docx 源，再进入 OnlyOffice 在线编辑；保存后由回调自动转回 PDF 作为查看快照，并生成新版本（需在 `.env` 配置 `ONLYOFFICE_URL`）。
- 编辑与查看分离：docx 是「可编辑源」，PDF 是「只读成品」，游客/家人始终用 iframe 流畅看 PDF，管理员用 OnlyOffice 获得 Word 级编辑体验。

## Docker 全量部署

```bash
docker compose up -d --build
# 前端构建产物由 Nginx 托管，反向代理 /api 到 app:8000
```

详见 [DEPLOY.md](./DEPLOY.md)。

## 数据库

- 默认 SQLite（`backend/collab_docs.db`），零依赖可直接跑通
- 生产环境切换 MySQL：设置 `DATABASE_URL=mysql+pymysql://user:pass@host:3306/collab_docs`

## 技术栈

前端 Vite + Vue3 + TS + Pinia + Vue Router ｜ 后端 FastAPI + SQLAlchemy 2.0 + PyJWT ｜ 存储本地盘

> 本系统为产品设计落地实现，具体使用请结合公司合规与安全要求。
