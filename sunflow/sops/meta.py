"""SOP 元数据：阶段、子任务、边拓扑（线性接力 + 嵌套并行分支）。

按真实 SOP 全景图（2026-11-04 口径：阶段归属收口到业务方）：
- 前置：录入线索（销管/ISM）→ 线索转商机（ISM，锁定 SOP）
- 6 阶段内为子任务接力，阶段开启条件 = 上一阶段收口（门禁）：
  * 初步沟通：ISM 提交 → 销管审核（审核通过才开 02）
  * 测算与报价：报价员认领（auto）→ 生成报价单（IQ）→ 报价单签署（ISM：拿客户双签、
    登记客户反馈与采用版本；签署完成开 03）。2026-11-17 口径：报价员只把单出对，
    签不签得回来是销售对外的事，所以这一步从 IQ 挪回 ISM。
  * 踏勘和尽调：踏勘任务链（分配 auto·负责人继承 → 接单 auto → 维护结果 SST）
    ∥ 尽调收资（IQ）——两支线并行，均完成才开 04（整段由 IQ ∥ SST 共同负责）
  * 综合评估：分配解决方案人员（auto·固定人员）→ 解决方案输出（DES 设计人员）→
    完善项目资料（PMO）→ 法务合规 ∥ 财务合规（并行）→ 技经评估（DES）→
    线下投决（PMO）→ 立项（PM；立项完成开 05）
  * 意向合同签署（ISM）→ 签约完成（ISM）
"""

# 前置 · 线索流转（独立于正式 SOP，不占 SOP 阶段编号）
PRE_NODES: tuple[str, ...] = ("lead", "convert")
PRE_LABELS: dict[str, str] = {
    "lead": "录入线索",
    "convert": "线索转商机",
}

# 正式 SOP · 6 阶段
NODE_ORDER: tuple[str, ...] = (
    "initial_communication",  # 1 初步沟通
    "quote",                  # 2 测算与报价
    "survey",                 # 3 踏勘和尽调
    "assessment",             # 4 综合评估
    "contract_intent",        # 5 意向合同签署
    "closing",                # 6 签约完成
)
NODE_LABELS: dict[str, str] = {
    "initial_communication": "初步沟通",
    "quote": "测算与报价",
    "survey": "踏勘和尽调",
    "assessment": "综合评估",
    "contract_intent": "意向合同签署",
    "closing": "签约完成",
}

# 阶段开启门禁（阶段 → 开启条件说明，门禁事件在进入该阶段首个子任务时发出）
NODE_GATE: dict[str, str] = {
    "quote": "销管审核通过",
    "survey": "报价单签署完成",
    "assessment": "踏勘任务链与尽调收资均完成",
    "contract_intent": "立项完成",
    "closing": "意向合同签署完成",
}


class TaskSpec:
    """一个 SOP 子任务：key、展示名、负责角色、是否系统自动动作（无 HITL 表单）。"""

    __slots__ = ("key", "node", "label", "owner_role", "auto", "auto_text")

    def __init__(self, key: str, node: str, label: str, owner_role: str,
                 auto: bool = False, auto_text: str = "") -> None:
        self.key = key
        self.node = node
        self.label = label
        self.owner_role = owner_role
        self.auto = auto          # auto=True：认领/分配/接单等系统动作，自动办结并记事件
        self.auto_text = auto_text


SOP_TASKS: tuple[TaskSpec, ...] = (
    # 01 初步沟通
    TaskSpec("ic.submit", "initial_communication", "完成初步沟通", "ISM"),
    TaskSpec("ic.review", "initial_communication", "初步沟通审核", "SM"),
    # 02 测算与报价
    TaskSpec("quote.claim", "quote", "报价任务认领", "IQ", auto=True,
             auto_text="报价任务对适用范围内的内部报价员开放 · 先认领再办理 · 李工（IQ）认领，成为任务负责人"),
    TaskSpec("quote.generate", "quote", "生成报价单", "IQ"),
    TaskSpec("quote.sign", "quote", "报价单签署", "ISM"),
    # 03 踏勘和尽调（踏勘任务链 ∥ 尽调收资，两支线并行，汇合后开 04；整段由 IQ ∥ SST 共同负责）
    TaskSpec("survey.assign", "survey", "分配踏勘人员", "IQ", auto=True,
             auto_text="分配踏勘负责人继承「生成报价单」最终任务人（李工）· 已分配内部踏勘组"),
    # 2026-11-17 口径：踏勘技术员的待办只有一条业务任务「维护踏勘结果」，
    # 它有「待接单 / 处理中」两种状态——接单前不能进表单，接单后才能填。
    TaskSpec("survey.accept", "survey", "维护踏勘结果", "SST", auto=True,
             auto_text="踏勘组赵工（SST）接单 · 接单前分配任务保持未完成，由负责人继续跟进"),
    TaskSpec("survey.result", "survey", "维护踏勘结果", "SST"),
    TaskSpec("survey.dd", "survey", "尽调收资", "IQ"),
    # 04 综合评估（多角色接力）
    TaskSpec("assess.assign", "assessment", "分配解决方案人员", "SOL", auto=True,
             auto_text="解决方案负责人为固定人员（周方案）· 系统自动分配"),
    # 2026-11-20：分配完设计人员先出【设计方案】（排布 / 单线 / 结构复核，需走审批），
    # 审批通过后才进入【解决方案输出】编制方案文稿
    TaskSpec("assess.design", "assessment", "设计方案输出", "DES"),
    # 2026-11-20 口径：SOL 分配、设计人员输出 —— 方案编制归设计人员（DES）
    TaskSpec("assess.solution", "assessment", "解决方案输出", "DES"),
    TaskSpec("assess.material", "assessment", "完善项目资料", "PMO"),
    # 2026-11-20：成本复核（商机成本预算逐项核对）归 PM，排在方案输出之后、评估分支起点之前
    TaskSpec("assess.cost", "assessment", "成本复核", "PM"),
    TaskSpec("assess.legal", "assessment", "法务合规评估", "FL"),
    TaskSpec("assess.finance", "assessment", "财务合规评估", "FIN"),
    TaskSpec("assess.tech", "assessment", "技经评估", "DES"),
    TaskSpec("assess.decision", "assessment", "线下投决", "PMO"),
    TaskSpec("assess.approve", "assessment", "立项", "PM"),
    # 05 意向合同签署
    TaskSpec("contract.sign", "contract_intent", "意向合同签署", "ISM"),
    # 06 签约完成
    TaskSpec("closing.sign", "closing", "完成正式签约", "ISM"),
)

TASK_ORDER: tuple[str, ...] = tuple(t.key for t in SOP_TASKS)
TASK_LABELS: dict[str, str] = {t.key: t.label for t in SOP_TASKS}
TASK_NODE: dict[str, str] = {t.key: t.node for t in SOP_TASKS}

# 阶段 → 子任务集合（阶段完成 = 其全部子任务完成）
NODE_TASKS: dict[str, tuple[str, ...]] = {
    node: tuple(t.key for t in SOP_TASKS if t.node == node) for node in NODE_ORDER
}

# 显式边拓扑（含并行分支：踏勘链 ∥ 尽调收资；法务 ∥ 财务）
# 注意：survey.assign / survey.accept 不单独成节点——LangGraph 的 interrupt 会中止整个
# superstep，并行支线深度不一致会导致深支线永远不被调度；故将「分配踏勘/接单」两个
# 系统动作折叠进 survey.result 节点（FOLDED_INTO），使踏勘链与尽调收资同深度并行。
SOP_EDGES: tuple[tuple[str, str], ...] = (
    ("ic.submit", "ic.review"),
    ("ic.review", "quote.claim"),
    ("quote.claim", "quote.generate"),
    ("quote.generate", "quote.sign"),
    # 03：报价签署完成 → 踏勘结果维护 与 尽调收资 并行开启（同深度，同 superstep 中断）
    ("quote.sign", "survey.result"),
    ("quote.sign", "survey.dd"),
    # 汇合：两者均完成 → 04 开启（assess.assign 带汇聚守卫）
    ("survey.result", "assess.assign"),
    ("survey.dd", "assess.assign"),
    # 04：多角色接力（分配设计人员 → 设计方案 → 解决方案 → 资料/成本 → 法务∥财务 → 技经）
    ("assess.assign", "assess.design"),
    ("assess.design", "assess.solution"),
    ("assess.solution", "assess.material"),
    ("assess.material", "assess.cost"),
    ("assess.cost", "assess.legal"),
    ("assess.cost", "assess.finance"),
    ("assess.legal", "assess.tech"),
    ("assess.finance", "assess.tech"),
    ("assess.tech", "assess.decision"),
    ("assess.decision", "assess.approve"),
    # 05 → 06
    ("assess.approve", "contract.sign"),
    ("contract.sign", "closing.sign"),
)

# 折叠为宿主节点系统事件的 auto 任务（不成图节点；事件与状态由宿主节点代发）
FOLDED_INTO: dict[str, tuple[str, ...]] = {
    "survey.result": ("survey.assign", "survey.accept"),
}


def build_sop_edges() -> tuple[tuple[str, str], ...]:
    """子任务图边拓扑（LangGraph 多入边全到齐才执行 = 并行汇合语义）。"""
    return SOP_EDGES


# 后继 / 前驱索引
NEXT_TASKS: dict[str, tuple[str, ...]] = {}
PRED_TASKS: dict[str, tuple[str, ...]] = {}
for _a, _b in SOP_EDGES:
    NEXT_TASKS.setdefault(_a, ())
    NEXT_TASKS[_a] = NEXT_TASKS[_a] + (_b,)
    PRED_TASKS.setdefault(_b, ())
    PRED_TASKS[_b] = PRED_TASKS[_b] + (_a,)

# 各阶段的首个子任务（前驱全部位于其他阶段 = 进入该任务即开启本阶段，触发门禁事件）
FIRST_TASKS: dict[str, tuple[str, ...]] = {
    node: tuple(
        t for t in NODE_TASKS[node]
        if all(TASK_NODE.get(p) != node for p in PRED_TASKS.get(t, ()))
    )
    for node in NODE_ORDER
}
# 03 的首任务有两个（survey.assign ∥ survey.dd 并行支线起点），门禁事件需去重（见 state.reduce_events）
