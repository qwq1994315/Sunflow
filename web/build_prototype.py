#!/usr/bin/env python3
"""从原型 ai-native-workspace-v2.html 生成产品页 prototype.html。

原则：原件零改动；副本只做三类注入——
1. 既有待办卡补 data-role（按真实 SOP 角色归属）
2. 追加子任务待办卡（复用 stall-card 原有样式与结构，无按钮、不挂 data-task，
   点击由 role.js 接管为「向后端引擎确认办结」）
3. body 末尾注入角色标识 + role.js / bridge.js

用法：python3 web/build_prototype.py（在工程根目录执行）
"""
from __future__ import annotations

from pathlib import Path

ORIG = Path(__file__).resolve().parents[2] / "ai-native-workspace-v2.html"
OUT = Path(__file__).resolve().parent / "prototype.html"

# 既有卡片的角色归属（data-task → 角色 key）
KIND_ROLE = {
    "intake": "ism",     # 初步沟通 · 完成初步沟通（ISM）
    "quote": "iq",       # 测算与报价 · 生成报价单（IQ）
    "survey": "sst",     # 踏勘和尽调 · 维护踏勘结果（SST）
    "assess": "sol",     # 综合评估 · 解决方案输出（SOL，阶段首个任务）
    "convert": "ism",    # 线索转商机（ISM）
    "visit": "ism",      # 客户拜访（ISM）
}

# 新增待办卡分两类：
# - data-sfopen：有原型表单的入口 → 点击在中间工作区打开表单，确认后由 bridge.js 同步后端
# - data-sftask：无表单的子任务卡 → 点击由 role.js 接管为「向后端引擎确认办结」
#
# 注意：「录入线索」不是待办——它是人主动发起的事（名片到手了才录入），不存在
# 「等着你处理」的概念，所以待办区没有这张卡；入口在快速开始的「录入线索」卡。
FORM_CARDS: list[tuple[str, str, str, str, str, str]] = []
NEW_CARDS = [
    ("ic.review", "sm", "🛂", "宏发机械", "初步沟通审核", "销管审核 · 通过后开报价"),
    ("quote.sign", "ism", "✍️", "恒力纺织", "报价单签署", "报价员李工已生成报价单 · 待你签署"),
    ("survey.dd", "ism", "🗂", "威盛包装", "尽调收资", "踏勘组实测中 · 尽调资料待你收齐"),
    ("assess.material", "pmo", "📑", "盛丰电子", "完善项目资料", "解决方案输出后"),
    ("assess.legal", "fl", "⚖️", "盛丰电子", "法务合规评估", "与财务并行"),
    ("assess.finance", "fin", "💰", "盛丰电子", "财务合规评估", "与法务并行"),
    ("assess.tech", "des", "📐", "盛丰电子", "技经评估", "并行评估完成后"),
    ("assess.decision", "pmo", "🗳", "盛丰电子", "线下投决", "技经通过后"),
    ("assess.approve", "pm", "🚀", "盛丰电子", "立项", "投决通过后"),
    ("contract.sign", "ism", "📜", "华威科技", "意向合同签署", "PM 已立项 · 标准 PPA 模板待你签署"),
    ("closing.sign", "ism", "🏁", "华威科技", "完成正式签约", "意向合同已签 · 正式签约后归档成单"),
]

# 「线索转商机」待办卡（原型既有卡）：线索已停留 X 天，催你去转商机
CONVERT_CARD_OLD = '<span class="tag tag-node">线索转商机</span><span class="stall-days">SOP 未明确</span>'
CONVERT_CARD_NEW = '<span class="tag tag-node">线索转商机</span><span class="stall-days">线索停留 3 天</span>'

INJECT = (
    '<script>window.SUNFLOW_ROLE=null</script>\n'
    '<script src="/static/bridge.js" defer></script>\n'
    '<script src="/static/role.js" defer></script>\n'
    "</body>"
)

# 冷启动看板：快速开始卡重排（ISM 顺序）+ 新增「项目查看」卡（data-role=ism：仅 ISM 页可见）
# 原 5 卡顺序：visit, sop, lead, dash, records → 新 6 卡：visit, sop, lead, projects, records, dash
QA_OLD = '''            <button class="qa" data-qa="dash"><span class="q-ico">📊</span><span><span class="q-t">数据看板</span><br><span class="q-s">商机漏斗与转化趋势</span></span></button>
            <button class="qa" data-qa="records"><span class="q-ico">🗂</span><span><span class="q-t">跟进记录</span><br><span class="q-s">宏发机械 · 5 条沟通轨迹</span></span></button>'''
QA_NEW = '''            <button class="qa" data-qa="projects" data-role="ism" title="查看和你相关的所有项目与最新进展"><span class="q-ico">📁</span><span><span class="q-t">项目查看</span><br><span class="q-s">与我相关的项目 · 进展与全节点信息</span></span></button>
            <button class="qa" data-qa="records"><span class="q-ico">🗂</span><span><span class="q-t">跟进记录</span><br><span class="q-s">宏发机械 · 5 条沟通轨迹</span></span></button>
            <button class="qa" data-qa="dash"><span class="q-ico">📊</span><span><span class="q-t">数据看板</span><br><span class="q-s">商机漏斗与转化趋势</span></span></button>'''

# chat 区快捷指令：去掉「来源占比」「报价趋势」两个 chips
CHIPS_OLD = '''        <span data-cmd="用饼图看一下商机来源构成">🥧 来源占比</span>
        <span data-cmd="拉一下近 8 周报价金额的趋势曲线">📈 报价趋势</span>
'''


def card_html(task: str, roles: str, flag: str, title: str, tag: str, meta: str) -> str:
    return f'''      <div class="stall-card" data-sftask="{task}" data-role="{roles}" title="点击办理：确认后推进后端 SOP 引擎">
        <div class="stall-flag">{flag}</div>
        <div class="stall-body">
          <div class="stall-title">{title}</div>
          <div class="stall-meta"><span class="tag tag-node">{tag}</span><span class="stall-days">{meta}</span></div>
        </div>
      </div>
'''


def form_card_html(kind: str, roles: str, flag: str, title: str, tag: str, meta: str) -> str:
    return f'''      <div class="stall-card" data-sfopen="{kind}" data-role="{roles}" title="点击办理：表单将在中间工作区打开">
        <div class="stall-flag">{flag}</div>
        <div class="stall-body">
          <div class="stall-title">{title}</div>
          <div class="stall-meta"><span class="tag tag-node">{tag}</span><span class="stall-days">{meta}</span></div>
        </div>
      </div>
'''


def build() -> None:
    src = ORIG.read_text(encoding="utf-8")

    # 1. 既有卡补 data-role（只改 HTML 卡标签，JS 查询字符串不受影响）
    for kind, role in KIND_ROLE.items():
        old = f'<div class="stall-card" data-task="{kind}"'
        new = f'<div class="stall-card" data-task="{kind}" data-role="{role}"'
        assert src.count(old) == 1, f"待办卡 {kind} 定位失败（{src.count(old)} 处）"
        src = src.replace(old, new)

    # 2. 在第一个 rail-sec（今日待办）末尾追加子任务卡
    #    注意锚点内含「6 空格 </div>」与「4 空格 </div>」，必须用带换行前缀的精确锚避免双重替换
    new_cards = "".join(form_card_html(*c) for c in FORM_CARDS) + "".join(card_html(*c) for c in NEW_CARDS)
    if new_cards:
        anchor = '''      <button class="stall-btn">去转商机</button>
      </div>
    </div>'''
        assert src.count(anchor) == 1, "convert 卡锚点定位失败"
        src = src.replace(anchor, anchor.replace("\n    </div>", "\n" + new_cards + "    </div>"), 1)

    # 3. 「线索转商机」卡：强调线索已停留 X 天（待办语义 = 催你去转商机）
    assert src.count(CONVERT_CARD_OLD) == 1, "线索转商机卡锚点定位失败"
    src = src.replace(CONVERT_CARD_OLD, CONVERT_CARD_NEW, 1)

    # 4. 快速开始：插入「项目查看」卡并重排（ISM 冷启动看板）
    assert src.count(QA_OLD) == 1, "快速开始卡锚点定位失败"
    src = src.replace(QA_OLD, QA_NEW, 1)

    # 5. chat 区快捷指令去掉来源占比/报价趋势
    assert src.count(CHIPS_OLD) == 1, "chips 锚点定位失败"
    src = src.replace(CHIPS_OLD, "", 1)

    # 6. 注入脚本（server 按 /role/{role} 替换角色标识）
    assert src.count("</body>") == 1
    src = src.replace("</body>", INJECT)

    OUT.write_text(src, encoding="utf-8")
    print(f"已生成 {OUT}（{len(src)} chars · 子任务卡 {len(NEW_CARDS)} + 项目查看卡 · 录入线索移出待办 · 快速开始重排 · chips 减 2）")


if __name__ == "__main__":
    build()
