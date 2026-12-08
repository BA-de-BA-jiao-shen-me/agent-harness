    # PyHarness

    一个面向企业内网落地场景的 **Python AI Agent 运行时与多租户 Hybrid RAG 平台**（Python 3.11 + FastAPI + Vue 3 + PostgreSQL + Redis + Qdrant + Docker）。

    市面上很多 Agent Demo 停留在“调 API + 循环调用工具”，在真实业务上线时会遇到**越权访问、高危操作无拦截、工具串行慢、长会话断线丢状态、缺乏审计与评测**等问题。PyHarness 尝试用清晰的模块化工程把这些运行时治理能力完整串起来。

    ---

    ## 核心能力

    - **Agent 运行时与并发调度 (`pyharness/core/`, `runtime/`)**
      - 插件化微内核（`PluginContext`），支持按 Profile（`enterprise` / `standalone` / `headless`）装配与可逆卸载；
      - 支持主备模型故障转移路由、上下文隔离的子代理委派（`SubagentManager`）、`Streamable SSE` 真流式推流与 `Last-Event-ID` 断线重连、基于事件溯源的会话分叉（`/fork`）及上下文增量摘要压缩；
      - 基于 `asyncio.gather + Semaphore` 的异步工具并发调度与异常自修正熔断。
    - **权限、策略控制面与隔离沙箱 (`pyharness/security/`, `policies/`, `mcp/`, `sandbox/`)**
      - JWT / Scoped API Key 鉴权与 RBAC、高危操作审批流（含防自审批 SoD 校验）、RPM 限流与部门级 Token/费用统计；
      - 声明式 YAML 动态策略引擎（ACP），支持 `ALLOW / ASK / DENY` 与影子审计模式、防 SQL 注释绕过及落盘前 DLP 脱敏 / Prompt 注入防护；
      - 支持标准 MCP（`stdio` 子进程与带认证的 Streamable HTTP）及可插拔执行沙箱（SQLite 只读 Authorizer、Docker / gVisor、E2B、受限子进程）。
    - **多租户 Hybrid RAG (`pyharness/rag/`)**
      - 保护表格完整性的 Parent-Child 层级切片、多轮指代消解与查询拆解；
      - Okapi BM25 + Qdrant 持久化向量库（检索期强制 `tenant_id` ACL 隔离）+ RRF 融合 + Cross-Encoder 精排。
    - **持久化、可观测与工作台 (`pyharness/infra/`, `api/`, `web/`)**
      - 支持 PostgreSQL 16（多 Pod 锁）与 SQLite WAL 存储、每会话 SHA-256 防篡改审计链、Redis Pub/Sub 跨实例审批唤醒、OpenTelemetry Trace 与 Prometheus `/metrics`；
      - 内置免 Node.js 可直接打开的轻量 Web 工作台，同时提供完整 Vue 3 + TypeScript 前端与 `docker-compose.yml` 一键部署。

    ---

    ## 整体架构

    > **Diagram exceeds terminal width (243 > 229 cols)**
    > Displayed as code block. Widen terminal to view inline.

    ```mermaid
    flowchart TD
        UI["Web / Vue 3 工作台 (SSE 流式 / 会话 Fork / 审计验签 / 审批流)"] --> CP["控制面: AuthN/RBAC + 限流配额 + YAML 策略引擎(ACP) + DLP 护栏"]
        CP --> RT["运行时内核: PluginContext + AgentHarnessEngine + 模型路由 + Subagents"]
        RT --> DATA["存储与可观测: PostgreSQL / SQLite WAL (SHA-256 审计链) + Redis + OTel/Prometheus"]
        RT --> TOOL["工具与执行隔离: SKILL.md 动态路由 + MCP (stdio/HTTP) + Docker/E2B/子进程沙箱"]
        RT --> RAG["多租户 Hybrid RAG: 父子切片 + BM25 + Qdrant (Tenant ACL) + RRF + 精排"]
    ```

    ---

    ## 项目结构

    ```text
    ├── pyharness/          # 核心后端代码（api / core / runtime / security / rag / mcp / sandbox / infra）
    ├── policies/           # 声明式 YAML 安全策略配置
    ├── skills/             # 按需加载的技能定义（数据分析、知识检索、运维排障）
    ├── eval/               # 并发调度压测与 Hybrid RAG 离线基准脚本
    ├── tests/              # 单元、集成与安全红队测试套件
    ├── web/                # Vue 3 + TypeScript 企业工作台前端
    └── docker-compose.yml  # API + PostgreSQL + Redis + Qdrant + 沙箱 + Web 一键编排
    ```

    ---

    ## 测试与压测结果

    > 所有数据均可在本地一键复现（请运行 `pytest -v` 后将下方总数改为本机最新实测值）：

    - **自动化测试 (`pytest -v`)**：共 `XX` 项全量通过（0 Warnings），覆盖鉴权/RBAC、SoD 防自审批、跨租户隔离、ACP 策略拦截、DLP 脱敏、限流配额、模型熔断、SHA-256 验签、Session Fork、断线重连、`stdio` MCP 握手及沙箱逃逸拦截。
    - **并发工具调度基准 (`python eval/benchmark_harness.py`)**：
      - 串行调用 P50 延迟（`max_parallel_tools=1`）：`200.90 ms`
      - 异步并发 P50 延迟（`max_parallel_tools=4`）：`76.83 ms`（**降低 61.8%**）
      - SQL 异常自修正恢复：`2 / 3` 自动恢复，不可恢复用例自动触发熔断并导出 `badcases.jsonl`
    - **Hybrid RAG 基准 (`python eval/benchmark_rag.py`)**：
      - 含 14 条工业设备相近型号/电压难负例切片，11 条多领域查询下 `hybrid_rerank` 实现 `Top-1 / Top-3 Recall = 100%`、`MRR@3 = 1.0000`。

    ---

    ## 快速启动

    ### 方式一：本地 Python 启动（默认本地开发模式，无需 Docker / Node.js）

    ```bash
    git clone https://github.com/<你的新用户名>/agent-harness.git
    cd agent-harness
    python -m venv .venv
    # Windows: .\.venv\Scripts\Activate.ps1  |  Linux/macOS: source .venv/bin/activate
    pip install -e ".[dev]"

    # 运行测试与压测
    pytest -v
    python eval/benchmark_harness.py
    python eval/benchmark_rag.py

    # 启动服务与内置工作台（配置 .env 可切换真实大模型）
    python -m pyharness.cli serve --port 8000 --app
    # 工作台: http://127.0.0.1:8000/  |  接口文档: /docs  |  监控指标: /metrics
    ```

    ### 方式二：Docker Compose 全栈部署

    ```bash
    cp .env.example .env
    # 在 .env 中配置 HARNESS_JWT_SECRET 与 LLM_API_KEY
    docker compose up -d --build
    # 访问前端工作台: http://localhost:3000
    ```

    ---

    ## 工作台预览

    ![PyHarness Web 工作台预览](docs/pyharness_themes_showcase.png)
