# MEGUMI

[玩生活剧场 · 给朋友出一道题](https://qy-777.github.io/megumi/lab/) · [雾港夜航](https://qy-777.github.io/megumi/lab/#night/23-43-73) · [玩法与本地构建](lab/README.md)

[模拟沙盒与机制验真](docs/SIMULATION_LAB.md) · [无头评测与配对实验](studio/benchmark/README.md)

**Modeling Encounters as Games Under Multilayer Interference** · 多层干扰下的相遇博弈

**Author: Sun Wu** · [ORCID: 0009-0001-3304-3088](https://orcid.org/0009-0001-3304-3088) · [Zenodo DOI](https://doi.org/10.5281/zenodo.25300726) [![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25300726.svg)](https://doi.org/10.5281/zenodo.25300726) · [源码](https://github.com/qy-777/megumi)

本页分流两类人，两条线共用同一套形式化底座；调用边界见 [ARCHITECTURE.md](docs/ARCHITECTURE.md)。

## 左门 · 玩桌面端 / 做 Mod

不需要读论文，也不需要 GPU。Windows 运行 `studio/start_desktop.cmd`，或：

```sh
python studio/desktop/app.py --check   # 只验服务健康与静态资源，不弹窗
```

| 入口 | 内容 |
| --- | --- |
| [创作与自检](docs/MOD_AUTHORING.md) | 单文件、压缩包、加载和断点接管，运行 `python -m studio smoke <路径>` |
| [无头实验](studio/benchmark/README.md) | 参数扫描、角色轮换、跨局实验和独立归档核验 |
| [前端说明](studio/web/README.md) | 两层 UI：体验 (Play) / 调参 (Tune) 与 Mod 库 |
| [AI 生成 Mod 提示词包](docs/LLM_MOD_PROMPT.md) | 复制给任意 LLM 即可生成合法剧本 + 专属界面：引擎规则、字段表、黄金模板与自愈修复包 |
| [Mod 开发指南](docs/MOD_DEV_GUIDE.md) | 零源码依赖：Hello Mod、字段字典、阶段栅栏钩子契约、5 种 Effect 与体检排错表 |
| [自定义界面与包格式](docs/MOD_TEMPLATE_GUIDE.md) | 可选游戏 UI、`.megumi` 包格式与补充钩子示例 |
| [Mod 投稿约定](docs/CONTRIBUTING_TEMPLATES.md) | `.megumi` 包格式与社区投稿路径 |
| [官方剧本](studio/templates/saekano_shuraba/scenario.yaml) | 内置默认世界 `saekano_shuraba` |
| [桌面化报告](docs/STUDIO_DESKTOP_REPORT.md) · [打包报告](docs/STUDIO_PACKAGING_REPORT.md) | 验收门禁、启动命令与跨平台发布 |

## 右门 · 读规范 / 跑科研计算

| 入口 | 内容 |
| --- | --- |
| [Zenodo v4 记录](https://zenodo.org/records/25300726) · [English spec PDF (v4)](https://zenodo.org/api/records/25300726/files/MEGUMI_formal_spec_en.pdf/content) | 形式化转移语义、识别边界与验证不变量；中文规范见仓库 `paper/MEGUMI_formal_spec_zh.pdf` |
| [复现指南](docs/REPRODUCE.md) · [一致性抽检](docs/REPRODUCTION_AUDIT.md) | 编译与全量复现命令、抽检结果 |
| [引擎规范](docs/ENGINE.md) · [实验方法](docs/EXPERIMENT_TEMPLATE.md) · [Market 场景](docs/MARKET.md) | 形式化语义、Walsh 正交设计与 OOS 漂移探针 |
| [P1 精简对比](results/market_n8_t16_p1/FULL_COMPARISON.md) · [审计清单](results/megumi_n8_t8/audit_manifest.json) | 封存数据与 SHA-256 校验入口 |
| [文档索引](docs/README.md) · [接口说明](docs/API.md) | 全部文档的导航与 Studio JSON API |

复现命令（Windows 用 `.venv\Scripts\python.exe`，Linux/macOS 用 `.venv/bin/python`）；新输出写入 `reruns/`，`results/` 保持封存只读：

```sh
.venv/bin/python -m pytest -q
.venv/bin/python -m experiments.run_megumi_n8_t8 --device cuda   # A–F 全量复现
```

## 仓库地图

目录职责、调用方向与红线以 [ARCHITECTURE.md](docs/ARCHITECTURE.md) 为准。`core/`、`solvers/`、`scenarios/`、`experiments/`、`results/`、`reruns/`、`scripts/` 保持原路径以保住 SHA-256 校验。

```
megumi/
├── README.md · LICENSE · CITATION.cff   # 根目录仅此三个入口文件
├── paper/          # 规范层：MEGUMI_formal_spec{,_zh,_en}.{tex,pdf}
├── studio/         # 软件层：engine/ runtime/ schemas/ benchmark/ desktop/ server/ web/ packaging/ templates/
├── docs/           # 文档层：架构、复现、接口、学术博客与验收报告
├── core/ solvers/ scenarios/ experiments/   # 冻结科研层（SHA-256 保护）
├── results/ reruns/ scripts/                # 封存数据、新输出与科研脚本
├── tests/          # tests/conftest.py 将 studio/ 加入 sys.path
├── index.html      # GitHub Pages 静态入口，指向 paper/ 规范 PDF
└── paper 编译      # cd paper && tectonic MEGUMI_formal_spec_{zh,en}.tex
```

## Citation and Attribution

MEGUMI was developed by Sun Wu as an independent research project. If the framework, its methodology, implementation, or findings contribute to your research, please cite:

> Wu, S. (2026). *MEGUMI: Modeling Encounters as Games Under Multilayer Interference*. Zenodo. https://doi.org/10.5281/zenodo.25300726

Source code is released under the [MIT License](LICENSE), and the preprint under CC BY 4.0; structured metadata is in [`CITATION.cff`](CITATION.cff). The fixed archive for this release is the Git tag `v2026.12.16`; earlier drafts and previous editions remain available in that tag and in the Git history.
