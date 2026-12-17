# UI 接口 v1

在仓库根目录以 `PYTHONPATH=studio .venv/bin/python -m api` 运行（Studio 模块位于 `studio/` 下），本地端点为 `http://127.0.0.1:8765/api/v1/minimal_toy`。浏览器开发时将同源的 `/api` 代理到该服务。GitHub Pages 仅托管静态论文页。内置服务器只用于本机测试，正式应用可在自己的后端调用 `api.engine.describe()` 和 `api.engine.run(request, device="cpu")`，或挂载 WSGI 入口。

## 浏览器示例

```js
const url = "/api/v1/minimal_toy";
const spec = await (await fetch(url)).json();
const cases = [{budget: 0}, {budget: 1, visibility: 0.8}];
async function run(mode, options = {}) {
  const res = await fetch(url, {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({mode, cases, ...options})
  });
  const result = await res.json();
  if (!res.ok) throw Error(result.error);
  return result;
}
const preview = await run("preview");
const solved = await run("solve", {method: "cfr+", iterations: 500});
const replay = await run("evaluate", {policy: solved.policy});
```

GET 给出字段类型、范围、默认值、信息集、动作顺序与各人的效用维度。POST 接受 1 至 256 组参数，按输入顺序返回结果。默认模式为 preview。请求体上限 1 MiB。

| 模式 | 输入 | 结果 |
|---|---|---|
| preview | cases | 合法动作掩码、合法动作上的均匀策略与多维效用 |
| evaluate | cases、policy | 固定策略的多维期望效用 |
| solve | cases，可选 method、iterations、weights | 平均策略、多维效用、各方偏离增益、最大增益、可利用度与收敛标志 |

`legal` 与 `policy` 依次按案例、信息集、动作排列。非法动作概率必须为零。每个信息集的概率和为一。`utilities` 按案例、参与者、维度排列。`weights` 按参与者、维度排列。默认采用场景声明的计分权重。求解轮数为 1 至 10000，方法可选 cfr+ 或 dcfr。请先查看逐案例的 `converged`，再解释策略。错误请求返回 HTTP 400 和 JSON 字段 error。

界面只消费 JSON。树结构、机会分支和张量均留在服务端。新增场景时需在服务端定义其规则和接口元数据。当前仅暴露最小场景，客户端不能上传执行代码或指定后端设备。

## Studio 引擎扩展端点（`studio/server`）

桌面端 FastAPI 另提供引擎语义端点，供自定义 Mod 的钩子与反事实使用（详见 [`MOD_TEMPLATE_GUIDE.md`](MOD_TEMPLATE_GUIDE.md)）：

| 方法 / 路径 | 说明 |
|---|---|
| `POST /api/simulate` | 固定策略沙箱；带 `engine` 声明的 Mod 额外返回 `engine` 段（不可变引擎摘要，向后兼容） |
| `POST /api/lint` | 世界体检；`contract_check=true` 时执行引擎守卫，违规定位到 `模块.函数@槽位:t[N]` |
| `POST /api/engine/counterfactual` | 从 `from_step` 起按 `interventions`（do 算子）重放，返回逐人后悔 Δs 与分叉步；无 engine 声明且无干预时返回 422 |
| `GET /api/worlds/ui?template=<id>` | 返回声明式外观（theme/labels/hidden/hud）、自定义 UI 脚本与诊断，服务端不执行脚本 |
| `POST /api/worlds/reload` | 热重载后重扫所有 Mod 的引擎契约与 UI 资源 |

自定义 UI 脚本只在浏览器内 `try/catch` 隔离执行；语法或运行时错误会给出清晰诊断并一键切回默认 `Play` 界面，核心仿真与存档不受影响。

## 产品化端点（沙箱 / 战报 / 遥测 / UI 协议）

`MEGUMI_SANDBOX_MODE=1` 启动服务后：禁止执行 `hooks.py` 与任何 `module:attr`（仅白名单内置默认函数），并对 `max_turns=12`、`max_episodes=64`、`max_solver_iters=200` 与 `request_timeout_s=8` 施加硬上限；越界返回结构化 `400`（超限）或 `403`（外部代码）`detail`，而不是静默降级。`GET /api/health` 回传 `sandbox` 与 `limits`。

| 方法 / 路径 | 说明 |
|---|---|
| `POST /api/replay/export` | 真实跑一局，导出 `ReplayBundle`（world_id、配置哈希、master_seed、干预列表、玩家动作序列）+ `fingerprint` + 上帝视角 `telemetry` |
| `POST /api/replay/import` | 导入 `bundle`，按坐标 CRN 复现整局历史，回传同构 `fingerprint` / `review` / `telemetry` |
| `POST /api/replay/counterfactual` | `at_step` 分叉 + `actions` / `interventions` 覆盖，返回 `TimelineDiff`（ΔU_i、Δs_i、首次分叉回合、观测差异点） |
| `GET /api/ui/schema` | 声明式 UI 协议字典：布局预设、主题键、动作标签、必填字段与 `expected_example` |
| `POST /api/lint` | 增加 `format="llm_fix"` 与 `ui_protocol`；修复包含 `file` / `field_path` / `error_code` / `violated_invariant` / `expected_example` |

遥测为纯只读后处理：`extract_misreading_chains` 给出 `真值 -> out -> base -> in -> 接收者观测` 与 `accurate` / `distorted` / `content_missing(⊥)` / `unobserved(∅)` / `relayed` 标注；`extract_effort_ledger` 按 `action_tags` 汇总资源消耗占比与「内耗占比」。
