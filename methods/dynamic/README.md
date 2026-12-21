# 多世界动态模拟

用已安装的 megumi-engine 2.0.0rc24.dev6 执行离线研究。每个 Job 运行一个独立的 HostSession。每步只询问本步活跃的席位，收齐所有选择再结算。回调只能依赖传给它的本席视图。结果、重放和断点都含私有信息，只供获授权的研究宿主读取。

## 换题

将以下代码保存为 study.py，在同目录放置单文件 SDK 世界 study.yaml。角色名和合法行动来自新声明。若有额外的私有类型，使用 Job 第五个参数指定角色到 JSON 值的映射。策略返回 actions 中的字符串。以下例子会优先消耗一次可用的发送机会，在收到事件后改选回答。更完整的双世界例子见 trial.py。

~~~python
from pathlib import Path
from megumi import World, history_fingerprint
from megumi_dynamic import Job, run


def choose(view):
    reply = bool(view["seat"]["events"])
    for action in ["answer", "idle"] if reply else ["send", "idle"]:
        if action in view["actions"]:
            return action
    return view["actions"][0]


if __name__ == "__main__":
    text = Path(__file__).with_name("study.yaml").read_text("utf-8-sig")
    world = World.from_yaml(text)
    policies = dict.fromkeys(world.rules.actors, choose)
    items = [Job(str(seed), text, seed, policies) for seed in range(16)]
    for row in run(items, workers=2, checkpoint=".megumi_runs", revision="study1"):
        history = world.replay(row["replay"])
        assert history_fingerprint(history) == row["fingerprint"]
        print(row["name"], len(history))
~~~

- 每项必须有唯一的非空名称、YAML 原文、无符号 64 位种子和覆盖全部角色的策略字典。多世界可交错。每项独立结束，批次按输入顺序返回。默认 workers=1，同步调用。多进程用 spawn，策略须为可导入的顶层纯函数或可 pickle 的等价对象。不要依赖进程可变全局、时钟、对象身份或回调次数。交互环境请先用单进程无断点方式。
- view 的 player 和 step 为角色名与零基物理步。seat 取原 SDK 单席 info 投影，private 默认为 None。plans 将标签映射到合法行动列表，单行动直接用 ID，组合计划用紧凑 JSON。actions 按 SDK 顺序列标签。past 记录本席此前活跃步的 step、seat、actions、action。采用完全回忆，即使当前 seat 的观测窗口已截断也保留先前看到的内容。info 是按 megumi_methods 全计划规则对上述视图除 plans 外的内容计算的摘要。每次传独立深拷贝，包括仅一个选项的步骤。非法选择会失败。策略代码受信任，Python 回调无安全隔离，不能将此接口用于执行不可信玩家代码。
- 每行含 name、replay、fingerprint 和 trace。trace 按步和角色次序保存 view、submitted。提交意图与实际结算行动可能不同。研究者自定义收益函数，按世界调用 replay 读取真实历史，必要时用 joint_audit(wire, authorized=True) 查事件。生产执行只导出 SDK 指纹和重放数据，核验需要额外回放。请将返回数据视为只读。
- 原样使用标准数据世界，episode=0。无自定义流、钩子、紧凑计划或对话。超出 HostSession 支持范围时由 SDK 拒绝。每个进程至多缓存 8 个编译世界，每条路径新建会话和事件循环，步间复用循环。并发排队至多两倍进程数。run 持有全部输入和输出，长历史的 trace 序列化可能有二次或更高增长，大规模实验可按固定条数分批。
- 指定 checkpoint 目录时必须提供非空 revision。将策略、依赖和研究数据变更纳入版本。断点还绑定任务字段、策略 pickle 摘要和可定位模块文件、解释器版本、SDK Python 源码、方法文件、主要依赖版本及沙箱环境。每个完整结果先写同目录临时文件并同步，再原子替换。异常时其他已排队路径可能继续完成。重启同一任务时仅读取完整 JSON，校验内容和身份，按保存的私有视图重问当前策略。决策变化即重跑该路径，损坏则拒绝。中断的未完成路径从头运行。请独占可信目录，校验不能认证恶意伪造文件，不保障断电后的文件系统持久性。

- 策略字典仅用于按名字查找回调。每步以世界声明中的角色顺序记录决策。额外私有数据经键名排序的 JSON 往返后提供，嵌套字典也按键名排序。策略若需要自定义顺序请显式传列表。trial.py 的同步对照只用于已验证的合法输入。

## 验证

~~~sh
python -I -m pytest -q --import-mode=importlib dynamic
python -I dynamic/trial.py --workers 4 --seeds 128
~~~

计时包含世界编译、决策、结算、导出及多进程创建与回收，另列核验耗时。使用相同任务分别调用同步 SDK、单进程批执行、多进程批执行。比较全视图与计划、重放、指纹、授权审计。另建原生 ExternalSeat 会话逐步比对合法计划、投影、事件、信道轨迹、预算及状态。小批量下创建进程可能占主要耗时。
