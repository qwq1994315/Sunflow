"""WiseGlow Preventivo 生成器：把业务给的《报价单生成 Prompt》落成确定性规则。

不调用大模型。输入结构化字段 → 8 页 A4 横版意大利语 HTML → 本机 Chrome 打印 PDF。
模块划分：rules.py（计算/校验/自查）· pages.py（第 6/7 节固定文案与版式）
         extract.py（旧报价单 PDF 文本/OCR 抽取）· service.py（编排）。
"""
