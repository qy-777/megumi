# MEGUMI Lab · 社会模拟沙盒

[打开网页](https://qy-777.github.io/megumi/lab/) · [下载渡轮世界](dispatch.yaml)

## 先试一次改写

打开“最后一班渡轮”，选第二步，点“改这一步”，让调度员改为“通知停航”。看第三步的码头如何回应，再从“并排对照”看各席位究竟收到了什么。点“分享”可以复制这次实验的链接，或下载对照图和战报。

初始种子 14 是为展示传播失真、只知联络和未察觉而选的例子。换成 2 再试同一个改动，观察第二步码头收到了什么。示例只展示单条轨迹。切换到私有视角时只展示该席的记录，浏览器仍持有全局数据，适合教学和排查，不适合盲测。

## 三个入口，各管一件事

- **Lab** 让访客免安装探索机制。时间轴、信号网络、席位记录和分叉对照读取同一次推演。网页随附首局记录，重新计算使用浏览器工作线程中的 Pyodide 和仓库里的 Python 运行时。首次加载还会下载约 17 MB 运行文件。
- **Studio** 面向本地创作者，负责世界编写、交互游玩、调试和分发。需要私有资源、模型或本地代码时使用它。公开网页无需运行 Studio 服务。
- **[Benchmark](../studio/benchmark/README.md)** 独立批量评估。网页导出的计划从初始规则和种子出发，对照 scripted 与 random_legal，排除人工改写与临时席位设置。将计划与同名世界 YAML 放在仓库根目录，执行 `python -m studio.benchmark validate plan.json` 核对条件。

## 换一个世界

在实验设置中上传单文件纯数据 YAML。建议从上面的渡轮文件改起。网页限 128 KB、12 席、12 步，使用结构化动作，禁用外部钩子、对话解析和模型联网。自定义文件留在浏览器，分享链接仅支持内置世界。改过的种子和信道参数保存在分享链接与计划中，世界下载保留原文。战报包含全局信息，分享前请核对。

用一个动作族表达“发给谁 × 说什么”。下例摘自渡轮世界，接收者必须在发送者的有向出边上。

```yaml
blueprint:
  actions:
    tell:
      owners: [radio]
      targets: [pier, rescue, dock]
      cost: {time: 1}
      variants:
        - {id: stop, signal: 1}
        - {id: go, signal: 0}
```

编译器展开成六个已有格式的定向动作，例如 `tell_pier_stop`。目标过滤只改变动作的查找方式。最终组合仍由同一合法菜单和预算校验。每次分叉保留之前的干预，替换当前一步的一席并清除其后干预。保持种子和策略不变，后续根据新观测重新决策。每次计算均用战报重放验证物理指纹。

## 本地构建与验收

在仓库根目录，使用 Python 3.13 和已安装的 NumPy、PyYAML、Pydantic 2。首次构建需要联网下载固定版本的 Pyodide 和依赖，部署后由本站提供。

```sh
python lab/build.py
python lab/vendor.py
python -m http.server 8000 --bind 127.0.0.1 --directory dist
```

打开 [本地页面](http://127.0.0.1:8000/lab/)。另一个终端可运行 `python -m pytest -q tests/test_lab.py`。安装 Chrome 与 playwright-core 后执行 `node lab/check.cjs` 做端到端检查，也可追加已部署的页面 URL。检查会将测试用下载写入 dist/。GitHub Pages 由 [工作流](../.github/workflows/deploy.yml) 从干净检出构建。
