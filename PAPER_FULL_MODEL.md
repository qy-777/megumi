# 对称固定策略多主体含噪交互理论（第 1～3 章极简对称定稿）

---

# 第 1 章：核心公理与边界（极简对称定稿）

## 公理 1（对称实体与自由拓扑）
系统由任意有限个对称交互实体集合 $\mathcal{I} = \{1, 2, \dots, N\}$ 构成，不预设主客体区分，亦不限制实体间的交互拓扑。每个实体 $i \in \mathcal{I}$ 独立拥有：
- 不可直接观测的真实隐状态 $s_i \in \mathcal{S}$；
- 外生有符号人噪 $\eta_i \in \mathbb{R}$（$\eta_i > 0$ 增噪，$\eta_i < 0$ 降噪）；
- 有限预算上限 $B_i > 0$（无量纲锚定，单次成功基准收益 $U_{\text{win}} = 100$）。

## 公理 2（含噪穿透信道）
任意实体 $i$ 向实体 $j$ 发起离散动作 $a \in \mathcal{A}_i$ 时，均经过统一物理信道产生离散观测信号 $\hat{a}$：
- 有效噪声标量：$\epsilon_{\text{eff}}(i \to j, a) = \text{clip}\big(\epsilon_{\text{base}} + \eta_i + \eta_j - \delta(a), \; \epsilon_{\min}, \; \epsilon_{\max}\big)$；
- 有效噪声矩阵：$M_{\text{eff}}(i \to j, a) = (1 - \epsilon_{\text{eff}})I + \epsilon_{\text{eff}}D$（$D$ 为非对称失真矩阵）；
- **穿透力与成本解耦**：每个离散动作 $a$ 独立携带客观成本 $C(a)$ 与穿透力 $\delta(a) \ge 0$。常规动作满足成本与穿透正相关，但允许定义“低成本、高穿透”的特定高技巧动作，并与实体自身的负人噪 $\eta_i < 0$ 共同刻画高情商/高能力个体。

## 公理 3（自由静态策略映射）
每个实体 $i$ 绑定一个给定的固定策略函数（其中零成本终止/静默动作天然包含于动作集 $\mathcal{A}_i$ 内，不作外部特判）：
$$\pi_i\big(\mathcal{H}_t^{(i)}, \; B_t^{(i)}, \; t\big) \longrightarrow \big(j, \; a_t^{(i)}\big) \in \mathcal{I} \times \mathcal{A}_i$$
- $\mathcal{H}_t^{(i)}$ 为实体 $i$ 截至第 $t$ 轮的完整局部交互与观测历史；
- 引擎默认维护的朴素贝叶斯后验信念 $P_t^{(i)}(s_j)$ 仅作为 $\mathcal{H}_t^{(i)}$ 的可选压缩统计量，不强制约束策略内部逻辑。

## 公理 4（统一评价目标与求解边界）
每个实体 $i$ 的策略表现由统一目标函数衡量：
$$\max_{\pi_i} \; \Big( P(\text{Success} \mid \boldsymbol{\pi}) \cdot U_{\text{win}} \;-\; \lambda_i \cdot \mathbb{E}\Big[\sum_{t} C(a_t^{(i)})\Big] \Big)$$
$$\text{s.t.} \quad \sum_{t} C(a_t^{(i)}) \le B_i, \quad P(\text{Ruin} \mid \boldsymbol{\pi}) \le \alpha_i$$
- **求解边界**：本理论仅研究给定固定策略组合 $\boldsymbol{\pi} = (\pi_1, \dots, \pi_N)$ 下的含噪动力学与收益相变，不求解动态策略演化或贝叶斯纳什均衡（PBE）。
- **特例剥离**：全局公开状态 $z_t$、跨组声誉溢出等机制均不属于核心公理，仅作为具体应用场景的可选扩展条件挂载。

---

# 第 2 章：对称定向信道算子与局部历史更新

## 2.1 定向信号生成分布与双边正交可比性
设离散观测信号空间为 $\mathcal{O} = \{0, 1, \dots, K_{\text{obs}}-1\}$（标准三桶构型为 `{0: 推进, 1: 模糊, 2: 拒绝}`）。每个实体 $i \in \mathcal{I}$ 拥有自身可用的离散动作集 $\mathcal{A}_i$（零成本终止动作属于 $\mathcal{A}_i$ 内部的基础元素；各动作的客观成本 $C(a)$ 与穿透力 $\delta(a)$ 彼此独立解耦配置）。当实体 $i \in \mathcal{I}$（真实隐状态为 $s_i \in \mathcal{S}$）向实体 $j \in \mathcal{I} \setminus \{i\}$ 执行非终止离散动作 $a \in \mathcal{A}_i$ 时：
1. 在实体 $i$ 自身账户中独立核销客观成本 $B_{t+1}^{(i)} = B_t^{(i)} - C(a)$；
2. 记无噪基准下隐状态 $s_i$ 在动作 $a$ 下的理想信号行向量为 $\mathbf{e}(s_i, a) \in \Delta(\mathcal{O})$，穿过公理 2 定义的有效噪声矩阵 $M_{\text{eff}}(i \to j, a)$ 后，接收方 $j$ 实际观测到离散信号 $\hat{a} \in \mathcal{O}$ 的定向似然概率为：
   $$L_{i \to j}(\hat{a} \mid s_i, a) = \big[ \mathbf{e}(s_i, a) \cdot M_{\text{eff}}(i \to j, a) \big]_{\hat{a}}$$
3. 该次交互事件 $e_t = (t, i \to j, a, C(a), \hat{a})$ 被同步追加至双方各自的局部历史序列 $\mathcal{H}_{t+1}^{(i)} = \mathcal{H}_t^{(i)} \cup \{e_t\}$ 与 $\mathcal{H}_{t+1}^{(j)} = \mathcal{H}_t^{(j)} \cup \{e_t\}$。

公理 1 与公理 2 对 $\epsilon_{\text{base}}$ 与 $\{\eta_i\}_{i \in \mathcal{I}}$ 的正交分离确保了严格的可控对比：固定 $\{\eta_i\}$ 调节 $\epsilon_{\text{base}}$ 刻画同一群实体迁移至不同噪声环境的系统相变；固定 $\epsilon_{\text{base}}$ 调节 $\eta_i$ 刻画同一环境下替换不同清晰度个体的边际效应。

## 2.2 可选辅助统计量：单步朴素贝叶斯信念更新
作为公理 3 中由局部历史 $\mathcal{H}_t^{(j)}$ 派生的默认可选辅助字段，当实体 $j$ 按独立先验跟踪 $s_i$ 时，接收到 $\hat{a}_{i \to j, t}$ 后的辅助边缘信念按如下离散分式递推（反向 $j \to i$ 完全对称）：
$$P_{t+1}^{(j)}\big(s_i \;\big|\; \hat{a}_{i \to j, t}\big) = \frac{P_t^{(j)}(s_i) \cdot L_{i \to j}\big(\hat{a}_{i \to j, t} \mid s_i, \, a_t^{(i)}\big)}{\sum_{s' \in \mathcal{S}} P_t^{(j)}(s') \cdot L_{i \to j}\big(\hat{a}_{i \to j, t} \mid s', \, a_t^{(i)}\big)}$$
自定义策略函数 $\pi_j(\mathcal{H}_t^{(j)}, B_t^{(j)}, t)$ 可自由读取或完全忽略该辅助字段，直接基于 $\mathcal{H}_t^{(j)}$ 执行序列回溯或自定义统计判决。

---

# 第 3 章：对称动力学三定理与退化推论

## 3.1 定理 1（$T = 1$）：单步对称静态双边互打矩阵退化
**定理 1**：在规划轮次 $T = 1$ 时，任意实体 $i \in \mathcal{I}$ 的策略输出 $(j_i, a_1^{(i)}) = \pi_i(\varnothing, B_i, 1)$ 仅由初始条件决定，事后生成的观测历史 $\mathcal{H}_2^{(i)}$ 与辅助信念更新不介入任何后续决策。给定任意候选固定策略池 $\Pi_1 \times \dots \times \Pi_N$，系统严格退化为静态收益张量映射；特别在 $N=2$ 双边对称情形下，直接张成双边固定策略互打矩阵 $\big(J_1(\pi_1, \pi_2), \; J_2(\pi_1, \pi_2)\big)$。$\square$

## 3.2 定理 2（$T > 1$）：固定策略组合下的多主体总线随机过程与单边退化推论
**定理 2**：在任意交互拓扑的实体集合 $\mathcal{I} = \{1, \dots, N\}$ 与有限周期 $T > 1$ 下，给定外生锁定的固定策略组合 $\boldsymbol{\pi} = (\pi_1, \dots, \pi_N)$ 及初始隐状态抽样 $\mathbf{s} \sim P_0(\mathbf{s})$，系统全局运行状态：
$$\mathbf{\Xi}_t = \Big( \mathcal{H}_t^{(1)}, \dots, \mathcal{H}_t^{(N)}, \; B_t^{(1)}, \dots, B_t^{(N)} \Big)$$
在每一步由确定性策略映射 $\pi_i$、独立预算核销与定向信道矩阵 $M_{\text{eff}}(i \to j, a)$ 独立抽样唯一驱动至 $\mathbf{\Xi}_{t+1}$，构成完全封闭、无需均衡不动点求解的有限步离散随机动力学系统；当各 $\pi_i$ 仅通过辅助信念 $P_t^{(i)}$ 与有限计数器读取历史时，$\{\mathbf{\Xi}_t\}_{t=1}^T$ 进一步坍缩为固定维度的耦合马尔可夫链。$\square$

### 推论 2.1（`DummyPassivePolicy` 绑定下的单边序贯筛选向下兼容）
在双边系统 $\mathcal{I} = \{1, 2\}$ 中，若令实体 $2$ 绑定无记忆被动响应策略 $\pi_2 \equiv \text{DummyPassivePolicy}$（每步输出 `STOP` 故零预算消耗，仅在实体 $1$ 向其发起动作时作为信道终端依 $s_2$ 与 $M_{\text{eff}}(1 \to 2, a)$ 产生观测回执 $\hat{a}_{1 \to 2, t}$），则实体 $2$ 的策略与预算自由度退化消去，系统严格向下兼容为实体 $1$ 对未知状态实体 $2$ 的经典单边序贯筛选（POMDP），其信道有效人噪精确等于双边人噪之和 $\eta_1 + \eta_2$。$\square$

## 3.3 定理 3（星型交互子图下的计算性质）：辅助信念的 $O(N)$ 线性解耦
**定理 3**：底层交互总线支持 $\mathcal{I}$ 上的任意有向图拓扑；作为一项计算复杂度性质，当固定策略组合 $\boldsymbol{\pi}$ 所触发的交互边构成以某实体 $1$ 为中心、其余外围实体 $\{2, \dots, N\}$ 彼此不直接通信的星型子图，且初始隐状态先验独立 $P_0(\mathbf{s}) = \prod_{i=1}^N P_0^{(i)}(s_i)$ 时，所有边 $(1 \leftrightarrow i)$ 上的双向辅助朴素贝叶斯信念对 $\big(P_t^{(1)}(s_i), P_t^{(i)}(s_1)\big)$ 在更新上严格相互正交解耦——单步交互仅刷新被激活边两端的局部信念，使全体辅助信念追踪复杂度从 $O(2^N)$ 严格降为线性级 **$O(N)$**。$\square$


---


# 底层统一数据结构规范（JSON Schema）与四大鲁棒性可证伪基准案例集

---

## 第一部分：模板驱动的双层底层数据结构（JSON Schema，$U_{\text{win}} = 100$ 无量纲锚定）

每个内置模板或用户自定义导出文件均严格遵循以下顶层结构：强制隔离前台轻度旋钮 **`exposed_knobs`**、后台博弈结构 **`template_structure`** 与双轨策略池 **`policy_pool`**。

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "CostNoiseScreeningScenarioTemplate",
  "type": "object",
  "required": ["id", "name", "subtitle", "objective_defaults", "exposed_knobs", "template_structure", "policy_pool"],
  "properties": {
    "id": { "type": "string" },
    "name": { "type": "string" },
    "subtitle": { "type": "string" },
    "objective_defaults": {
      "type": "object",
      "required": ["mode", "lambda", "alpha_ruin_limit", "secondary_metric"],
      "properties": {
        "mode": { "type": "string", "enum": ["ev", "win_rate", "safety"] },
        "lambda": { "type": "number", "minimum": 0, "description": "成本残值权重: 1.0=期望模式, 0.0=成功率模式" },
        "alpha_ruin_limit": { "type": "number", "minimum": 0, "maximum": 1, "description": "翻车率红线上界 alpha" },
        "secondary_metric": { "type": "string", "enum": ["ev", "win_rate"] }
      }
    },
    "exposed_knobs": {
      "type": "object",
      "required": ["knobs", "default_sweep_x", "default_sweep_y"],
      "properties": {
        "default_sweep_x": { "type": "string", "description": "默认1D/2D相图X轴绑定的 knob_key" },
        "default_sweep_y": { "type": "string", "description": "默认2D相图Y轴绑定的 knob_key" },
        "knobs": {
          "type": "array",
          "minItems": 3,
          "maxItems": 6,
          "items": {
            "type": "object",
            "required": ["key", "label", "bind_path", "min", "max", "step", "value"],
            "properties": {
              "key": { "type": "string" },
              "label": { "type": "string", "description": "前台中文直觉标签" },
              "unit": { "type": "string" },
              "bind_path": {
                "type": "string",
                "description": "绑定至 template_structure 的路径，如 'eps_base', 'budget_max', 'entities[0].prior_p0', 'entities[*].eta_human', 'actions.bold.cost', 'distortion_D_bias'"
              },
              "min": { "type": "number" },
              "max": { "type": "number" },
              "step": { "type": "number" },
              "value": { "type": "number" }
            }
          }
        }
      }
    },
    "template_structure": {
      "type": "object",
      "required": [
        "u_win_anchor",
        "horizon_T",
        "budget_max",
        "eps_base",
        "eps_bounds",
        "obs_buckets",
        "distortion_D",
        "entities",
        "actions",
        "utility_rules"
      ],
      "properties": {
        "u_win_anchor": { "type": "number", "const": 100 },
        "horizon_T": { "type": "integer", "minimum": 1 },
        "budget_max": { "type": "number", "minimum": 0, "description": "无量纲综合总预算 B_max (可选附带 multi_budgets 多维池)" },
        "multi_budgets": {
          "type": "object",
          "description": "多样化分类成本池上限与影子折算权重",
          "properties": {
            "enabled": { "type": "boolean" },
            "pools": {
              "type": "array",
              "items": {
                "type": "object",
                "required": ["key", "name", "limit", "shadow_weight"],
                "properties": {
                  "key": { "type": "string" },
                  "name": { "type": "string" },
                  "limit": { "type": "number" },
                  "shadow_weight": { "type": "number" }
                }
              }
            }
          }
        },
        "eps_base": { "type": "number", "minimum": 0, "maximum": 1 },
        "eps_bounds": {
          "type": "array",
          "items": { "type": "number" },
          "minItems": 2,
          "maxItems": 2,
          "default": [0.02, 0.95]
        },
        "obs_buckets": {
          "type": "array",
          "default": ["0: 推进 (Pos)", "1: 模糊 (Amb)", "2: 拒绝 (Neg)"]
        },
        "distortion_D": {
          "type": "array",
          "description": "3x3 行随机失真结构矩阵 D (行: 理想信号 0推进/1模糊/2拒绝 -> 列: 失真后观测桶)",
          "items": { "type": "array", "items": { "type": "number" } }
        },
        "groups": {
          "type": "array",
          "description": "可选小团体/派系共享先验定义 E_g",
          "items": {
            "type": "object",
            "required": ["group_id", "name", "shared_prior_good", "rivalry_penalty_z"],
            "properties": {
              "group_id": { "type": "string" },
              "name": { "type": "string" },
              "shared_prior_good": { "type": "number" },
              "rivalry_penalty_z": { "type": "number", "description": "向竞争派系重注后触发的排他溢出惩罚" }
            }
          }
        },
        "entities": {
          "type": "array",
          "minItems": 1,
          "items": {
            "type": "object",
            "required": ["id", "name", "prior_p0", "eta_human", "reward_u"],
            "properties": {
              "id": { "type": "string" },
              "name": { "type": "string" },
              "group_id": { "type": "string" },
              "prior_p0": { "type": "number", "minimum": 0, "maximum": 1 },
              "eta_human": { "type": "number", "minimum": -0.8, "maximum": 0.8 },
              "reward_u": { "type": "number", "description": "相对于 U_win=100 的实体价值 (如 100 或 75)" },
              "false_commit_loss": { "type": "number", "default": 0, "description": "对 s_0 实体执行最终锁定/重仓时的额外翻车回撤损失" }
            }
          }
        },
        "actions": {
          "type": "array",
          "items": {
            "type": "object",
            "required": ["id", "name", "kind", "cost", "delta_penetration"],
            "properties": {
              "id": { "type": "string" },
              "name": { "type": "string" },
              "kind": { "type": "string", "enum": ["probe", "commit", "stop"] },
              "cost": { "type": "number", "minimum": 0 },
              "pool_costs": { "type": "object", "additionalProperties": { "type": "number" } },
              "delta_penetration": { "type": "number", "minimum": 0, "maximum": 1, "description": "客观成本穿透量 delta(C(a))" },
              "Lock_requires_s1": { "type": "boolean", "default": true }
            }
          }
        },
        "utility_rules": {
          "type": "object",
          "required": ["max_winners", "ruin_net_threshold", "exclusivity_bonus"],
          "properties": {
            "max_winners": { "type": "integer", "minimum": 1, "default": 1 },
            "ruin_net_threshold": { "type": "number", "description": "判定发生翻车事件 Ruin 的净亏损阈值 (如净值 <= -35 或对 s_0 错误锁定重仓)" },
            "exclusivity_bonus": { "type": "number", "default": 0 },
            "spillover_penalty": { "type": "number", "default": 0 }
          }
        }
      }
    },
    "policy_pool": {
      "type": "array",
      "description": "统一编译为 policyFn(state, context) => { targetId, actionId } 的策略列表",
      "items": {
        "type": "object",
        "required": ["id", "name", "color", "enabled", "source_type"],
        "properties": {
          "id": { "type": "string" },
          "name": { "type": "string" },
          "color": { "type": "string" },
          "enabled": { "type": "boolean" },
          "source_type": { "type": "string", "enum": ["template", "rule_chain", "js_function"] },
          "template_key": {
            "type": "string",
            "enum": ["low_cost_tau", "direct_bold_commit", "low_eta_first", "fence_sit_then_pick", "blind_all_in"]
          },
          "params": { "type": "object", "description": "模板参数，如 { tau_belief: 0.45, max_fail: 1, t_switch: 2 }" },
          "rules": { "type": "array", "description": "Rule Builder 条件链" },
          "js_code": { "type": "string", "description": "自定义函数体: (state, context) => ({ targetId, actionId })" }
        }
      }
    }
  }
}
```

---

## 第二部分：四大核心鲁棒性压力测试与可证伪性基准案例集

以下 4 个基准案例均锚定 $U_{\text{win}} = 100$，观测空间固定为三桶 $\mathcal{O} = \{0:\text{推进}, \; 1:\text{模糊}, \; 2:\text{拒绝}\}$（无噪基准下，探测动作在 $s_1$ 下输出桶 `0`，在 $s_0$ 下输出桶 `2`）。

---

### 案例 1：失真方向极值测试（假阳性客套 vs. 假阴性冷淡）

#### 1. 现实映射与核心变量冻结表
- **现实对应**：
  - **极值端 A（强假阳性 $b_{\text{dir}} \to +1$）**：高水分简历海选 / 商务应酬场（低价值 $s_0$ 极易输出正向/模糊信号混入桶 `0` 与桶 `1`）。
  - **极值端 B（强假阴性 $b_{\text{dir}} \to -1$）**：发掘低调内向的技术骨干 / 慢热型高价值合作对象（高价值 $s_1$ 极易输出平淡/冷淡信号滑入桶 `1` 与桶 `2`）。
- **冻结参数表（$N=1, \; T=4, \; \lambda=1$）**：

| 变量符号 | 冻结数值 / 参数化公式 | 说明 |
| :--- | :--- | :--- |
| $U_{\text{win}}, \; B_{\max}$ | $U_{\text{win}} = 100, \quad B_{\max} = 45$ | 单目标期望模式（$\lambda = 1, \, \alpha = 1.0$） |
| $P_0(s_1), \; \eta_{\text{human}}$ | $P_0(s_1) = 0.25, \quad \eta_{\text{human}} = 0.0$ | 固定基础匹配率 $25\%$，隔离个体人噪 |
| $\epsilon_{\text{base}}$ | $\epsilon_{\text{base}} = 0.45$（扫描轴范围 $[0.10, 0.75]$） | 中高环境底噪 |
| 候选动作集 $\mathcal{A}$ | `a_probe`: $C=4, \, \delta=0.05$（低成本试探）<br>`a_deep`: $C=12, \, \delta=0.35$（高成本穿透测试）<br>`a_lock`: $C=25$（最终重仓锁定，$s_1$ 获 $+100$，$s_0$ 获 $0$）<br>`STOP`: $C=0$ | 严格仅靠成本 $C$ 与穿透量 $\delta(C)$ 区分动作 |
| 失真方向参数 $b \in [-1, +1]$ | 记 $p_{\text{FP}} = \max(0, b), \; p_{\text{FN}} = \max(0, -b)$，构造参数化矩阵 $D(b)$：<br>• 行 `0`（真 $s_1$ 失真分布）：$[1 - 0.8 p_{\text{FN}} - 0.15, \; 0.15 + 0.3 p_{\text{FN}}, \; 0.5 p_{\text{FN}}]$<br>• 行 `2`（真 $s_0$ 失真分布）：$[0.55 p_{\text{FP}}, \; 0.20 + 0.35 p_{\text{FP}}, \; 0.80 - 0.90 p_{\text{FP}}]$ | $b = +1$ 为强假阳性客套矩阵；<br>$b = -1$ 为强假阴性冷淡矩阵 |
| 竞争策略池 | $\pi_{\text{strict}}$：严苛低容忍（试探遇非 `0` 即 `STOP`，需连续 $2$ 次 `0` 或单次高穿透 `0` 才 `a_lock`）<br>$\pi_{\text{penetrate}}$：前置高成本穿透（首步直接 `a_deep` 压低 $\epsilon_{\text{eff}}$ 消歧）<br>$\pi_{\text{tolerant}}$：高容忍复核（试探遇 `1/2` 不立刻退，允许容忍 $\tau=2$ 次模糊/冷淡继续低成本复核） | 测试不同容忍度与穿透力在 $D(b)$ 翻转下的领地迁移 |

#### 2. 相变扫描轴与预期相图形态
- **2D 相图坐标轴**：横轴 $X = b \in [-1.0, +1.0]$（失真方向：左假阴性 $\leftrightarrow$ 右假阳性）；纵轴 $Y = \epsilon_{\text{base}} \in [0.10, 0.75]$（环境底噪强度）。
- **预期相图形态**：
  - **左上象限（强假阴性 $b < -0.3$ + 中高底噪）**：由**高容忍复核策略 $\pi_{\text{tolerant}}$** 统治（严苛策略在此因单次冷淡信号大量误杀 $s_1$）；
  - **右上象限（强假阳性 $b > +0.3$ + 中高底噪）**：高容忍策略因被 $s_0$ 假阳性诱导重仓而崩溃，领地清晰相变为**严苛双验策略 $\pi_{\text{strict}}$** 与**高成本穿透策略 $\pi_{\text{penetrate}}$**（右上极高噪角退化为 `STOP` 死区）；
  - **底部低噪带（$\epsilon_{\text{base}} < 0.15$）**：低成本试探一次即清，无需支付额外穿透费或复核费。

#### 3. 可证伪性检查单（Falsification Checklist）
1. **单调性证伪红线**：固定 $\epsilon_{\text{base}} = 0.50$，当 $b$ 从 $-1.0$ 单调增加至 $+1.0$ 时，最优策略的等效退出信念门槛 $\tau^*$（或重仓所需的正向证据数）必须**单调非减**；若出现“假阳性越强，最优策略反而越宽容”的反向倒挂或锯齿状无序震荡，直接判定 $M_{\text{eff}}$ 插值或贝叶斯更新传导失效。
2. **对称零点检查**：在 $b = 0$ 且 $\epsilon_{\text{eff}} \to 0$ 时，$\pi_{\text{strict}}$ 与 $\pi_{\text{tolerant}}$ 的期望收益差必须收敛至 $0$（误差 $< 0.5$）。

#### 4. 外部现实检验标准
- **可被经验反驳的推论**：在履历造假/客套成本极低的公开招聘或商务混场（强假阳性环境）中，存活率最高的筛选机构必然采用**前置高门槛硬成本测试（笔试/试单押金）或一票否决制**；若实证数据显示某强假阳性行业中“多次温和面谈给机会（高 $\tau$ 低穿透）”的机构长期净投资回报率显著高于“前置硬测试/严苛淘汰”机构，则本案例关于假阳性逼出高门槛/强穿透的推论被证伪。

---

### 案例 2：目标函数相变测试（大数期望局 vs. 一锤子买卖局）

#### 1. 现实映射与核心变量冻结表
- **现实对应**：**VC 机构批量看早期项目 / 求职者秋招海投（$\lambda=1$，省下的预算可投下一家）** vs. **死磕唯一梦校申请 / 关键岗位唯一晋升答辩（$\lambda=0$，预算专款专用过期作废，叠加翻车率红线 $\alpha$）**。
- **冻结参数表（$N=1, \; T=3$，环境物理参数 100% 锁死不动）**：

| 变量符号 | 冻结数值 | 说明 |
| :--- | :--- | :--- |
| $U_{\text{win}}, \; B_{\max}$ | $U_{\text{win}} = 100, \quad B_{\max} = 50$ | 预算上限允许打满高成本组合 |
| $P_0(s_1), \; \epsilon_{\text{base}}, \; \eta$ | $P_0(s_1) = 0.28, \quad \epsilon_{\text{base}} = 0.45, \quad \eta = +0.05$ | 存在显著噪声但非绝望的中等偏低先验局 |
| 失真矩阵 $D$ | 均衡双向混叠矩阵（行 `0`: `[0.15, 0.55, 0.30]`；行 `2`: `[0.30, 0.55, 0.15]`） | 低成本动作极易产生误判 |
| 候选动作集 $\mathcal{A}$ | `a_cheap`: $C=4, \, \delta=0.0$（常规试探）<br>`a_heavy_prep`: $C=18, \, \delta=0.40$（高昂定制穿透探测）<br>`a_commit`: $C=25$（冲刺锁定：$s_1$ 成功获 $+100$；若对 $s_0$ 错误冲刺则触发声誉/资格重创记为 $1$ 次 `Ruin` 翻车事件！）<br>`STOP`: $C=0$（安全退出，无 `Ruin`） | 定义 `Ruin` 事件为“对真实状态为 $s_0$ 的对象错误执行了 `a_commit`（或累计净亏损 $\ge 38$）” |
| 待切换控制变量 | 成本权重 $\lambda \in [0, 1]$；翻车红线 $\alpha \in [0.05, 1.00]$ | **唯一允许变动的控制轴** |

#### 2. 相变扫描轴与预期相图形态
- **2D 相图坐标轴**：横轴 $X = \lambda \in [0.0, 1.0]$（左端 `0` 一锤子成功率局 $\leftrightarrow$ 右端 `1` 大数期望局）；纵轴 $Y = \alpha \in [0.04, 0.50]$（最大允许翻车概率红线）。
- **预期相图形态**：
  - **右下区（$\lambda \to 1$, $\alpha > 0.20$ 大数期望自由区）**：由**低成本试探止损策略**统治（花 $18$ 做高成本穿透不划算，直接用 $C=4$ 试探，不好就退以节省成本残值）；
  - **左上激进区（$\lambda \to 0$, $\alpha > 0.25$ 宽松风控一锤子局）**：领地翻转为**打满预算的高成本穿透 + 积极冲刺策略**（因为成本不扣分 $\lambda=0$，烧掉 $18+25=43 \le 50$ 能把有效噪声从 $0.50$ 压到 $0.10$ 并最大化捕获 $s_1$ 的总成功率 $P(\text{Success})$）；
  - **底部严苛保底带（$\alpha < 0.08$ 极低翻车容忍带）**：无论 $\lambda$ 取 $0$ 还是 $1$，激进冲刺策略均因翻车率 $P(\text{Ruin}) > \alpha$ 被硬性切掉，相图底部出现一条水平的**高确定性保守确认策略或 `STOP` 保护带**。

#### 3. 可证伪性检查单（Falsification Checklist）
1. **$\lambda$ 翻转证伪红线**：在 $\alpha = 1.0$（无翻车约束）下，将 $\lambda$ 从 $1.0$ 切换至 $0.0$ 时，胜出策略的期望预算消耗量 $\mathbb{E}[\sum C]$ 与成功捕获率 $P(\text{Success})$ **必须严格上升（或非减且在中等先验区发生严格策略跃迁）**；若切换 $\lambda=1 \to 0$ 后最优策略完全不变或预算消耗反而下降，判定目标函数模块存在逻辑错误。
2. **$\alpha$ 截断证伪红线**：当 $\alpha$ 下调至低于某激进策略的固有翻车率（如 $P(\text{Ruin}) = 0.22$，调 $\alpha = 0.10$）时，该激进策略必须在 `0` 毫秒内从可行胜出池中被彻底剔除，不得出现任何软惩罚残留。

#### 4. 外部现实检验标准
- **可被经验反驳的推论**：面对完全相同的目标难度与信息不对称，拥有“跨期多样本复用预算”的主体（如流水线式风险基金）与“预算单次作废”的主体（如专项申报突击组）在单项目尽调投入强度上必呈现显著分叉；若实证观察到单次专项无残值预算主体在无风控红线限制下依然普遍保留大量未用预算而放弃高穿透行动，则该目标函数切换机制被反驳。

---

### 案例 3：$N > 1$ 预算竞争与“验证税”测试（高价值高人噪 vs. 中价值负人噪）

#### 1. 现实映射与核心变量冻结表
- **现实对应**：**职场转岗 / 核心合作团队二选一**——实体 1 是“成事回报极高（$U^{(1)}=100$），但内部职责混乱、负责人极爱画饼释放模糊烟雾（高正人噪 $\eta^{(1)} = +0.30$）”的明星组；实体 2 是“成事回报中等（$U^{(2)}=75$），但信息高度透明、负责人有话直说主动降噪（负人噪 $\eta^{(2)} = -0.25$）”的务实组。决策者的总考察与试错预算 $B_{\max}$ 严格受限。
- **冻结参数表（$N=2, \; T=5, \; \lambda=1$）**：

| 变量符号 | 冻结数值 | 说明 |
| :--- | :--- | :--- |
| 实体 1（明星高噪组） | $P_0^{(1)} = 0.35, \quad U^{(1)} = 100, \quad \eta^{(1)} = +0.30$ | 表面静态期望 $0.35 \times 100 = 35.0$ **更高** |
| 实体 2（务实降噪组） | $P_0^{(2)} = 0.35, \quad U^{(2)} = 75, \quad \eta^{(2)} = -0.25$ | 表面静态期望 $0.35 \times 75 = 26.25$ **较低** |
| 环境底噪与名额约束 | $\epsilon_{\text{base}} = 0.35, \quad \text{max\_winners} = 1$（最终只能锁定入职/签约 $1$ 家） | 此时实体 1 试探有效噪声 $\epsilon_{\text{eff}}^{(1)} = 0.65$，实体 2 仅 $\epsilon_{\text{eff}}^{(2)} = 0.10$！ |
| 候选动作集 $\mathcal{A}$ | `a_probe`: $C=5, \, \delta=0.0$（单轮考察试探）<br>`a_audit`: $C=14, \, \delta=0.35$（深度背调穿透）<br>`a_join`: $C=20$（正式入局锁定：目标为 $s_1$ 兑现各自 $U^{(i)}$，为 $s_0$ 兑现 $0$ 并结束）<br>`STOP`: $C=0$ | 考察两家共享同一个总预算池 $B_{\max}$ |
| 竞争策略池 | $\pi_{\text{star\_first}}$：高回报优先（按静态名义期望 $P_0^{(i)} U^{(i)}$ 排序，优先将预算砸向实体 1 考察确认，确认失败还有余钱才看实体 2）<br>$\pi_{\text{low\_eta\_first}}$：低人噪优先（优先用 $1$ 轮低成本 `a_probe` 极速验明零迷雾的实体 2：若实体 2 为真直接锁定拿稳 $+75$；若实体 2 为假，仅花 $5$ 块钱即排除，把充裕剩余预算全留给实体 1！） | 压力测试定理 3 跨实体预算分配与“隐性验证税” |

#### 2. 相变扫描轴与预期相图形态
- **2D 相图坐标轴**：横轴 $X = B_{\max} \in [25, 75]$（共享总预算紧缺度）；纵轴 $Y = \Delta \eta = \eta^{(1)} - \eta^{(2)} \in [0.0, 0.70]$（两实体的个体人噪差值，固定 $\eta^{(2)}=-0.25$ 扫描 $\eta^{(1)}$）。
- **预期相图形态**：
  - **底部低人噪差带（$\Delta \eta < 0.15$）**：名义价值高出 $25$ 点的实体 1 占优，$\pi_{\text{star\_first}}$ 统治；
  - **中高人噪差 + 紧/中预算核心区（$B_{\max} \in [25, 55], \; \Delta \eta > 0.30$）**：由于在实体 1 上分辨真伪需要多次复核或支付高昂 `a_audit`（这就是高人噪征收的**“隐性验证税”**，直接挤占了原本可用于备选方案的预算并推高误锁风险），**低人噪优先策略 $\pi_{\text{low\_eta\_first}}$ 大面积反超统治**！

#### 3. 可证伪性检查单（Falsification Checklist）
1. **验证税显著性证伪红线**：在紧预算区间 $B_{\max} = 35$（仅够 `1~3 次低成本试探 + 1 次入局锁定`）且人噪差 $\Delta \eta = 0.55$（$\eta^{(1)}=+0.30, \eta^{(2)}=-0.25$）下，若仿真算出“优先死磕明星组 $\pi_{\text{star\_first}}$”的期望净收益依然高于“先验透明务实组 $\pi_{\text{low\_eta\_first}}$”，则说明 $25$ 点的回报差足以碾压信息清晰度优势，“验证税导致次高价值透明对象占优”的假设在该现实参数尺度下**被直接证伪**！
2. **$O(N)$ 解耦一致性检查**：对实体 1 执行任意轮次 `a_probe`，独立先验下实体 2 的边缘信念 $p_t^{(2)}$ 必须精确保持 $0.350000$ 零漂移（浮点误差 $< 10^{-12}$）；一旦发生未授权交叉污染，判定定理 3 代码实现存在 Bug。

#### 4. 外部现实检验标准
- **可被经验反驳的推论**：在总尽调周期与经费受限的多标的并购或求职选择中，账面估值略低（约低 $15\%\sim 25\%$）但财务与权责高度透明的标的，其尽调转化率与买方事后净收益率应显著高于账面估值最高但治理结构黑箱的标的；若实证统计表明有限预算买方重仓黑箱高估值标的的平均净回报仍持续跑赢透明次优标的，则“验证税”推论不成立。

---

### 案例 4：零套利死区与极端退化测试（防模型幻觉与数学边界校准）

#### 1. 现实映射与核心变量冻结表
- **现实对应**：**极低先验的陌生盲打电销 / 高底噪纯匿名网聊筛选（$P_0 \to 0.02, \; \epsilon_{\text{base}} \to 0.65$）**。
- **冻结参数表（$N=1$，覆盖 $T=1 \sim 5$ 与极端参数角点）**：

| 变量符号 | 冻结数值 / 扫描区间 | 说明 |
| :--- | :--- | :--- |
| $U_{\text{win}}, \; B_{\max}, \; \lambda$ | $U_{\text{win}} = 100, \quad B_{\max} = 50, \quad \lambda = 1.0$ | 标准期望损益核算，不允许掩盖亏损 |
| 恶劣环境扫描域 | $P_0(s_1) \in [0.01, 0.30], \quad \epsilon_{\text{base}} \in [0.00, 0.90]$ | 覆盖极低先验与从零噪到全盲信道的全谱系 |
| 候选动作集 $\mathcal{A}$ | `a_probe`: $C=4, \, \delta=0.0$<br>`a_bold`: $C=12, \, \delta=0.35$<br>`a_commit`: $C=30$（$s_1$ 获 $+100$，$s_0$ 获 $0$）<br>`STOP`: $C=0$（不入局基准，恒得 $0.00$） | 任何非 `STOP` 策略必须与 `0.00` 硬碰硬比大小 |

#### 2. 相变扫描轴与预期相图形态
- **2D 相图坐标轴**：横轴 $X = P_0(s_1) \in [0.01, 0.30]$；纵轴 $Y = \epsilon_{\text{base}} \in [0.00, 0.90]$。
- **预期相图形态**：
  - **左侧及左上大片连续灰色死区（`STOP / 不入局` 唯一占优区）**：当 $P_0 < \frac{C_{\text{probe}}}{U_{\text{win}} - C_{\text{commit}}} \approx \frac{4}{70} \approx 5.7\%$ 时，即便在**零噪声（$\epsilon_{\text{base}} = 0$）**下也必须完全落入灰色死区！随着 $\epsilon_{\text{base}}$ 升高，灰色死区边界必须向右上方平滑扩张（在 $\epsilon_{\text{base}} = 0.65$ 时，死区吞没至 $P_0 \approx 12\%\sim 15\%$ 以上），绝不允许出现任何花哨策略在死区内“虚假胜出”。

#### 3. 可证伪性检查单（Falsification Checklist）
1. **防幻觉死区红线**：在 $(P_0 = 0.02, \; \epsilon_{\text{base}} = 0.65)$ 处，所有主动交互策略（试探、直球、重注、任意自定义 JS 函数策略）算出的期望净值 $\text{EV}$ **必须全部严格为负（$\le -2.0$）**，系统胜出判定器必须 100% 输出灰色 `STOP（直接放弃/不入局，EV = 0.00）`；若界面推荐了任何“相对亏得少一点”的主动动作，直接判定系统存在严重误导幻觉。
2. **零噪退化精确解析校验（$\epsilon_{\text{eff}} = 0$）**：令 $\epsilon_{\text{base}} = 0, \, \eta = 0, \, P_0 = 0.20, \, T = 2$。此时 `a_probe` 一步即可 $100\%$ 无误差揭晓底牌，理论精确期望必为 $\text{EV}^* = -4 + 0.20 \times (100 - 30) = -4 + 14 = \mathbf{+10.00}$。蒙特卡洛模拟（$N_{\text{mc}} \ge 20,000$）输出均值与 $+10.00$ 的偏差若超过 $\pm 0.35$，判定随机数或结算逻辑有误。
3. **$T=1$ 静态退化校验**：令 $T=1, \, P_0 = 0.20$。此时任何 `a_probe`（仅花成本不锁回报，$\text{EV}=-4$）与 `a_commit`（$\text{EV} = 0.20\times 100 - 30 = -10$）均劣于 `STOP`（$0$）；当调 $P_0 = 0.40, \, T=1$ 时，唯一胜出动作必须精确切换为 `a_commit`（$\text{EV} = +10.00$），且改变 $\epsilon_{\text{base}}$ 对 $T=1$ 直接锁定的 $\text{EV}$ 影响必须严格为 $0$（验证定理 1）。

#### 4. 外部现实检验标准
- **可被经验反驳的推论**：当某一获客或社交渠道的基础有效转化率 $P_0$ 跌破 $\frac{C_{\text{min\_probe}}}{U_{\text{win}} - C_{\text{fulfill}}}$ 物理下界（即单次最低触达筛选成本已超过潜在毛利乘以基础率）时，该渠道内任何优化话术或跟进流程的团队均无法实现正向净利，市场均衡必表现为该渠道被整体废弃（或退化为零人工成本的纯自动化群发，即把 $C_{\text{probe}} \to 0$）。
