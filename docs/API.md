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
