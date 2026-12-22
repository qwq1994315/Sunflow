"""Agent 注册表：10 个角色 + 子任务 → 负责角色的映射。

按真实 SOP 全景图（2026-11-04 口径修订：阶段归属按业务方口径收口）：
- 录入线索：销管 / 内部销售经理；转商机（锁定 SOP）：内部销售经理
- 测算与报价：报价员认领 + 生成报价单；**报价单签署（客户双签）由内部销售经理对外拿回**
  （2026-11-17 口径：签署件是客户对外动作——客户签署报价文件、双签日期、客户反馈，
  报价员只负责把报价单出对，签不签得回来是销售的事）
- 踏勘和尽调：**内部报价员 ∥ 踏勘技术员**（IQ 分配踏勘 + 尽调收资；SST 接单/维护踏勘结果），并行汇合
- 综合评估：解决方案负责人（分配·固定人员 + 输出）→ PMO 资料 → 法务 ∥ 财务 →
  设计人员技经 → PMO 线下投决 → PM 立项
- 意向合同签署 / 正式签约：内部销售经理
"""
from __future__ import annotations

from sunflow.agents.base import AgentSpec
from sunflow.ontology.enums import Role

AGENTS: dict[Role, AgentSpec] = {
    Role.ISM: AgentSpec(
        role=Role.ISM, display_name="内部销售经理",
        owns_tasks=("lead", "convert", "ic.submit", "quote.sign", "contract.sign", "closing.sign"),
        description="录入线索（与销管共同）、线索转商机（锁定 SOP）、初步沟通收资、"
                    "报价单签署（拿客户双签 + 客户反馈）、意向合同签署、正式签约",
        tools=("crm.read", "crm.write", "prefill.confirm"),
    ),
    Role.SM: AgentSpec(
        role=Role.SM, display_name="销管",
        owns_tasks=("lead", "ic.review"),
        description="录入线索 / 查看已录入线索（与内部销售经理共同）；初步沟通提交后的销管审核（审核通过才开启测算与报价）",
        can_approve=True,
        tools=("crm.read", "crm.write", "task.review", "approve.sop", "prefill.confirm"),
    ),
    Role.IQ: AgentSpec(
        role=Role.IQ, display_name="内部报价员",
        owns_tasks=("quote.claim", "quote.generate", "survey.assign", "survey.dd"),
        description="测算与报价：报价任务先认领再办理（认领人=任务负责人）、生成报价单（签署归 ISM 对外拿客户双签）；"
                    "踏勘和尽调：分配踏勘（负责人继承报价最终任务人）+ 尽调收资（与踏勘技术员并行）",
        tools=("calc.ppa", "quote.draft", "quote.sign", "survey.dispatch", "prefill.confirm"),
    ),
    Role.SST: AgentSpec(
        role=Role.SST, display_name="踏勘技术员",
        owns_tasks=("survey.accept", "survey.result"),
        description="踏勘和尽调（与内部报价员共同负责该阶段）：接单（接单前分配任务保持未完成）、现场实测并维护踏勘结果",
        tools=("survey.accept", "draft.import", "prefill.confirm"),
    ),
    Role.SOL: AgentSpec(
        role=Role.SOL, display_name="解决方案负责人",
        owns_tasks=("assess.assign",),
        description="综合评估第 1 步：分配解决方案人员（固定人员，系统自动分配）；"
                    "解决方案输出由被指定的设计人员办理（2026-11-20 口径）",
        tools=("solution.assign", "prefill.confirm"),
    ),
    Role.PMO: AgentSpec(
        role=Role.PMO, display_name="PMO",
        owns_tasks=("assess.material", "assess.decision"),
        description="完善项目资料；法务/财务并行评估与技经评估完成后组织线下投决",
        tools=("assess.collect", "decision.organize", "prefill.confirm"),
    ),
    Role.FL: AgentSpec(
        role=Role.FL, display_name="法务",
        owns_tasks=("assess.legal",),
        description="综合评估（与财务并行）：法务合规评估",
        tools=("assess.compliance", "prefill.confirm"),
    ),
    Role.FIN: AgentSpec(
        role=Role.FIN, display_name="财务",
        owns_tasks=("assess.finance",),
        description="综合评估（与法务并行）：财务合规评估",
        tools=("assess.compliance", "prefill.confirm"),
    ),
    Role.DES: AgentSpec(
        role=Role.DES, display_name="设计人员",
        owns_tasks=("assess.design", "assess.solution", "assess.tech"),
        description="设计方案输出（组件排布 / 电气单线 / 结构复核，提交解决方案负责人审批）；"
                    "解决方案输出（按方案模板 + 勘测数据编制发电量方案）；"
                    "法务/财务并行评估完成后：技经评估（IRR 红线比对），结论提交线下投决",
        tools=("design.output", "solution.output", "assess.irr", "prefill.confirm"),
    ),
    Role.PM: AgentSpec(
        role=Role.PM, display_name="项目经理",
        owns_tasks=("assess.cost", "assess.approve"),
        description="综合评估：成本复核（按 BOM / 工程量 / 价格依据逐项核对商机成本预算）；"
                    "线下投决通过后立项（立项完成开启意向合同签署）",
        can_approve=True,
        tools=("cost.review", "project.approve", "prefill.confirm"),
    ),
}

# 子任务 key → 负责角色（一对一；lead 由销管/内部销售经理共同办理，归 SM）
TASK_OWNER: dict[str, Role] = {
    "lead": Role.SM,
    "convert": Role.ISM,
    "ic.submit": Role.ISM,
    "ic.review": Role.SM,
    "quote.claim": Role.IQ,
    "quote.generate": Role.IQ,
    "quote.sign": Role.ISM,     # 客户双签是对外动作（2026-11-17 口径：报价员出单、销售拿签）
    "survey.assign": Role.IQ,
    "survey.accept": Role.SST,
    "survey.result": Role.SST,
    "survey.dd": Role.IQ,       # 尽调收资：与踏勘技术员同属踏勘和尽调阶段
    "assess.assign": Role.SOL,
    # 设计方案输出：设计人员出图（需解决方案负责人审批），审批通过后才编制解决方案
    "assess.design": Role.DES,
    # 解决方案输出：SOL 只负责「分配解决方案人员」，真正编制方案的是被指定的设计人员（2026-11-20）
    "assess.solution": Role.DES,
    "assess.material": Role.PMO,
    # 成本复核：按 BOM / 工程量 / 价格依据核对商机成本预算，归 PM（2026-11-20）
    "assess.cost": Role.PM,
    "assess.legal": Role.FL,
    "assess.finance": Role.FIN,
    "assess.tech": Role.DES,
    "assess.decision": Role.PMO,
    "assess.approve": Role.PM,
    "contract.sign": Role.ISM,
    "closing.sign": Role.ISM,
}


def task_owner_agent(task: str) -> AgentSpec:
    """取某子任务的负责 Agent；未注册任务兜底为 ISM。"""
    return AGENTS[TASK_OWNER.get(task, Role.ISM)]


def node_owner_agent(node: str) -> AgentSpec:
    """兼容旧接口：按节点 key（或子任务 key）取负责 Agent。"""
    return task_owner_agent(node)
