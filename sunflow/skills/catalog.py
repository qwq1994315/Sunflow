"""预装 Skill 注册表 —— 单一事实源。

事实源：
  - 《预装 Skill 目录与使用规则》13 个 S01–S13（含补齐的 S03）
  - 《04-18任务与Skill映射表》v0.1（18 任务 / A1=12 A2=4 A3=2）
  - 前端 ai-native-workspace-v2.html 的 13 个 SOP_FORMS kind 字段名

命名口径：
  - 本表 S01–S13 是「工作流型 Skill」，由主办 Agent 按需选用、驱动整单预填。
  - spec/domain/roles.yaml 里的 prefill.confirm / calc.ppa / quote.draft 是
    「计算型 Skill」（MOD-11 compute_by 触发），两者命名互不引用。
  - 协议见 spec/contracts/skill-call.schema.json；调用名统一用 crm.skill.<en>。

KIND_CONFIG 是「结果不扩散」的硬约束：每个 kind 只允许写入 fields 白名单里的
前端字段名；规则引擎产出与资料原文抽取都必须命中白名单才会写进表单。
"""
from __future__ import annotations

from typing import Any

AGENTS: dict[str, str] = {"A1": "项目推进", "A2": "方案与测算", "A3": "合规"}

# ---------------------------------------------------------------- 13 个 Skill
SKILLS: dict[str, dict[str, Any]] = {
    "S01": {"en": "collection-form-prefill", "name": "收资整理与表单预填", "agents": ["A1"],
            "purpose": "将收资、尽调或项目资料整理为有来源的表单草稿和待补清单。",
            "trigger": "需要整理收资、尽调或项目资料，从材料中提取字段、检查缺项或预填业务表单时启用。",
            "input": "项目与任务标识、商机及上游信息、当前表单和适用清单；授权群消息、云文档、会议纪要及上传附件。",
            "flow": "读取任务要求与已有值 → 查找资料卡并读取相关原文 → 分类提取 → 匹配字段、校验缺项及冲突 → 保存草稿",
            "output": "预填草稿、分类附件与来源、项目摘要及待补充／人工确认项。",
            "boundary": "按当前表单及资料要求处理；无依据不填，冲突不覆盖；资料齐全不代表资信或专业评估通过。",
            "mcp": ["查询客商信息", "查询商机项目信息", "查询商机下属地块信息", "查询商机附件信息", "任务详情", "任务编辑与规则"]},
    "S02": {"en": "calculation-quote-preparation", "name": "测算与报价准备", "agents": ["A2"],
            "purpose": "依据已确认资料和既有测算工具，辅助形成报价草稿及计算依据。",
            "trigger": "需要核对报价测算输入、整理假设、比较测算结果或生成报价草稿时启用。",
            "input": "已确认收资、参数、计算规则和报价模板。",
            "flow": "校验输入 → 调用既有测算 → 整理结果及假设 → 生成报价草稿",
            "output": "报价草稿、计算依据和待确认项。",
            "boundary": "正式数值来自测算工具；价格及商务条件由报价员确认。",
            "mcp": ["查询商机项目信息", "查询商机附件信息", "查询最新的报价单", "查询所有报价单", "任务详情", "任务编辑与规则"]},
    "S03": {"en": "quotation-signature-review", "name": "签署材料核对与办理辅助", "agents": ["A1"],
            "purpose": "核对报价版本、客户反馈与签署材料，辅助形成签署办理记录。",
            "trigger": "需要整理报价反馈、比对报价签署版本或核对签署材料完整性时启用。",
            "input": "提交版报价、客户反馈、签署文件和签署要求。",
            "flow": "读取版本 → 比对反馈及签署材料 → 标记差异 → 生成办理草稿",
            "output": "签署记录草稿、版本对应关系和待确认项。",
            "boundary": "AI 不代签；签章图片不能单独证明真实签署完成。",
            "mcp": ["查询最新的报价单", "查询所有报价单", "查询商机附件信息", "任务详情", "任务编辑与规则"]},
    "S04": {"en": "personnel-assignment-handoff", "name": "人员匹配与交接准备", "agents": ["A1"],
            "purpose": "依据工作范围和人员条件整理匹配建议，准备派单与交接内容。",
            "trigger": "需要梳理踏勘／设计工作范围、综合工作条件匹配候选人员，或准备交接摘要时启用。",
            "input": "当前任务、工作范围、地点／计划时间、正式成果版本、授权候选人员及分配规则。",
            "flow": "读取任务 → 查询候选人员 → 整理派单与交接草稿 → 有权人员确认后执行并回查",
            "output": "分配草稿、资料与问题摘要、分配／接单结果。",
            "boundary": "仅在系统可选人员和操作者权限范围内提出建议；正式分配由有权人员确认。",
            "mcp": ["任务详情", "查询商机下属地块信息", "查看商机小组成员", "查询客商信息", "任务编辑与规则", "变更任务负责人"]},
    "S05": {"en": "professional-results-prefill", "name": "专业成果整理与表单预填", "agents": ["A1", "A2"],
            "purpose": "将踏勘、设计或已有技经成果整理为任务表单草稿和成果索引。",
            "trigger": "需要从踏勘、设计或已有技经材料提取字段，核对地块／版本、比对图纸与 BOM，或预填对应表单时启用。",
            "input": "项目与地块、当前表单、适用规则、上游正式版本，以及记录、照片、图纸、BOM 或已有报告。",
            "flow": "按任务和地块归类 → 提取明示事实、结论与版本 → 对齐字段并核对一致性 → 生成草稿及问题清单",
            "output": "任务表单草稿、成果索引、差异及人工确认项。",
            "boundary": "仅整理已有成果；现场事实和专业结论由对应人员确认，不代替专业设计，不新增技经计算。",
            "mcp": ["查询商机项目信息", "查询商机下属地块信息", "查询商机附件信息", "任务详情", "任务编辑与规则"]},
    "S06": {"en": "solution-drafting", "name": "解决方案编制辅助", "agents": ["A2"],
            "purpose": "结合客户需求和正式设计，辅助编制或修订解决方案。",
            "trigger": "需要综合客户需求与正式设计编制、修订解决方案，或核对方案内容一致性时启用。",
            "input": "正式设计、客户需求、合作模式、方案模板及专业附件。",
            "flow": "汇总输入 → 按模板组织方案 → 核对设计及业务条件 → 标记待确认项",
            "output": "方案文稿、引用版本及待确认项。",
            "boundary": "不编造技术参数或对外承诺；专业内容由方案人员确认。",
            "mcp": ["查询商机项目信息", "查询商机附件信息", "任务详情", "任务编辑与规则"]},
    "S07": {"en": "cost-review", "name": "成本复核辅助", "agents": ["A2"],
            "purpose": "核对成本构成及依据，辅助形成成本复核草稿。",
            "trigger": "需要核对项目成本的费用口径、数量与单价，比较成本差异或形成复核草稿时启用。",
            "input": "设计与 BOM、工程量、价格依据、币种及费用规则。",
            "flow": "核对版本 → 比对数量和单价 → 按确认规则汇总 → 标记差异",
            "output": "成本复核草稿、差异和来源清单。",
            "boundary": "金额计算使用确定性工具；缺少报价或口径时不猜测。",
            "mcp": ["查询商机项目信息", "查询商机附件信息", "任务详情", "任务编辑与规则"]},
    "S08": {"en": "legal-review-assistance", "name": "法务材料核对与评估辅助", "agents": ["A3"],
            "purpose": "整理法务材料、条款证据和风险线索，辅助形成评估草稿。",
            "trigger": "需要对项目或合同材料进行法务核查，定位条款证据、整理风险线索或形成评估草稿时启用。",
            "input": "授权法务材料、适用规则、评估范围与模板。",
            "flow": "核对主体与版本 → 定位条款和证据 → 整理问题 → 生成评估草稿",
            "output": "证据索引、待核问题及评估草稿。",
            "boundary": "仅辅助核查；法律适用和正式结论由有权法务人员确认。",
            "mcp": ["查询客商信息", "查询商机项目信息", "查询商机附件信息", "查询合同信息", "任务详情", "任务编辑与规则"]},
    "S09": {"en": "financial-review-assistance", "name": "财务材料核对与评估辅助", "agents": ["A3"],
            "purpose": "整理财务数据及依据，辅助形成财务评估草稿。",
            "trigger": "需要分析项目相关财务材料，提取数据、核对期间与口径、整理差异或形成评估草稿时启用。",
            "input": "授权财务材料、主体与期间、财务规则及模板。",
            "flow": "提取数据 → 核对期间、单位及口径 → 检查差异 → 生成评估草稿",
            "output": "数据及来源清单、待核事项和评估草稿。",
            "boundary": "按财务权限访问；专业结论由财务人员确认，不推测缺失数据。",
            "mcp": ["查询客商信息", "查询商机项目信息", "查询商机附件信息", "任务详情", "任务编辑与规则"]},
    "S10": {"en": "investment-decision-materials", "name": "投决材料与决定记录辅助", "agents": ["A1"],
            "purpose": "整理上会材料，并依据正式会议记录形成投决记录草稿。",
            "trigger": "需要准备投决上会材料、生成上会摘要，或从正式会议记录中整理投决决定时启用。",
            "input": "有效项目成果、已取得评估、投决要求和正式会议记录。",
            "flow": "准备上会：汇总有效材料 → 列明缺口 → 生成上会摘要；记录决定：读取正式会议记录 → 提取决定、条件和待办 → 生成记录草稿。按用户诉求执行对应部分。",
            "output": "上会摘要、依据索引和投决记录草稿。",
            "boundary": "AI 不作投资决定；未取得的评估不得视为通过。",
            "mcp": ["查询商机项目信息", "查询商机当前所属阶段任务", "查询商机附件信息", "任务详情", "任务编辑与规则"]},
    "S11": {"en": "project-initiation", "name": "立项材料准备与申请预填", "agents": ["A1"],
            "purpose": "依据投决结果整理立项申请，辅助处理补充与修订事项。",
            "trigger": "需要准备立项申请、将投决条件落实到申请字段，或根据退回意见修订申请时启用。",
            "input": "投决结果及条件、项目资料、立项表单和流程状态。",
            "flow": "读取依据 → 预填申请 → 检查缺项 → 人工确认后提交并回查",
            "output": "申请草稿、补充清单及正式流程状态。",
            "boundary": "审批由有权人员执行；提交受理不等于立项完成。",
            "mcp": ["查询商机项目信息", "查询商机附件信息", "任务详情", "任务编辑与规则", "任务提交"]},
    "S12": {"en": "contract-signing-archive", "name": "合同准备与签署归档辅助", "agents": ["A1"],
            "purpose": "辅助准备合同、核对审核意见及签署归档依据。",
            "trigger": "需要准备合同草稿、比对合同条款与审核意见，或核对合同签署归档依据时启用。",
            "input": "获准模板、商务条件、主体权限、合同版本及流程记录。",
            "flow": "整理合同草稿 → 比对条款和意见 → 跟踪真实签署 → 核对归档",
            "output": "合同草稿、差异清单及签署／归档记录。",
            "boundary": "不擅改商务条件或代签；法律意见和真实签署由有权人员负责。",
            "mcp": ["查询客商信息", "查询商机项目信息", "查询商机附件信息", "查询合同信息", "任务详情", "任务编辑与规则"]},
    "S13": {"en": "contract-closeout", "name": "签约收尾核对", "agents": ["A1"],
            "purpose": "核对签约完成依据，整理完成摘要和遗留事项。",
            "trigger": "需要核对签约完成依据、整理签约异常或遗留事项，或生成完成摘要时启用。",
            "input": "合同、签署与归档正式记录、节点规则和遗留事项。",
            "flow": "读取正式状态 → 核对依据 → 标记异常 → 形成完成摘要",
            "output": "完成摘要、状态依据和遗留事项清单。",
            "boundary": "状态以业务系统为准；不新增门槛或自行关闭遗留事项。",
            "mcp": ["查询合同信息", "查询商机状态", "查询商机附件信息", "任务详情", "任务编辑与规则"]},
}

# ---------------------------------------------------------------- 18 任务
TASKS: dict[str, dict[str, Any]] = {
    "1.1": {"name": "收资、资信初筛", "stage": "一 初步沟通", "agent": "A1", "skill": "S01",
            "out": "预填草稿 + 分类附件及来源 + 待补/待确认清单", "confirm": "销售核实并补充资料，提交收资及初筛结论"},
    "2.1": {"name": "生成报价单", "stage": "二 测算与报价", "agent": "A2", "skill": "S02",
            "out": "报价草稿 + 计算依据 + 待确认项", "confirm": "报价员确认输入与结果，选择本轮提交版"},
    "2.2": {"name": "报价单签署", "stage": "二 测算与报价", "agent": "A1", "skill": "S03",
            "out": "签署记录草稿 + 版本对应关系", "confirm": "销售登记签署事实、关联双签文件"},
    "3.1": {"name": "分配踏勘人员", "stage": "三 踏勘和尽调", "agent": "A1", "skill": "S04",
            "out": "分配草稿 + 交接摘要", "confirm": "分配人指定内部人员或外部伙伴"},
    "3.2": {"name": "维护踏勘结果", "stage": "三 踏勘和尽调", "agent": "A1", "skill": "S05",
            "out": "任务表单草稿 + 成果索引 + 差异", "confirm": "踏勘人员核实事实与专业判断并提交"},
    "3.3": {"name": "尽调收资", "stage": "三 踏勘和尽调", "agent": "A1", "skill": "S01",
            "out": "资料包清单 + 缺项", "confirm": "负责人上传、关联、分类、补资并提交"},
    "4.1": {"name": "分配设计人员", "stage": "四 综合评估", "agent": "A1", "skill": "S04",
            "out": "分配草稿 + 交接摘要", "confirm": "分配人指定方案责任人及协作人员"},
    "4.2": {"name": "设计方案输出", "stage": "四 综合评估", "agent": "A2", "skill": "S05",
            "out": "设计成果索引 + 图纸/BOM 一致性差异", "confirm": "设计人员完成专业核验并提交"},
    "4.3": {"name": "解决方案输出", "stage": "四 综合评估", "agent": "A2", "skill": "S06",
            "out": "方案文稿 + 引用版本 + 待确认项", "confirm": "方案人员确认专业内容与对外表述"},
    "4.4": {"name": "成本复核", "stage": "四 综合评估", "agent": "A2", "skill": "S07",
            "out": "成本复核草稿 + 差异与来源清单", "confirm": "成本人员核实价格依据与调整项"},
    "4.5": {"name": "完善项目资料", "stage": "四 综合评估", "agent": "A1", "skill": "S01",
            "out": "项目摘要 + 资料完整性检查结果", "confirm": "负责人补齐确认；手动触发 4.6/4.7"},
    "4.6": {"name": "法务合规评估", "stage": "四 综合评估", "agent": "A3", "skill": "S08",
            "out": "证据索引 + 待核问题 + 评估草稿", "confirm": "法务人员确认正式法律结论"},
    "4.7": {"name": "财务合规评估", "stage": "四 综合评估", "agent": "A3", "skill": "S09",
            "out": "数据及来源清单 + 待核事项 + 评估草稿", "confirm": "财务人员确认正式财务结论"},
    "4.8": {"name": "技经评估", "stage": "四 综合评估", "agent": "A1", "skill": "S05",
            "out": "已有技经成果整理 + 表单预填 + 缺项", "confirm": "技经人员确认结果（第一阶段不新增 AI 技经计算）"},
    "4.9": {"name": "线下投决", "stage": "四 综合评估", "agent": "A1", "skill": "S10",
            "out": "上会摘要 + 依据索引 + 投决记录草稿", "confirm": "有权人员作出决定并登记，关联正式纪要"},
    "4.10": {"name": "立项", "stage": "四 综合评估", "agent": "A1", "skill": "S11",
             "out": "申请草稿 + 补充清单", "confirm": "申请与审批人办理；OA 回传核实"},
    "5.1": {"name": "意向合同或期权合同", "stage": "五 意向合同签署", "agent": "A1", "skill": "S12",
            "out": "合同草稿 + 条款差异清单", "confirm": "有权人员办理流程、跟踪签署、归档"},
    "6.1": {"name": "签约完成", "stage": "六 签约完成", "agent": "A1", "skill": "S13",
            "out": "完成摘要 + 状态依据 + 遗留事项", "confirm": "按有效流程收尾；自动节点由系统校验后更新"},
}

# ---------------------------------------------------------------- 映射
NODE_TASK: dict[str, str | None] = {
    "lead": None, "convert": None,
    "ic.submit": "1.1", "ic.review": "1.1",
    "quote.claim": "2.1", "quote.generate": "2.1", "quote.sign": "2.2",
    "survey.assign": "3.1", "survey.accept": "3.2", "survey.result": "3.2", "survey.dd": "3.3",
    "assess.assign": "4.1", "assess.design": "4.2", "assess.solution": "4.3",
    "assess.cost": "4.4", "assess.material": "4.5", "assess.legal": "4.6",
    "assess.finance": "4.7", "assess.tech": "4.8", "assess.decision": "4.9", "assess.approve": "4.10",
    "contract.sign": "5.1", "closing.sign": "6.1",
}

KIND_TASK: dict[str, str | None] = {
    "lead": None, "opp": None, "convert": None,
    "intake": "1.1", "quote": "2.1", "dispatch": "3.1", "dispatchAccept": "3.1",
    "survey": "3.2", "surveyResult": "3.2", "assess": "4.6", "legalAssess": "4.6",
    "solution": "4.3", "costReview": "4.4",
}

# 真实角色页动态 kind（sf-<projectId>-<node.key>）→ 静态表单 kind。
# 口径与 web/role.js 的 PROTO_FORM_OF 一致；没列出的节点（4.2 设计 / 4.8 技经 /
# 4.9 投决 / 4.10 立项 / 5.1 合同 / 6.1 收尾）按所属阶段归到聚合页 kind。
NODE_KIND: dict[str, str] = {
    "lead": "lead", "convert": "convert",
    "ic.submit": "intake", "ic.review": "intake",
    "quote.claim": "quote", "quote.generate": "quote", "quote.sign": "quote",
    "survey.assign": "dispatch", "survey.accept": "dispatchAccept",
    "survey.result": "surveyResult", "survey.dd": "survey",
    "assess.assign": "assess", "assess.design": "assess", "assess.solution": "solution",
    "assess.cost": "costReview", "assess.material": "intake", "assess.legal": "legalAssess",
    "assess.finance": "assess", "assess.tech": "assess", "assess.decision": "assess",
    "assess.approve": "assess", "contract.sign": "quote", "closing.sign": "quote",
}


def canonical_kind(kind: str) -> str:
    """动态 kind → 静态 kind；已是静态则原样返回。"""
    if not kind:
        return kind
    if not str(kind).startswith("sf-"):
        return kind
    keys = sorted(NODE_KIND, key=len, reverse=True)
    for k in keys:
        if str(kind).endswith("-" + k):
            return NODE_KIND[k]
    return kind


# 18 任务 → 规则引擎节点（RuleEngine.execute 的 node 参数）
TASK_NODE: dict[str, str] = {
    "1.1": "ic.submit", "2.1": "quote.generate", "2.2": "quote.sign",
    "3.1": "survey.assign", "3.2": "survey.result", "3.3": "survey.dd",
    "4.1": "assess.assign", "4.2": "assess.design", "4.3": "assess.solution",
    "4.4": "assess.cost", "4.5": "assess.material", "4.6": "assess.legal",
    "4.7": "assess.finance", "4.8": "assess.tech", "4.9": "assess.decision",
    "4.10": "assess.approve", "5.1": "contract.sign", "6.1": "closing.sign",
}

# 规则引擎 label → 前端字段名别名（规则产出优先，按此映射到白名单）
RULE_ALIAS: dict[str, str] = {
    "联系人姓名": "联系人名称", "联系电话": "电话", "联系邮箱": "邮箱",
    "联系人职务": "联系人职位", "可布置面积": "屋顶面积(m²)",
    "装机容量": "装机容量 (kWp)", "PPA 电价": "PPA 售电电价 (EUR/MWh)",
    "年用电量": "用电高峰负荷（kW）", "建筑高度": "建筑高度（m）",
    "屋顶朝向": "屋顶朝向（°）", "屋面坡度": "屋面坡度",
    "解决方案版本": "解决方案输出", "客户档案": "客户",
    "资信与场地附件": "消防申报及消防合规文件", "现场照片": "踏勘现场照片（必拍 / 选拍）",
    "并网电压": "并网电压", "项目 IRR": "项目 IRR",
    "法务合规评估结论": "现有签约主体与交易结构是否匹配",
    "财务合规评估结论": "收付款主体与银行账户是否一致",
    "技经评估结论": "技经评估结论", "投决结论": "投决结论",
    "立项结论": "立项结论", "意向合同模板": "方案模板及专业附件",
    "意向合同金额": "预算成本", "合同 PPA 电价": "PPA 售电电价 (EUR/MWh)",
    "正式合同编号": "正式合同编号", "签约金额": "签约金额",
    "归档备注": "归档备注", "报价单签署状态": "报价单签署状态",
    "初步沟通审核结论": "初步沟通审核结论", "尽调收资核对": "尽调收资核对",
    "当地日照辐照": "GHI水平面等效小时数（h）", "配电运营商": "配电运营商",
    "项目地址": "项目地址", "渠道来源": "渠道来源", "线索名称": "线索名称",
    "需求详情": "需求详情", "电站类型": "电站类型", "SOP 模板": "SOP 模板",
    "商机名称": "商机名称", "客户核心需求": "客户核心需求",
}

# ---------------------------------------------------------------- kind 配置
# field = {n: 前端字段名, re: 资料原文正则, val: 可选定值, hint: 抽取依据, prefer: 优先来源卡}
# 「结果不扩散」：只有 fields 里的字段名才会被写入表单。
def _f(n: str, re_: str, hint: str, val: str | None = None, prefer: str | None = None) -> dict[str, Any]:
    d: dict[str, Any] = {"n": n, "re": re_, "hint": hint}
    if val is not None:
        d["val"] = val
    if prefer:
        d["prefer"] = prefer
    return d


_LEAD_FIELDS = [
    _f("线索名称", r"线索名称[:：]\s*(.+)", "线索录入存档的原文", prefer="LEAD-118"),
    _f("渠道来源", r"渠道来源[:：]\s*(.+)", "线索录入存档的原文", prefer="LEAD-118"),
    _f("联系人名称", r"(L\.\s*Ferrari)", "名片正面 OCR · 联系人行", prefer="CARD-001"),
    _f("电话", r"(\+39[\d\s]+\d)", "名片正面 OCR · 电话行", prefer="CARD-001"),
    _f("邮箱", r"([\w.]+@[\w.\-]+\.\w+)", "名片正面 OCR · 邮箱行", prefer="CARD-001"),
    _f("联系人职位", r"Responsabile Acquisti", "名片职务意语原文 → 采购部经理", val="采购部经理", prefer="CARD-001"),
    _f("项目地址", r"(Via Torino 21,?\s*20123\s*Milano)", "名片正面 OCR · 地址行", prefer="CARD-001"),
    _f("地区", r"地区\s*=\s*(.+)", "SOP 模板匹配日志", prefer="RULE-SOP-MATCH"),
    _f("电站类型", r"解决方案类型\s*=\s*(.+)", "SOP 模板匹配日志", prefer="RULE-SOP-MATCH"),
    _f("需求详情", r"(nuova pensilina[^ ]*\s*[^ ]*\s*m²)", "名片背面手写备注（意语原文）", prefer="CARD-002"),
]

KIND_CONFIG: dict[str, dict[str, Any]] = {
    "lead": {"skill": "S01", "task": None, "agent": "A1", "node": "lead", "pre": True,
             "note": "前置节点（录入线索）不在 18 任务内，复用 S01 收资整理与表单预填规则。",
             "fields": _LEAD_FIELDS},
    "opp": {"skill": "S01", "task": None, "agent": "A1", "node": "convert", "pre": True,
            "note": "前置节点（新建商机）复用 S01；商机名称等由线索带入规则产出。",
            "fields": [
                _f("客户", r"(?:客户档案|Intestatario)[:：]\s*(.+)", "线索带入 / 账单抬头", prefer="LEAD-118"),
                _f("联系人名称", r"(L\.\s*Ferrari)", "名片正面 OCR", prefer="CARD-001"),
                _f("电话", r"(\+39[\d\s]+\d)", "名片正面 OCR", prefer="CARD-001"),
                _f("邮箱", r"([\w.]+@[\w.\-]+\.\w+)", "名片正面 OCR", prefer="CARD-001"),
                _f("项目地址", r"(Via Torino 21,?\s*20123\s*Milano)", "名片正面 OCR", prefer="CARD-001"),
                _f("地区", r"地区\s*=\s*(.+)", "SOP 模板匹配日志", prefer="RULE-SOP-MATCH"),
                _f("电站类型", r"解决方案类型\s*=\s*(.+)", "SOP 模板匹配日志", prefer="RULE-SOP-MATCH"),
                _f("需求详情", r"(nuova pensilina[^ ]*\s*[^ ]*\s*m²)", "名片背面手写备注", prefer="CARD-002"),
            ]},
    "convert": {"skill": "S01", "task": None, "agent": "A1", "node": "convert", "pre": True,
                "note": "前置节点（线索转商机）复用 S01；SOP 模板由 SOP-MATCH 规则产出。",
                "fields": [
                    _f("SOP 模板", r"→\s*匹配[:：]\s*(.+)", "SOP 模板自动匹配日志", prefer="RULE-SOP-MATCH"),
                    _f("客户", r"(?:客户档案|Intestatario)[:：]\s*(.+)", "线索带入 / 账单抬头", prefer="LEAD-118"),
                    _f("联系人名称", r"(L\.\s*Ferrari)", "名片正面 OCR", prefer="CARD-001"),
                    _f("电话", r"(\+39[\d\s]+\d)", "名片正面 OCR", prefer="CARD-001"),
                    _f("邮箱", r"([\w.]+@[\w.\-]+\.\w+)", "名片正面 OCR", prefer="CARD-001"),
                    _f("电站类型", r"解决方案类型\s*=\s*(.+)", "SOP 模板匹配日志", prefer="RULE-SOP-MATCH"),
                ]},
    "intake": {"skill": "S01", "task": "1.1", "agent": "A1", "node": "ic.submit", "pre": False,
               "note": "1.1 收资、资信初筛 · S01 收资整理与表单预填。",
               "fields": [
                   _f("预估装机容量（kWp）", r"装机\s*(\d+)\s*kWp", "报价单签署任务日志 · 回签确认装机", prefer="RULE-QUOTE-SIGN"),
                   _f("现有变压器容量（kVA）", r"Potenza impegnata", "电费账单 · Potenza impegnata 栏", val="250", prefer="BILL-001"),
                   _f("用电高峰负荷（kW）", r"Consumo annuo[:：]\s*(.+)", "电费账单 · 年用电量行", prefer="BILL-001"),
                   _f("屋顶结构分层说明（Stratigrafa）", r"坡度\s*[^·]*·\s*(彩钢瓦)", "踏勘现场草稿 · 屋面材质", prefer="SURVEY-DRAFT-001"),
                   _f("消防申报及消防合规文件", r"(消防合规证明[^ ]*\.pdf)", "CRM 附件库 · 已归档原件", prefer="ATT-LIB"),
                   _f("隐私声明及同意书", r"(隐私声明及同意书-签署版\.pdf)", "商机创建归档附件"),
                   _f("厂房情况补充附件", r"(平面图\.pdf)", "CRM 附件库 · 已归档原件"),
                   _f("地块名称", r"踏勘一组", "踏勘草稿归档", val="P1 主厂房屋顶", prefer="SURVEY-DRAFT-001"),
                   _f("电站类型", r"解决方案类型\s*=\s*(.+)", "SOP 模板匹配日志", val="屋顶光伏", prefer="RULE-SOP-MATCH"),
               ]},
    "quote": {"skill": "S02", "task": "2.1", "agent": "A2", "node": "quote.generate", "pre": False,
              "note": "2.1 生成报价单 · S02 测算与报价准备；正式数值来自确定性测算规则。",
              "fields": [
                  _f("屋顶面积(m²)", r"CRM 录入屋顶面积[:：]\s*([\d.,]+)\s*m²", "卫星测绘报告 · CRM 录入值", prefer="SUR-AREA"),
                  _f("装机容量 (kWp)", r"装机\s*(\d+)\s*kWp", "报价单签署任务日志 · 回签确认", prefer="RULE-QUOTE-SIGN"),
                  _f("PPA 售电电价 (EUR/MWh)", r"输出[:：]\s*€([\d.,]+)/kWh", "PPA 电价双目标配比计算规则", prefer="RULE-PPA-CALC"),
                  _f("首年发电量 (kWh)", r"日照\s*([\d.,]+)\s*kWh/m²", "同园区案例 · Milano 日照", val="244600", prefer="QUOTE-CASE"),
                  _f("电费账单", r"(电费账单\.pdf)", "客户提供 · 同步自收资"),
                  _f("CAPEX 项目开发费用 (EUR)", r"IRR\s*([\d.,]+)%", "解决方案 v2 · IRR 达标", val="127400", prefer="SOL-DOC"),
              ]},
    "dispatch": {"skill": "S04", "task": "3.1", "agent": "A1", "node": "survey.assign", "pre": False,
                 "note": "3.1 分配踏勘人员 · S04 人员匹配与交接准备。",
                 "fields": [
                     _f("踏勘人员", r"(踏勘一组)", "踏勘草稿回填 · 执行组", val="赵工", prefer="SURVEY-DRAFT-001"),
                     _f("计划进场日期", r"回填[:：]?\s*踏勘一组\s*·\s*([\d-]+)", "踏勘草稿回填时间", prefer="SURVEY-DRAFT-001"),
                     _f("现场对接人", r"(L\.\s*Ferrari)", "名片正面 OCR · 客户联系人", prefer="CARD-001"),
                     _f("是否需无人机航拍", r"(现场照片\s*\d+\s*张)", "踏勘草稿 · 现场照片份数", val="是", prefer="SURVEY-DRAFT-001"),
                 ]},
    "dispatchAccept": {"skill": "S04", "task": "3.1", "agent": "A1", "node": "survey.accept", "pre": False,
                       "note": "3.1 接单节点，与派单同属 S04 人员匹配与交接准备。",
                       "fields": [
                           _f("踏勘人员", r"(踏勘一组)", "踏勘草稿回填 · 执行组", val="赵工", prefer="SURVEY-DRAFT-001"),
                           _f("现场对接人", r"(L\.\s*Ferrari)", "名片正面 OCR · 客户联系人", prefer="CARD-001"),
                       ]},
    "survey": {"skill": "S05", "task": "3.2", "agent": "A1", "node": "survey.result", "pre": False,
               "note": "3.2 维护踏勘结果 · S05 专业成果整理与表单预填。",
               "fields": [
                   _f("建筑高度（m）", r"建筑高度\s*([\d.]+)\s*m", "踏勘草稿 · 激光测距", prefer="SURVEY-DRAFT-001"),
                   _f("屋顶朝向（°）", r"屋顶朝向\s*([\d.]+)°", "踏勘草稿 · 罗盘测向", prefer="SURVEY-DRAFT-001"),
                   _f("屋面坡度", r"坡度\s*([\d.]+)°", "踏勘草稿 · 坡度仪", prefer="SURVEY-DRAFT-001"),
                   _f("屋顶材质", r"坡度\s*[^·]*·\s*(彩钢瓦)", "踏勘草稿 · 屋面材质", prefer="SURVEY-DRAFT-001"),
                   _f("踏勘现场照片（必拍 / 选拍）", r"(现场照片\s*\d+\s*张)", "踏勘草稿 · 现场照片", prefer="SURVEY-DRAFT-001"),
                   _f("踏勘初步结论", r"(彩钢瓦)", "踏勘草稿 · 屋面状态", val="屋面结构完好，具备铺设条件（待现场复核）", prefer="SURVEY-DRAFT-001"),
               ]},
    "surveyResult": {"skill": "S05", "task": "3.2", "agent": "A1", "node": "survey.result", "pre": False,
                     "note": "3.2 维护踏勘结果（结果页）· S05 专业成果整理与表单预填。",
                     "fields": [
                         _f("建筑高度（m）", r"建筑高度\s*([\d.]+)\s*m", "踏勘草稿 · 激光测距", prefer="SURVEY-DRAFT-001"),
                         _f("周边遮挡", r"坡度\s*[^·]*·\s*(彩钢瓦)", "踏勘草稿 · 屋面状态", val="无明显遮挡", prefer="SURVEY-DRAFT-001"),
                         _f("地块名称", r"踏勘一组", "踏勘草稿归档", val="P1 主厂房屋顶", prefer="SURVEY-DRAFT-001"),
                         _f("电站类型", r"解决方案类型\s*=\s*(.+)", "SOP 模板匹配日志", val="屋顶光伏", prefer="RULE-SOP-MATCH"),
                         _f("并网电压", r"Potenza impegnata[:：]\s*(.+)", "电费账单 · 容量栏", prefer="BILL-001"),
                     ]},
    "assess": {"skill": "S08", "task": "4.6", "agent": "A3", "node": "assess.legal", "pre": False,
               "note": "4.6 法务合规评估 · S08 法务材料核对与评估辅助（聚合视图另涉 S09 / S05）。",
               "fields": [
                   _f("现有签约主体与交易结构是否匹配", r"(标准\s*PPA\s*模板\s*·\s*无条款修改)", "解决方案 v2 · 条款版本", val="匹配（标准 PPA 模板，无条款修改）", prefer="SOL-DOC"),
                   _f("收付款主体与银行账户是否一致", r"(付款与开票条款合规)", "解决方案 v2 · 付款条款", val="一致（付款与开票条款合规）", prefer="SOL-DOC"),
                   _f("技经评估结论", r"([\d.]+)%\s*>\s*[\d.]+%\s*→\s*(通过)", "技经 IRR 红线比对规则", prefer="RULE-IRR"),
                   _f("解决方案输出", r"(意大利车棚解决方案\s*v\d)", "解决方案版本日志", prefer="SOL-DOC"),
                   _f("法务尽调报告", r"(标准\s*PPA\s*模板)", "解决方案 v2 · 模板依据", val="法务尽调报告（草稿）", prefer="SOL-DOC"),
               ]},
    "legalAssess": {"skill": "S08", "task": "4.6", "agent": "A3", "node": "assess.legal", "pre": False,
                    "note": "4.6 法务合规评估 · S08 法务材料核对与评估辅助。",
                    "fields": [
                        _f("现有签约主体与交易结构是否匹配", r"(标准\s*PPA\s*模板\s*·\s*无条款修改)", "解决方案 v2 · 条款版本", val="匹配（标准 PPA 模板，无条款修改）", prefer="SOL-DOC"),
                        _f("法定代表人 / 授权人权限【是否存在实质障碍】", r"(付款与开票条款合规)", "解决方案 v2 · 授权与条款", val="未见实质障碍（待法务确认）", prefer="SOL-DOC"),
                        _f("产权人及权属情况【是否存在实质障碍】", r"(CRM 录入屋顶面积)", "卫星测绘报告 · 权属面积", val="待核对产权证明原件", prefer="SUR-AREA"),
                        _f("剩余 DD【是否识别实质障碍】", r"(IRR\s*[\d.]+%)", "解决方案 v2 · 财务指标", val="未识别（待法务确认）", prefer="SOL-DOC"),
                        _f("法务尽调报告", r"(标准\s*PPA\s*模板)", "解决方案 v2 · 模板依据", val="法务尽调报告（草稿）", prefer="SOL-DOC"),
                    ]},
    "solution": {"skill": "S06", "task": "4.3", "agent": "A2", "node": "assess.solution", "pre": False,
                 "note": "4.3 解决方案输出 · S06 解决方案编制辅助。",
                 "fields": [
                     _f("方案模板及专业附件", r"(意大利车棚解决方案\s*v\d)", "解决方案版本日志", prefer="SOL-DOC"),
                     _f("数据源", r"(Milano\s*日照\s*[\d.,]+\s*kWh/m²·年)", "同园区案例 · 日照数据", prefer="QUOTE-CASE"),
                     _f("GHI水平面等效小时数（h）", r"日照\s*([\d.,]+)\s*kWh/m²", "同园区案例 · Milano 日照", prefer="QUOTE-CASE"),
                     _f("系统效率(PR)%", r"标准\s*PPA\s*模板", "解决方案 v2 · 标准模板", val="82", prefer="SOL-DOC"),
                     _f("(P50)年发电量(MWh)", r"装机\s*(\d+)\s*kWp", "报价单签署任务日志 · 装机", val="244.6", prefer="RULE-QUOTE-SIGN"),
                 ]},
    "costReview": {"skill": "S07", "task": "4.4", "agent": "A2", "node": "assess.cost", "pre": False,
                   "note": "4.4 成本复核 · S07 成本复核辅助；金额来自确定性测算，不猜测。",
                   "fields": [
                       _f("预算成本", r"IRR\s*([\d.,]+)%", "解决方案 v2 · IRR 达标", val="127400", prefer="SOL-DOC"),
                   ]},
}


def skill_call_name(skill_id: str) -> str:
    """工作流型 Skill 在 crm.* 命名空间里的调用名。"""
    sk = SKILLS.get(skill_id)
    return "crm.skill." + (sk["en"] if sk else skill_id)


def resolve_kind(kind: str) -> dict[str, Any] | None:
    return KIND_CONFIG.get(kind)


def catalog_payload() -> dict[str, Any]:
    """供前端拉取的完整注册表（前端不再维护第二份硬编码）。"""
    return {
        "version": "1.0",
        "namespace": "crm.skill",
        "agents": AGENTS,
        "skills": {k: {**v, "id": k, "call_name": skill_call_name(k)} for k, v in SKILLS.items()},
        "tasks": TASKS,
        "node_task": NODE_TASK,
        "kind_task": KIND_TASK,
        "node_kind": NODE_KIND,
        "kinds": {
            k: {"skill": v["skill"], "task": v["task"], "agent": v["agent"], "node": v["node"],
                "pre": v.get("pre", False), "note": v.get("note", ""),
                "allow_fields": [f["n"] for f in v["fields"]]}
            for k, v in KIND_CONFIG.items()
        },
        "counts": {"skills": len(SKILLS), "tasks": len(TASKS), "kinds": len(KIND_CONFIG)},
    }
