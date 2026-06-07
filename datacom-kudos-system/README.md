# Datacom Kudos System

Datacom 内部员工门户 **Kudos（致谢）系统** — 基于 SRS V2.0 规范驱动开发（SDD）的 FastAPI 服务。

---

## 项目结构

```
datacom-kudos-system/
├── src/kudos/           # 正式 Python 包（pip 可安装）
│   ├── app.py           # FastAPI 路由与业务逻辑
│   ├── config.py        # 内存缓存与系统阈值
│   ├── schemas.py       # Pydantic V2.0 数据契约
│   ├── utils/           # 异步合规审核
│   └── __main__.py      # CLI 入口：python -m kudos
├── tests/               # pytest 回归测试
├── setup.ps1            # 一键安装（创建 venv + 依赖）
├── run.ps1              # 一键启动服务
└── pyproject.toml       # 项目元数据与依赖
```

---

## 快速开始（3 步）

### 1. 安装

在 **本目录** 打开 PowerShell：

```powershell
cd datacom-kudos-system
.\setup.ps1
```

### 2. 启动

```powershell
.\run.ps1
```

### 3. 访问

| 地址 | 说明 |
|------|------|
| http://127.0.0.1:8000/ | 自动跳转到 API 文档 |
| http://127.0.0.1:8000/docs | Swagger 交互文档 |
| http://127.0.0.1:8000/health | 健康检查 |

---

## 在 Cursor 中使用

1. 用 Cursor 打开上级目录 `datacom_accelerator`（或本目录）
2. 选择 Python 解释器：`datacom-kudos-system\.venv\Scripts\python.exe`
3. **F5** → `Kudos: Run API Server`
4. **Ctrl+Shift+B** → 运行 pytest

---

## API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/kudos` | 提交致谢（返回 PENDING 票据） |
| `GET` | `/api/kudos/feed` | 公开流（快照读 + is_visible 过滤） |
| `POST` | `/api/admin/kudos/{id}/hide` | 管理员软删除 + 审计日志 |

### 提交示例

```powershell
curl -X POST http://127.0.0.1:8000/api/kudos `
  -H "Content-Type: application/json" `
  -d '{"sender_id":"11111111-1111-4111-8111-111111111111","receiver_id":"22222222-2222-4222-8222-222222222222","message":"Thank you for your outstanding support on the release!"}'
```

---

## 运行测试

```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```

---

## 其他启动方式

```powershell
# 等价于 run.ps1
.\.venv\Scripts\python.exe -m kudos --reload

# 使用 uvicorn（包安装后任意目录均可）
.\.venv\Scripts\uvicorn.exe kudos.app:app --reload --host 127.0.0.1 --port 8000

# 使用 CLI 入口
.\.venv\Scripts\kudos-api.exe --reload
```

---

## 常见问题

| 问题 | 解决 |
|------|------|
| `No module named 'kudos'` | 先运行 `.\setup.ps1`（editable install） |
| 端口被占用 `[WinError 10013]` | 换端口：`python -m kudos --port 8080 --reload` |
| 访问 `/` 返回 404 | 已修复：根路径自动跳转 `/docs` |
| `uvicorn src.main:app` 报错 | **已废弃**，请用 `python -m kudos` |

---

## 文档

- [SRS V2.0 需求规范](./docs/SRS_V2.0.md)
- [架构隐患审计日志](./docs/DEBUG_LOG.md)

---

## 技术特性

- **O(1) 读路径过滤**：`deque(maxlen=50)` + 快照读
- **异步合规 FSM**：`PENDING → VERIFYING → APPROVED/REJECTED`
- **CPU 密集型卸载**：`asyncio.to_thread` 执行敏感词匹配
- **Pydantic v2 防御守卫**：拦截 Self-Kudos（sender == receiver）
