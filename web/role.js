/* SunFlow 角色页面层：按登录角色过滤待办，并把子任务待办卡接到后端引擎。
 *
 * 仅在 /role/{role} 下生效（server 已注入 window.SUNFLOW_ROLE）；
 * "/" 汇总视图下本脚本只做「项目查看」接线，不做待办过滤。风格零改动：
 * 只过滤卡片可见性、更新计数文案、用原型既有视图机制(beginView/wsBody)开新页。
 */
(function () {
  "use strict";

  /* 页面入口 vs 角色视角：
   * PAGE = 地址里的 key（ism / ism2 / ...），只用于「这页要不要挂皮肤」；
   * ROLE = 取数口径，ism2 折回 ism —— 所以 /role/ism2 与 /role/ism 功能逐项一致，
   * 差异全部收敛到 skin-ism2.css（服务端在 </body> 前追加，晚于本文件注入的样式 → 可覆盖）。 */
  const PAGE = window.SUNFLOW_ROLE;
  /* 试验页 key = 角色 key + "2"（ism2 / iq2 / fl2 / des2 …）：同一个角色、同一套功能，
   * 只把首页换成「集团入口版」。加角色不用改这里，服务端登记了 key 就行。 */
  const HUB = !!PAGE && /2$/.test(PAGE);
  const ROLE = HUB ? PAGE.slice(0, -1) : PAGE;
  const SKIN_PAGE = HUB ? PAGE : null;   /* 试验页：后续风格改动只认这个开关 */
  /* 集团入口版：同一个角色视角，但首页改成「跨领域处理队列 + 角色能力卡」。
   * 功能仍走同一套链路（待办/项目/表单），只换首页形态与视觉。 */
  const ROLE_INFO = {
    ism: { name: "内部销售经理", person: "陈经理" },
    sm: { name: "销管", person: "吴销管" },
    iq: { name: "内部报价员", person: "李工" },
    sst: { name: "踏勘技术员", person: "赵工" },
    sol: { name: "解决方案负责人", person: "周方案" },
    pmo: { name: "PMO", person: "冯PMO" },
    fl: { name: "法务", person: "孙法务" },
    fin: { name: "财务", person: "钱会计" },
    des: { name: "设计人员", person: "郑设计" },
    pm: { name: "PM", person: "马PM" },
  };
  const info = ROLE ? ROLE_INFO[ROLE] : null;

  const MODE_TXT = { silent: "静默", suggest: "建议", calc: "计算", manual: "手动" };

  /* 项目详情的横向 SOP 视图需要几个新钩子（选中态 / 节点卡容器）。
   * 原型 prototype.html 是构建产物不能手改，样式在这里注入——全部挂 .sf-flow / .sf-node 前缀，不污染原型。 */
  const sfStyle = document.createElement("style");
  sfStyle.textContent = `
    .sf-flow .mp-row { row-gap:7px; }
    .sf-flow .mp-label { font-size:11.5px; white-space:nowrap; }
    .sf-flow .mp-dot { width:17px; height:17px; font-size:10px; }
    .sf-flow .mp-step { gap:5px; }
    .sf-flow .mp-step.active .mp-dot { width:19px; height:19px; }
    .sf-flow .mp-line { flex:0 1 12px; margin:0 5px; min-width:6px; }
    .sf-flow .mp-pre { margin-right:0; }
    .sf-flow .mp-row > .sf-br { flex-basis:100%; height:0; }        /* 前置胶囊独占一行，正式 SOP 从下一行起排 */
    .sf-flow .sec-step::after { display:none !important; }            /* 原型的下延 tick 只服务串行步骤条 */
    .sf-flow .sec-step { transition: background .15s, color .15s; }
    .sf-flow .sec-step:hover { background:var(--bg); }
    .sf-flow .sf-cur, .sf-flow .sf-cur:hover { background:var(--primary-100); color:var(--primary-600); font-weight:600; outline:1.5px solid var(--primary-500); outline-offset:1px; }
    .sf-flow .sf-nm { font-size:10px; font-weight:400; color:var(--text-3); margin-left:5px; }
    .sf-flow .sf-cur .sf-nm { color:var(--primary-600); opacity:.8; }
    .sf-flow .mp-step[data-on] .mp-label { color:var(--primary-600); font-weight:700; }
    .sf-flow .mp-step { transition: background .15s; border-radius:999px; padding:3px 7px 3px 3px; margin:-3px -7px -3px -3px; }
    .sf-flow .mp-step:hover { background:var(--bg); }
    .sf-node-card { margin-top:16px; border:1px solid var(--border); border-radius:14px; background:#fff; padding:16px 20px 14px; animation:objIn .18s ease; }
    /* 汇总复核（只读回看）：分组 + 四列表格，形状与原型复核视图一致 */
    .sf-rev { border:1px solid var(--border); border-radius:12px; overflow:hidden; margin-top:12px; }
    .sf-rev-top { display:flex; align-items:center; gap:10px; flex-wrap:wrap; padding:12px 16px; background:var(--bg); border-bottom:1px solid var(--border); }
    .sf-rev-t { font-size:13px; font-weight:700; }
    .sf-rev-s { font-size:11px; color:var(--text-3); margin-top:3px; line-height:1.55; }
    .sf-rev-g + .sf-rev-g { border-top:1px solid var(--border); }
    .sf-rev-gh { display:flex; align-items:center; gap:8px; padding:12px 16px 8px; font-size:12px; font-weight:700; color:var(--text-2); }
    .sf-rev-th, .sf-rev-r { display:grid; grid-template-columns:30px minmax(118px,.9fr) minmax(150px,1.45fr) minmax(112px,1fr); gap:10px 14px; align-items:start; padding:10px 16px; }
    .sf-rev-th { font-size:11px; font-weight:400; color:var(--text-3); border-bottom:1px solid var(--border); }
    .sf-rev-r { border-bottom:1px dashed var(--border); font-size:12px; }
    .sf-rev-r:last-of-type { border-bottom:none; }
    .sf-rev-r:hover { background:#fafbff; }
    .sf-rev-ok { display:inline-grid; place-items:center; width:16px; height:16px; border-radius:5px; background:#ecfdf3; color:#067647; font-size:10px; font-weight:700; }
    .sf-rev-ck { display:inline-grid; place-items:center; width:16px; height:16px; border-radius:5px; border:1px dashed var(--border); color:var(--text-3); font-size:9px; }
    .sf-rev-m { font-size:10px; font-weight:400; border-radius:20px; padding:0 5px; margin-left:4px; white-space:nowrap; }
    .sf-rev-src { border:none; background:none; padding:0; text-align:left; cursor:pointer; font-size:11.5px; line-height:1.55; color:var(--primary-500,#2f6bff); white-space:normal; word-break:break-word; }
    .sf-rev-src:hover { text-decoration:underline; }
    .sf-mini-btn { font-size:10.5px; padding:3px 9px; border:1px solid var(--border); background:#fff; border-radius:6px; cursor:pointer; color:var(--text-2); white-space:nowrap; }
    .sf-mini-btn:hover { background:#f6f8ff; color:var(--primary-600); }
    .sf-nav-btn { font-size:11px; padding:3px 9px; border:1px solid var(--border); background:#fff; border-radius:6px; cursor:pointer; color:var(--text-2); }
    .sf-nav-btn:hover { background:var(--bg); }
    .sf-nav-btn:disabled { opacity:.4; cursor:default; }

    /* ── 项目详情（只读档案）：先留白、再分三层（KPI / 最新进展 / 流程与节点）── */
    .sf-proj { display:flex; flex-direction:column; gap:16px; }
    .sf-proj .kpi-cards { margin:0; gap:0; background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:16px 10px; box-shadow:var(--shadow-sm); }
    .sf-proj .kpi { border:none; box-shadow:none; text-align:center; padding:2px 12px; }
    .sf-proj .kpi .k { font-size:11.5px; }
    .sf-proj .kpi .d { margin-top:4px; line-height:1.5; }
    .sf-now { background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:15px 20px 16px; box-shadow:var(--shadow-sm); }
    .sf-now-head { display:flex; align-items:center; gap:12px; flex-wrap:wrap; }
    .sf-now-ttl { font-size:13px; font-weight:700; }
    .sf-now-meta { display:flex; align-items:center; gap:8px; flex-wrap:wrap; margin-top:10px; }
    .sf-now-chip { font-size:12px; color:var(--text-2); background:var(--bg); border:1px solid var(--border); border-radius:20px; padding:4px 12px; }
    .sf-now-chip b { color:var(--text-1); font-weight:600; }
    .sf-now-act { margin-left:auto; display:flex; gap:8px; align-items:center; }
    .sf-now-sum { margin-top:12px; font-size:12.5px; color:var(--text-2); line-height:1.8; }
    .sf-ghost-btn { font-size:12px; padding:7px 13px; border:1px solid var(--border); background:#fff; border-radius:8px; cursor:pointer; color:var(--text-2); white-space:nowrap; }
    .sf-ghost-btn:hover { background:var(--bg); }
    .sf-flow-card { background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:16px 20px 18px; box-shadow:var(--shadow-sm); }
    .sf-flow-hint { font-size:11.5px; color:var(--text-3); line-height:1.75; margin-top:6px; padding-bottom:13px; border-bottom:1px solid var(--border); }
    .sf-flow .mp-row { row-gap:10px; padding-top:13px; }
    .sf-flow .mp-subrow { margin-top:13px; padding-top:13px; }
    .sf-flow .sec-step { font-size:11.5px; padding:5px 12px; }

    /* ── 项目详情 · 模块页签：SOP 全流程 / 项目信息 / 客户信息 / 附件 / 活动日志 ──
     * 一张卡里五个页签，共用同一条下划线页签条：SOP 看「这条流程走到哪」，
     * 其余四个页签看「这个项目已经沉淀了什么」。页签条压在卡片上边缘（负 margin 吃掉卡片 padding）。 */
    .sf-flow-card { padding-top:0; }
    .sf-tabs { display:flex; align-items:center; gap:2px; margin:0 -20px; padding:0 20px; border-bottom:1px solid var(--border); }
    .sf-tab { position:relative; display:inline-flex; align-items:center; gap:6px; padding:13px 11px 11px; margin-bottom:-1px;
      border:0; border-bottom:2px solid transparent; background:none; cursor:pointer; white-space:nowrap;
      font-family:inherit; font-size:13px; font-weight:600; color:var(--text-2); }
    .sf-tab:hover { color:var(--text-1); }
    .sf-tab.on { color:var(--primary-600); border-bottom-color:var(--primary-500); }
    .sf-tab span { font-size:11px; font-weight:400; color:var(--text-3); }
    .sf-tab.on span { color:var(--primary-600); opacity:.85; }
    .sf-tabs-act { margin-left:auto; padding-left:12px; flex:none; }
    .sf-pane { padding-top:14px; }
    .sf-pane[hidden] { display:none; }
    .sf-pane-hint { font-size:11.5px; color:var(--text-3); line-height:1.75; padding-bottom:12px; border-bottom:1px solid var(--border); }
    .sf-pane-hint b { color:var(--text-2); font-weight:600; }
    .sf-pane-bar { display:flex; align-items:center; gap:10px; margin:12px 0 2px; }
    .sf-pane-bar input { flex:1; min-width:0; height:30px; padding:0 10px; border:1px solid var(--border); border-radius:8px;
      font-family:inherit; font-size:12px; color:var(--text-1); outline:none; }
    .sf-pane-bar input:focus { border-color:var(--primary-500); box-shadow:0 0 0 3px rgba(47,107,255,.10); }
    .sf-pane-bar .n { font-size:11.5px; color:var(--text-3); white-space:nowrap; }
    /* 项目信息：按阶段分组的字段汇总表（字段 / 取值 / 来源 + 记录节点） */
    .sf-info-th, .sf-info-r { display:grid; grid-template-columns:minmax(132px,.85fr) minmax(180px,1.5fr) minmax(168px,1fr);
      gap:10px 14px; align-items:start; padding:9px 16px; }
    .sf-info-th { font-size:11px; font-weight:400; color:var(--text-3); border-bottom:1px solid var(--border); }
    .sf-info-r { border-bottom:1px dashed var(--border); font-size:12px; }
    .sf-info-r:last-child { border-bottom:none; }
    .sf-info-r:hover { background:#fafbff; }
    .sf-info-k { color:var(--text-1); line-height:1.5; }
    .sf-info-v { font-weight:600; color:var(--text-1); line-height:1.55; word-break:break-word; }
    .sf-info-v .u { font-weight:400; color:var(--text-3); font-size:11.5px; }
    .sf-info-s { font-size:11px; color:var(--text-3); line-height:1.6; }
    .sf-info-s b { color:var(--text-2); font-weight:600; }
    .sf-info-x { font-size:10px; color:var(--text-3); background:var(--bg); border:1px solid var(--border);
      border-radius:20px; padding:0 5px; margin-left:4px; white-space:nowrap; }
    /* 客户信息 */
    .sf-cust { display:grid; grid-template-columns:minmax(0,1.02fr) minmax(0,.98fr); gap:14px; }
    .sf-cust-card { border:1px solid var(--border); border-radius:12px; overflow:hidden; }
    .sf-cust-hd { display:flex; align-items:center; gap:8px; padding:11px 16px; background:var(--bg);
      border-bottom:1px solid var(--border); font-size:12.5px; font-weight:700; }
    .sf-cust-hd span { font-size:11px; font-weight:400; color:var(--text-3); }
    .sf-cust-r { display:grid; grid-template-columns:82px minmax(0,1fr); gap:3px 12px; padding:10px 16px; border-bottom:1px dashed var(--border); }
    .sf-cust-r:last-child { border-bottom:none; }
    .sf-cust-r .k { font-size:11.5px; color:var(--text-3); padding-top:1px; }
    .sf-cust-r .v { font-size:12.5px; font-weight:600; color:var(--text-1); line-height:1.55; word-break:break-word; }
    .sf-cust-r .v em { font-style:normal; font-weight:400; color:var(--text-3); font-size:11.5px; }
    .sf-cust-r .s { grid-column:2; font-size:10.5px; color:var(--text-3); line-height:1.5; }
    .sf-cust-r .mono { font-family:ui-monospace,Menlo,monospace; letter-spacing:.03em; }
    .sf-geo { position:relative; height:98px; margin:12px 16px; border-radius:10px; overflow:hidden;
      background:radial-gradient(120% 120% at 20% 8%,#eef4ff,#e8ecf8 55%,#dfe4f2); border:1px solid #e2e6f3; }
    .sf-geo::before { content:""; position:absolute; inset:0; pointer-events:none;
      background-image:linear-gradient(rgba(80,105,180,.10) 1px,transparent 1px),linear-gradient(90deg,rgba(80,105,180,.10) 1px,transparent 1px);
      background-size:22px 22px; }
    .sf-geo-pin { position:absolute; left:50%; top:52%; transform:translate(-50%,-100%); font-size:19px; line-height:1;
      filter:drop-shadow(0 4px 6px rgba(20,30,80,.28)); }
    .sf-geo-cap { position:absolute; left:9px; bottom:8px; font-size:10px; color:#3c4a7a; background:rgba(255,255,255,.82);
      border-radius:5px; padding:2px 7px; }
    /* 附件 */
    .sf-chips { display:flex; gap:6px; flex-wrap:wrap; margin:12px 0 10px; }
    .sf-chip { font-size:11.5px; padding:4px 11px; border:1px solid var(--border); background:#fff; border-radius:20px;
      cursor:pointer; color:var(--text-2); font-family:inherit; }
    .sf-chip:hover { background:var(--bg); }
    .sf-chip.on { background:#eef0fb; border-color:#c9d2f7; color:var(--primary-600); font-weight:600; }
    .sf-files-th, .sf-files-r { display:grid; grid-template-columns:minmax(0,1.75fr) 62px minmax(0,1fr) minmax(0,1.15fr) 96px;
      gap:10px; align-items:center; padding:9px 16px; }
    .sf-files-th { font-size:11px; color:var(--text-3); border-bottom:1px solid var(--border); }
    .sf-files-r { font-size:12px; border-bottom:1px dashed var(--border); }
    .sf-files-r:last-child { border-bottom:none; }
    .sf-files-r:hover { background:#fafbff; }
    .sf-fname { display:flex; align-items:center; gap:7px; min-width:0; }
    .sf-fname .t { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-weight:600; color:var(--text-1); }
    .sf-ftype { font-size:10.5px; color:var(--text-3); }
    .sf-fnode, .sf-fsrc { font-size:11px; color:var(--text-3); min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .sf-fact { text-align:right; }
    .sf-fact .sf-mini-btn + .sf-mini-btn { margin-left:5px; }
    /* 活动日志 */
    .sf-log-r { display:grid; grid-template-columns:54px 22px minmax(0,1fr); gap:2px 10px; padding:11px 16px;
      border-bottom:1px dashed var(--border); }
    .sf-log-r:last-child { border-bottom:none; }
    .sf-log-r:hover { background:#fafbff; }
    .sf-log-d { font-size:11px; color:var(--text-3); font-variant-numeric:tabular-nums; padding-top:3px; }
    .sf-log-i { width:22px; height:22px; border-radius:50%; display:grid; place-items:center; font-size:11px;
      background:var(--bg); border:1px solid var(--border); }
    .sf-log-t { font-size:12.5px; font-weight:600; color:var(--text-1); line-height:1.45; }
    .sf-log-b { font-size:11.5px; color:var(--text-2); line-height:1.6; margin-top:3px; }
    .sf-log-m { font-size:10.5px; color:var(--text-3); margin-top:4px; }
    @media (max-width: 1200px) {
      .sf-cust { grid-template-columns:minmax(0,1fr); }
      .sf-info-th, .sf-info-r { grid-template-columns:minmax(120px,.8fr) minmax(150px,1.4fr) minmax(140px,1fr); }
      .sf-files-th, .sf-files-r { grid-template-columns:minmax(0,1.6fr) 56px minmax(0,.9fr) 84px; }
      .sf-files-th > :nth-child(4), .sf-files-r > :nth-child(4) { display:none; }   /* 窄屏先收「来源」列 */
    }

    /* ── 冷启动首页增强（body.sf-cold-home，10 角色全覆盖）——样式全部 sf- 前缀，不污染原型 ── */
    .sf-cold-home .ov-greet { display:none; }                                    /* 问候句由 Hero 承担 */
    .sf-cold-home .ov-grid { grid-template-columns:minmax(0,1.72fr) minmax(0,1fr); }
    .sf-cold-home .ws-head { padding:6px 24px 5px; }                             /* 头部两行压紧，把高度让给内容 */
    .sf-cold-home .ws-body:has(> #ovGreet) { gap:9px; padding:12px 24px 10px; }  /* 只收紧总览，办理页表单间距不动 */
    .sf-cold-home .kpi-cards { gap:0; background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:6px 4px; box-shadow:var(--shadow-sm); margin-bottom:10px; }
    .sf-cold-home .kpi { border:none; box-shadow:none; text-align:center; padding:2px 10px; }
    .sf-cold-home .kpi .v { font-size:20px; margin:1px 0 0; }
    .sf-cold-home .kpi + .kpi { border-left:1px solid #f0f0f3; }
    /* Hero 深色科技卡 */
    .sf-hero { position:relative; height:clamp(150px,19vh,200px); border-radius:16px; overflow:hidden; display:flex; align-items:center; padding:0 24px; gap:18px;
      background:radial-gradient(120% 160% at 12% 0%,#2b2a6b 0%,#171a3d 45%,#0e1130 100%);
      box-shadow:0 10px 30px -12px rgba(20,20,70,.55), 0 0 0 1px rgba(255,255,255,.06) inset; margin-bottom:10px; }
    .sf-hero::before { content:""; position:absolute; inset:0; pointer-events:none;
      background-image:linear-gradient(rgba(255,255,255,.055) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.055) 1px,transparent 1px);
      background-size:34px 34px;
      mask-image:radial-gradient(120% 120% at 75% 40%,#000 20%,transparent 78%);
      -webkit-mask-image:radial-gradient(120% 120% at 75% 40%,#000 20%,transparent 78%); }
    .sf-hero::after { content:""; position:absolute; width:340px; height:340px; right:-60px; top:-140px; border-radius:50%; pointer-events:none;
      background:radial-gradient(circle,rgba(124,92,255,.45),transparent 65%); filter:blur(6px); }
    .sf-glow2 { position:absolute; width:260px; height:260px; left:120px; bottom:-190px; border-radius:50%; pointer-events:none;
      background:radial-gradient(circle,rgba(68,97,232,.55),transparent 65%); filter:blur(8px); }
    .sf-beam { position:absolute; top:-45%; left:30%; width:170px; height:190%; transform:rotate(16deg); pointer-events:none;
      background:linear-gradient(90deg,transparent,rgba(124,92,255,.22) 45%,rgba(94,234,212,.12) 60%,transparent); filter:blur(10px); }
    .sf-hero-l { position:relative; z-index:2; flex:1; min-width:0; }
    .sf-eyebrow { display:inline-flex; align-items:center; gap:7px; font-size:10.5px; letter-spacing:.09em; color:#a9b4ff; font-weight:600; }
    .sf-eyebrow b { color:#cdd6ff; }
    .sf-eyebrow em { font-style:normal; color:#5eead4; }
    .sf-pulse { width:6px; height:6px; border-radius:50%; background:#5eead4; box-shadow:0 0 0 4px rgba(94,234,212,.18); display:block; }
    .sf-hero h1 { margin:7px 0 0; font-size:23px; line-height:1.2; font-weight:700; letter-spacing:-.025em; color:#fff; }
    .sf-hero h1 b { background:linear-gradient(92deg,#8ab4ff,#b39cff 55%,#5eead4); -webkit-background-clip:text; background-clip:text; color:transparent; font-weight:800; }
    .sf-hero p { margin:5px 0 0; font-size:12px; color:#a6adcf; line-height:1.55; max-width:460px; }
    .sf-hero p i { font-style:normal; color:#d8def8; font-weight:600; }
    .sf-hero-tags { display:flex; gap:6px; margin-top:9px; flex-wrap:wrap; }
    .sf-htag { display:inline-flex; align-items:center; gap:5px; font-size:10px; font-weight:600; color:#c9d2ff;
      background:rgba(255,255,255,.07); border:1px solid rgba(255,255,255,.13); border-radius:999px; padding:3px 9px; }
    .sf-htag b { color:#fff; font-weight:700; }
    .sf-htag .d { width:4px; height:4px; border-radius:50%; background:#5eead4; }
    .sf-hero-r { position:relative; z-index:2; flex:none; width:176px; height:clamp(126px,15.5vh,156px); display:grid; place-items:center; }
    .sf-hero-r svg { width:100%; height:100%; }
    .sf-ring-txt { position:absolute; text-align:center; pointer-events:none; }
    .sf-ring-txt .n { font-size:23px; font-weight:800; line-height:1; color:#fff; letter-spacing:-.03em; font-variant-numeric:tabular-nums; }
    .sf-ring-txt .n small { font-size:12px; color:#8b94bd; font-weight:600; }
    .sf-ring-txt .s { font-size:9.5px; color:#9aa3ca; margin-top:4px; letter-spacing:.04em; }
    /* 能力条 */
    .sf-caps { display:grid; grid-template-columns:repeat(3,1fr); gap:8px; margin-bottom:10px; }
    .sf-cap { display:flex; align-items:center; gap:9px; background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:7px 11px; box-shadow:var(--shadow-sm); }
    .sf-cap .ic { flex:none; width:24px; height:24px; border-radius:8px; display:grid; place-items:center; font-size:12px;
      background:linear-gradient(135deg,#eef4ff,#f2eeff); color:var(--primary-600); border:1px solid #e3e9ff; }
    .sf-cap .t { font-size:11px; font-weight:700; line-height:1.25; }
    .sf-cap .d { font-size:9.5px; color:var(--text-3); margin-top:1px; line-height:1.35; }
    .sf-cap .d b { color:var(--primary-600); font-weight:700; }
    /* 左栏「AI 今日判断」 */
    .sf-rail-note { background:linear-gradient(150deg,#f4f6ff,#fbf9ff); border:1px solid #e4e9ff; border-radius:11px; padding:10px 11px; font-size:10.5px; line-height:1.65; color:var(--text-2); }
    .sf-rail-note b { color:#1e2f6e; font-weight:700; }
    .sf-rail-note .hd { display:flex; align-items:center; gap:5px; font-size:10px; font-weight:700; color:#6a58bd; margin-bottom:4px; letter-spacing:.02em; }
    /* 快速开始 6 卡：瓦片化 3×2，前两张 hot */
    .sf-cold-home .qa-grid { grid-template-columns:repeat(3,1fr); gap:8px; }
    .sf-cold-home .ws-body:has(> #ovGreet) .ov-card { padding:11px 14px; }
    .sf-cold-home .ws-body:has(> #ovGreet) .ov-card h3 { margin-bottom:8px; }
    .sf-cold-home .qa { display:flex; flex-direction:column; align-items:flex-start; justify-content:center; gap:0; min-height:clamp(84px,10vh,104px); padding:8px 12px; position:relative; overflow:hidden; }
    .sf-cold-home .qa br { display:none; }
    .sf-cold-home .qa .q-t, .sf-cold-home .qa .q-s { display:block; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:100%; }
    .sf-cold-home .qa > span:last-child { margin-top:6px; min-width:0; width:100%; }
    .sf-cold-home .qa .q-t { font-size:12px; font-weight:600; line-height:1.25; }
    .sf-cold-home .qa .q-s { font-size:10px; color:var(--text-3); margin-top:2px; line-height:1.4; }
    .sf-cold-home .qa::after { content:""; position:absolute; right:-18px; top:-18px; width:56px; height:56px; border-radius:50%; pointer-events:none;
      background:radial-gradient(circle,rgba(68,97,232,.10),transparent 70%); }
    .sf-cold-home .qa .q-ico { width:26px; height:26px; border-radius:8px; background:#fff; border:1px solid var(--border); display:grid; place-items:center; font-size:13px; box-shadow:0 1px 2px rgba(0,0,0,.03); }
    .sf-cold-home .qa:hover { background:#f0f3ff; }
    .sf-cold-home .qa:nth-child(-n+2) { background:linear-gradient(150deg,#f4f7ff,#ffffff 70%); border-color:#dfe6ff; }
    .sf-cold-home .qa:nth-child(-n+2):hover { background:#eef2ff; }
    .sf-cold-home .qa:nth-child(-n+2) .q-ico { background:linear-gradient(135deg,#eef4ff,#f4efff); border-color:#dfe5ff; }
    .sf-cold-home .qa:nth-child(-n+2)::after { background:radial-gradient(circle,rgba(124,92,255,.18),transparent 70%); }
    .sf-cold-home .qa:nth-child(-n+2) .q-t { color:#1e2f6e; }
    /* Agent 的两种工作方式：双块 */
    .sf-way { background:var(--bg); border-radius:11px; padding:8px 11px; margin-top:7px; }
    .sf-way .wt { font-size:11.5px; font-weight:700; display:flex; align-items:center; gap:6px; color:var(--text-1); }
    .sf-way .wt .dot { width:5px; height:5px; border-radius:50%; background:var(--primary-500); flex:none; }
    .sf-way .wd { font-size:10.5px; color:var(--text-3); line-height:1.5; margin-top:2px; }
    .sf-way .wd b { color:var(--text-1); font-weight:600; }
    .sf-way-note { font-size:9.5px; color:var(--text-4); line-height:1.5; margin-top:7px; }
    /* 高屏（≥820px 高）：内容自然高度不变，整组垂直居中（auto margin 在空间不足时自动归零，
     * 不会像 justify-content:center 那样把顶部内容裁掉） */
    @media (min-height: 820px) {
      .sf-cold-home .ws-body:has(> #ovGreet) { display:flex; flex-direction:column; }
      .sf-cold-home .ws-body:has(> #ovGreet) > * { width:100%; }   /* flex 子项会被 auto margin 收成内容宽，这里强制铺满 */
      .sf-cold-home .ws-body:has(> #ovGreet) > .sf-hero-host { margin-top:auto; }
      .sf-cold-home .ws-body:has(> #ovGreet) > .ov-grid { margin-bottom:auto; }
    }
    /* 矮窗口（≤760px 高，如 1280×720）：再压一档，保证冷启动首页不出滚动条 */
    @media (max-height: 760px) {
      .sf-cold-home .ws-body:has(> #ovGreet) { gap:8px; padding:10px 22px 6px; }
      .sf-cold-home .ws-head { padding:5px 22px 4px; }
      .sf-hero { height:116px; padding:0 20px; gap:14px; margin-bottom:8px; }
      .sf-hero h1 { font-size:19px; margin-top:4px; }
      .sf-hero p { font-size:11px; margin-top:4px; line-height:1.45; }
      .sf-hero-tags { margin-top:7px; gap:5px; }
      .sf-htag { font-size:9.5px; padding:2px 8px; }
      .sf-hero-r { width:140px; height:100px; }
      .sf-caps { gap:7px; margin-bottom:8px; }
      .sf-cap { padding:4px 9px; gap:7px; }
      .sf-cap .ic { width:21px; height:21px; border-radius:7px; font-size:11px; }
      .sf-cap .t { font-size:10.5px; }
      .sf-cap .d { font-size:9px; }
      .sf-cold-home .kpi-cards { padding:3px 4px; margin-bottom:8px; }
      .sf-cold-home .kpi .v { font-size:17px; }
      .sf-cold-home .ws-body:has(> #ovGreet) .ov-card { padding:9px 12px; }
      .sf-cold-home .ws-body:has(> #ovGreet) .ov-card h3 { margin-bottom:6px; }
      .sf-cold-home .qa-grid { gap:7px; }
      .sf-cold-home .qa { min-height:68px; padding:6px 10px; }
      .sf-cold-home .qa .q-ico { width:23px; height:23px; font-size:12px; }
      .sf-cold-home .qa .q-t { font-size:11.5px; }
      .sf-cold-home .qa .q-s { font-size:9.5px; }
      .sf-cold-home .qa > span:last-child { margin-top:5px; }
      .sf-way { padding:6px 10px; margin-top:5px; }
      .sf-way .wd { font-size:10px; line-height:1.45; }
      .sf-way-note { margin-top:6px; }
    }
  `;
  document.head.appendChild(sfStyle);

  function say(html) {
    if (typeof addAgent === "function") addAgent("sop", '<p class="agent-msg">' + html + "</p>");
  }
  async function jget(url) { const r = await fetch(url); if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); }
  async function jpost(url, body) {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
    if (!r.ok) throw new Error("HTTP " + r.status);
    return r.json();
  }
  function markDone(card) {
    const t = card.querySelector(".stall-title");
    if (t) t.classList.add("done");
    card.style.opacity = ".55";
    card.onclick = null;
  }

  /* 卡片 → 后端引擎子任务 key 的映射：
   * data-sftask 卡即子任务本身；data-sfopen 表单入口卡对应其任务；
   * 原型既有 data-task 卡映射到阶段内本角色任务；visit 等非 SOP 卡不挂引擎任务（保持常显）。 */
  const KIND2TASK = {
    lead: "lead", convert: "convert",
    intake: "ic.submit", quote: "quote.generate",
    survey: "survey.result", assess: "assess.solution",
  };
  function taskOfCard(c) {
    if (c.dataset.sftask) return c.dataset.sftask;
    if (c.dataset.sfopen) return KIND2TASK[c.dataset.sfopen] || null;
    if (c.dataset.task) return KIND2TASK[c.dataset.task] || null;
    return null;
  }

  /* ---------- 0. 项目查看（冷启动看板）：与我相关的项目 → 最新进展 + 全部节点信息 ----------
   * 相关性口径：由我录入线索，或转商机时我为负责人。流转主体是项目，不是我手上的单个任务，
   * 因此项目推进到他人环节时，我仍从这里进入项目查看进展、催办。
   * 视觉全部复用原型既有类（kpi / dash-card / mini-pipeline / sec-step / tag），不新增原型样式。 */
  const NODE_STATE_TXT = { done: "办结", active: "进行", pending: "待启" };   /* 兼容：供外部/调试读取 */


  function projRow(p) {
    const badge = p.waiting_me
      ? '<span class="tag" style="background:#fdecec; color:#b42318;">等待我处理</span>'
      : (p.done ? '<span class="tag" style="background:#ecfdf3; color:#067647;">已签约</span>' : "");
    const src = p.live
      ? '<span class="tag" style="background:#e8f4ff; color:#175cd3;">引擎实时</span>'
      : '<span class="tag" style="background:var(--bg); color:var(--text-3);">演示项目</span>';
    return `
      <div data-proj="${p.id}" style="display:flex; gap:12px; align-items:flex-start; padding:12px 8px; border-bottom:1px solid var(--border); cursor:pointer; border-radius:10px; transition:background .15s;"
           onmouseover="this.style.background='#fafbff'" onmouseout="this.style.background='transparent'">
        <div style="width:38px; height:38px; border-radius:10px; background:var(--primary-100); display:grid; place-items:center; font-size:17px; flex-shrink:0;">🏗</div>
        <div style="min-width:0; flex:1;">
          <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
            <span style="font-weight:600; font-size:13px;">${esc0(p.name)}</span>
            <span class="tag tag-node">${esc0(p.stage)}</span>
            ${src}
            ${badge}
          </div>
          <div style="font-size:11.5px; color:var(--text-2); margin-top:4px; line-height:1.6;">${esc0(p.summary)}</div>
          <div style="display:flex; gap:12px; flex-wrap:wrap; font-size:11px; color:var(--text-3); margin-top:6px;">
            <span>👤 <b style="color:var(--text-2);">${esc0(p.current_task)}</b> · ${esc0(p.current_owner)}</span>
            <span>🔗 ${esc0(p.related)}</span>
            <span>⏱ ${esc0(p.updated)}</span>
          </div>
        </div>
        <div style="color:var(--text-3); flex-shrink:0; align-self:center;">›</div>
      </div>`;
  }

  /* ---------- SOP 横向流水线：阶段横排 + 本阶段节点链 + 一次一张节点确认卡 ----------
   * 为什么横着放：SOP 是一条往前走的流程，横排才看得出「走到哪、剩几步」；
   * 竖排列表把 21 个节点摊成一列，流程形状就丢了。确认动作按卡片逐张办理。 */
  const STAGE_NO = /^\d{1,2}\s*/;

  function stageGroups(d) {
    const out = [];
    (d.timeline || []).forEach((t) => {
      let g = out[out.length - 1];
      if (!g || g.stage !== t.stage) {
        const pre = /^前置/.test(t.stage);
        const m = t.stage.match(/^\d{1,2}/);
        g = { stage: t.stage, pre, no: m ? m[0] : "", name: t.stage.replace(STAGE_NO, ""), nodes: [] };
        out.push(g);
      }
      g.nodes.push(t);
    });
    return out;
  }
  function stageState(g) {
    if (g.nodes.some((n) => n.status === "active")) return "active";
    if (g.nodes.every((n) => n.status === "done")) return "done";
    return "todo";
  }

  function stageBarHtml(groups, curKey) {
    const pre = groups.find((g) => g.pre);
    const mains = groups.filter((g) => !g.pre);
    let html = "";
    if (pre) {
      const inner = pre.nodes.map((n, i) => {
        const cls = n.status === "done" ? "done" : n.status === "active" ? "active" : "";
        const dot = n.status === "done" ? "✓" : n.status === "active" ? "●" : i + 1;
        return `<span class="mp-step ${cls}" data-node="${esc0(n.key)}" data-stage="${esc0(pre.stage)}" style="cursor:pointer;" title="${esc0(n.label)} · ${esc0(n.owner)}">
            <span class="mp-dot" style="width:16px; height:16px; font-size:10px;">${dot}</span>
            <span class="mp-label">${esc0(n.label)}</span></span>` +
          (i < pre.nodes.length - 1 ? '<span class="mp-line pre" style="flex:0 0 10px; margin:0 5px;"></span>' : "");
      }).join("");
      html += `<div class="mp-pre" title="转商机后开启正式 SOP"><span class="mp-pre-cap">前置</span>${inner}</div><div class="mp-line pre"></div><div class="sf-br"></div>`;
    }
    html += mains.map((g, i) => {
      const st = stageState(g);
      const cls = st === "done" ? "done" : st === "active" ? "active" : "";
      const dot = st === "done" ? "✓" : esc0(g.no || String(i + 1));
      const on = g.nodes.some((n) => n.key === curKey) ? " data-on=\"1\"" : "";
      const owner = g.nodes.find((n) => n.status === "active") || g.nodes[0];
      return `<div class="mp-step ${cls}" data-stage="${esc0(g.stage)}"${on} style="cursor:pointer;" title="${esc0(g.stage)} · ${esc0(owner.owner)}">
          <div class="mp-dot">${dot}</div><div class="mp-label">${esc0(g.name)}</div></div>` +
        (i < mains.length - 1 ? '<div class="mp-line"></div>' : "");
    }).join("");
    return `<div class="mp-row">${html}</div>`;
  }

  function chainHtml(g, curKey) {
    const steps = g.nodes.map((n, i) => {
      const done = n.status === "done", act = n.status === "active";
      const cls = done ? "done" : act ? "active" : "";
      const mark = done ? "✓" : act ? "●" : "○";
      const nf = (n.fields || []).length;
      const meta = nf ? (n.preview ? nf + " 项待填" : nf + " 项") : "自动";
      return `<span class="sec-step ${cls}${n.key === curKey ? " sf-cur" : ""}" data-node="${esc0(n.key)}" style="cursor:pointer;" title="${esc0(n.owner)}">
          <i class="sk">${mark}</i>${esc0(n.label)}<span class="sf-nm">${meta}</span></span>` +
        (i < g.nodes.length - 1 ? '<span class="sec-arrow">→</span>' : "");
    }).join("");
    return `<div class="mp-subrow"><span class="sec-cap">${esc0(g.stage)} · ${g.nodes.length} 个节点</span>${steps}</div>`;
  }

  const NODE_STATE = {
    done: ["已办结", "#067647", "#ecfdf3"],
    active: ["进行中", "#175cd3", "#e8f4ff"],
    pending: ["待启动", "#475467", "#eef2f7"],
  };

  function nodeCardHtml(d, curKey) {
    const all = d.timeline || [];
    let i = all.findIndex((t) => t.key === curKey);
    if (i < 0) i = Math.max(0, all.findIndex((t) => t.status === "active"));
    const t = all[i];
    if (!t) return "";
    const st = NODE_STATE[t.status] || NODE_STATE.pending;
    const nf = (t.fields || []).length;
    const body = nf ? reviewHtml(t, d.id) : autoHint(t);
    /* 这里只是项目档案（只读回看）。办理走原型的节点办理页，两者不混：点「去办理」跳过去 */
    const btn = t.status === "active" && isMine(t)
      ? `<button class="btn-solid" data-open="${esc0(t.key)}" style="font-size:12px; padding:7px 14px;">🚀 去办理「${esc0(t.label)}」</button>`
      : "";
    return `
      <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
        <span style="font-size:15.5px; font-weight:700;">${esc0(t.label)}</span>
        <span class="tag" style="background:${st[2]}; color:${st[1]};">${st[0]}</span>
        <span style="font-size:11.5px; color:var(--text-3);">${esc0(t.stage)} · 负责人 ${esc0(t.owner)}</span>
        <span style="margin-left:auto; display:flex; gap:4px; align-items:center; white-space:nowrap;">
          <button class="sf-nav-btn" data-nav="-1" ${i <= 0 ? "disabled" : ""} style="font-size:10.5px; padding:2px 7px;">‹ 上一节点</button>
          <span style="font-size:10.5px; color:var(--text-3); min-width:36px; text-align:center;">${i + 1}/${all.length}</span>
          <button class="sf-nav-btn" data-nav="1" ${i >= all.length - 1 ? "disabled" : ""} style="font-size:10.5px; padding:2px 7px;">下一节点 ›</button>
        </span>
      </div>
      ${t.note ? `<div style="font-size:11.5px; color:var(--text-3); margin:4px 0 0;">${esc0(t.note)}</div>` : ""}
      ${body}
      ${btn ? `<div style="display:flex; justify-content:flex-end; padding-top:10px; border-top:1px solid var(--border); margin-top:10px;">${btn}</div>` : ""}`;
  }

  /* ---------- 节点详情 = 当年这张表单的回显：按来源分组、字段逐项、可看原始单据 ---------- */
  const MODE_STYLE = {
    silent: { t: "静默", bg: "#eef2f7", c: "#475467" },
    suggest: { t: "建议", bg: "#e8f4ff", c: "#175cd3" },
    calc: { t: "计算", bg: "#f4f0ff", c: "#6941c6" },
    manual: { t: "手动", bg: "#fff6ed", c: "#b54708" },
  };
  const KIND_ICO = { ocr: "🪪", record: "🗒", attachment: "📎", rule: "⚙️", manual: "✍️" };

  function fmtVal(f, preview) {
    let v = f.value;
    if (v === null || v === undefined || v === "") {
      return preview
        ? '<span style="color:var(--text-3); font-weight:400;">待填写</span>'
        : '<span style="color:var(--text-3); font-weight:400;">（待补）</span>';
    }
    if (typeof v === "number") v = f.unit === "€/kWh" ? v.toFixed(3) : v.toLocaleString("en-US");
    const unit = f.unit ? `<span style="color:var(--text-3); font-weight:400; font-size:11.5px;"> ${esc0(f.unit)}</span>` : "";
    return `<span style="font-weight:600; font-size:12.5px; color:var(--text-1); word-break:break-word;">${esc0(String(v))}</span>${unit}`;
  }

  function srcPanel(p, fields) {
    if (!p || !p.title) return "";
    return `
      <div class="proj-ex" style="display:none; margin:4px 0 6px; padding:8px 10px; background:#fff; border:1px dashed var(--border); border-radius:7px;">
        <div class="sf-explain" data-explain="1" style="font-size:11px; color:var(--text-2); line-height:1.6; margin-bottom:6px; padding-bottom:6px; border-bottom:1px dashed var(--border);">正在读取预填逻辑…</div>
        <div style="font-size:10.5px; color:var(--text-3); margin-bottom:4px;">
          ${esc0(p.ref_id || "")} · ${p.verdict === "real" ? "原始记录可逐字核对" : (p.verdict === "none" ? "无原始数据" : "规则推导")}
          ${p.confidence != null ? " · 置信 " + p.confidence : ""}
        </div>
        ${(p.excerpt || []).map((line) => `<div style="font-size:11.5px; color:var(--text-2); line-height:1.75; font-family:ui-monospace,Menlo,monospace;">${esc0(line)}</div>`).join("")}
        ${(p.meta || []).length ? `<div style="margin-top:5px; display:flex; flex-wrap:wrap; gap:4px 12px;">${(p.meta || []).map((kv) => `<span style="font-size:10.5px; color:var(--text-3);">${esc0(kv[0])}：${esc0(kv[1])}</span>`).join("")}</div>` : ""}
      </div>`;
  }

  /* 点「溯源」时向 SOP 任务 Agent 问两层：预填逻辑是什么 + 来源是什么。
   * 来源原文由 srcPanel 静态展示，逻辑说明异步取（模型生成，无 key 时降级规则模板）。 */
  async function loadSopExplain(ex, el, taskKey) {
    const host = ex.querySelector("[data-explain]");
    if (!host || host.dataset.loaded) return;
    host.dataset.loaded = "1";
    const sec = el.closest(".sf-rev-g") || el.closest(".rd-sec");
    const row = sec && sec.querySelector(".sf-rev-r");
    const field = el.getAttribute("data-srcfield") ||
      (row && row.children[1] ? row.children[1].textContent.trim() : "");
    if (!field) { host.innerHTML = "<b>预填逻辑</b>：当前节点无字段信息"; return; }
    try {
      const u = "/api/agent/sop/explain?field=" + encodeURIComponent(field) +
        "&task_key=" + encodeURIComponent(taskKey || "") +
        "&role=" + encodeURIComponent(ROLE);
      const r = await fetch(u);
      const d = await r.json();
      if (!d.ok) { host.innerHTML = "<b>预填逻辑</b>：" + esc0(d.error || "暂不可用"); return; }
      const bits = [];
      if (d.logic && d.logic.rule_name) bits.push(esc0(d.logic.rule_name));
      if (d.logic && d.logic.mode_cn) bits.push(esc0(d.logic.mode_cn));
      if (d.source && d.source.ref_id) bits.push(esc0(d.source.ref_id));
      host.innerHTML = "<b>预填逻辑</b> · " +
        esc0(d.channel === "model" ? "SOP Agent 说明" : "规则说明") +
        (bits.length ? '<div style="margin-top:3px">' + bits.join(" · ") + "</div>" : "") +
        '<div style="margin-top:4px; line-height:1.6">' + esc0(d.narrative || "") + "</div>" +
        (d.audit_id ? '<div style="margin-top:4px; font-size:10.5px; opacity:.7">' +
          esc0(d.audit_id) + "</div>" : "");
    } catch (e) {
      host.innerHTML = "<b>预填逻辑</b>：读取失败（" + esc0(String(e)) + "）";
    }
  }

  /* ---------- 节点回看 = 汇总复核：按来源分组 + 四列表格（状态 / 字段 / 取值 / 来源）----------
   * 为什么用表格而不是竖排字段行：核对时是一行一行往下扫，字段与来源必须对齐；
   * 来源点开就是原始单据摘录，整个节点可导出 CSV。这里只有「看」，办理在前面的办理页。 */
  function reviewHtml(t, pid) {
    const fields = t.fields || [];
    const groups = t.groups && t.groups.length ? t.groups : [{ rule: "字段", fields }];
    const cnt = { silent: 0, suggest: 0, calc: 0, manual: 0 };
    fields.forEach((f) => { if (cnt[f.mode] != null) cnt[f.mode]++; });
    const filled = fields.filter((f) => f.value !== null && f.value !== undefined && f.value !== "");
    const prev = !!t.preview;
    const sub = prev
      ? `只读回看 · 共 ${fields.length} 项 · 尚未流转到 ${t.owner}，暂无数据`
      : (t.status === "active"
          ? `审核视图 · 共 ${fields.length} 项 · 已预填 ${filled.length} 项，待 ${t.owner} 提交`
          : `审核视图 · 共 ${fields.length} 项 · 已由 ${t.owner} 提交`);
    const how = prev ? "预计方式" : (t.status === "active" ? "预填方式" : "已用方式");
    const groupHtml = groups.map((g) => {
      const gf = g.fields || [];
      const p = (gf[0] || {}).provenance || {};
      const rows = gf.map((f) => {
        const m = MODE_STYLE[f.mode] || MODE_STYLE.manual;
        const fp = f.provenance || {};
        const hasV = !(f.value === null || f.value === undefined || f.value === "");
        /* 来源点开 = 该项目这条跟进记录的纪要（与办理页点 AI 徽标是同一个抽屉） */
        const srcRef = (fp.rec && pid) ? ' data-src="SF:' + pid + ':rec-' + fp.rec + '" data-srcfield="' + esc0(f.label) + '"' : "";
        const src = fp.title
          ? `<button class="sf-rev-src" data-gsrc="1"${srcRef} title="查看来源：${esc0(fp.title)}">${esc0(fp.title)} ›</button>`
          : `<span style="font-size:10.5px; color:var(--text-3);">${f.mode === "calc" ? "规则引擎计算" : (f.mode === "manual" ? "人工录入" : "无外部来源")}</span>`;
        return `
          <div class="sf-rev-r">
            <span>${hasV ? '<span class="sf-rev-ok">✓</span>' : '<span class="sf-rev-ck">○</span>'}</span>
            <span style="color:var(--text-1); line-height:1.5;">${esc0(f.label)}${f.mode && f.mode !== "silent" ? `<span class="sf-rev-m" style="color:${m.c}; background:${m.bg};">${m.t}</span>` : ""}</span>
            <span style="min-width:0; line-height:1.5;">${fmtVal(f, prev)}</span>
            ${src}
          </div>`;
      }).join("");
      return `
        <div class="sf-rev-g">
          <div class="sf-rev-gh">
            <span>${KIND_ICO[g.kind] || "⚙️"} ${esc0(g.rule)}</span>
            <span style="font-weight:400; color:var(--text-3); font-size:10.5px;">${gf.length} ${g.template ? "项待填" : "项"}</span>
            ${p.title ? `<button class="sf-rev-src" data-gsrc="1" style="margin-left:auto; max-width:50%;">原文 ›</button>` : ""}
          </div>
          <div class="sf-rev-tb">
            <div class="sf-rev-th"><span>状态</span><span>字段</span><span>取值</span><span>来源</span></div>
            ${rows}
          </div>
          ${srcPanel(p, gf)}
        </div>`;
    }).join("");
    const hint = prev
      ? `<div style="margin:9px 12px 2px; padding:7px 10px; background:var(--bg); border:1px dashed var(--border); border-radius:8px; font-size:11px; color:var(--text-3); line-height:1.6;">
           ⓘ 该节点尚未流转到 ${esc0(t.owner)} 手上，表单还没有任何数据。这里只说明这张表单会收集哪些信息、每项预计由什么方式产生。
         </div>`
      : "";
    return `
      <div class="sf-rev">
        <div class="sf-rev-top">
          <div style="min-width:0;">
            <div class="sf-rev-t">📋 汇总复核</div>
            <div class="sf-rev-s">${sub} · ${how}：静默 ${cnt.silent} / 建议 ${cnt.suggest} / 计算 ${cnt.calc} / 手动 ${cnt.manual}</div>
          </div>
          <span style="margin-left:auto; display:flex; gap:6px; white-space:nowrap;">
            ${(fields.length && !prev) ? `<button class="sf-mini-btn" data-dl="node">⬇ 下载本节点数据</button>` : ""}
          </span>
        </div>
        ${hint}
        ${groupHtml}
      </div>`;
  }

  /* ---------- 导出：节点 / 整个项目（CSV，Excel 可直接打开；带 BOM 防中文乱码） ---------- */
  function csvCell(v) {
    const s = String(v === null || v === undefined ? "" : v);
    return /[",\n\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }
  function downloadCsv(name, rows) {
    const txt = "\ufeff" + rows.map((r) => r.map(csvCell).join(",")).join("\r\n");
    const blob = new Blob([txt], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
  }
  const NODE_STATE_CN = { done: "已办结", active: "进行中（待提交）", pending: "未流转（无数据）" };
  function nodeRows(d, t) {
    const rows = [
      ["客户", d.customer || d.name, "项目", d.name, "节点", t.label],
      ["阶段", t.stage, "负责人", t.owner, "节点状态", NODE_STATE_CN[t.status] || t.status],
      ["导出时间", new Date().toLocaleString("zh-CN"), "", "", "", ""],
      [],
      ["分组", "字段", "取值", "单位", "产生方式", "来源", "来源编号"],
    ];
    const groups = t.groups && t.groups.length ? t.groups : [{ rule: "字段", fields: t.fields || [] }];
    groups.forEach((g) => {
      (g.fields || []).forEach((f) => {
        const p = f.provenance || {};
        rows.push([
          g.rule || "", f.label || "",
          f.value === null || f.value === undefined || f.value === "" ? (t.preview ? "待填写" : "（空）") : f.value,
          f.unit || "",
          MODE_TXT[f.mode] || f.mode || "",
          p.title || (f.mode === "calc" ? "规则引擎计算" : "人工录入"),
          p.ref_id || "",
        ]);
      });
    });
    return rows;
  }
  function safeName(s) { return String(s || "").replace(/[\\/:*?"<>|\s]+/g, "_").slice(0, 60); }
  function downloadNode(d, t) {
    downloadCsv(safeName((d.customer || d.name) + "-" + t.label) + ".csv", nodeRows(d, t));
    if (typeof toast === "function") toast("⬇️", "已导出「" + t.label + "」的节点数据（CSV）");
  }
  function downloadProject(d) {
    const rows = [["项目", d.name, "客户", d.customer || "", "当前阶段", d.stage, "导出时间", new Date().toLocaleString("zh-CN")], []];
    (d.timeline || []).forEach((t) => {
      const gs = t.groups && t.groups.length ? t.groups : [{ rule: "", fields: t.fields || [] }];
      gs.forEach((g) => (g.fields || []).forEach((f) => {
        const p = f.provenance || {};
        rows.push([
          t.stage, t.label, NODE_STATE_CN[t.status] || t.status, t.owner,
          g.rule || "", f.label || "",
          f.value === null || f.value === undefined || f.value === "" ? (t.preview ? "待填写" : "（空）") : f.value,
          f.unit || "", MODE_TXT[f.mode] || f.mode || "", p.title || "", p.ref_id || "",
        ]);
      }));
    });
    downloadCsv(safeName((d.customer || d.name) + "-全流程节点") + ".csv",
      [["阶段", "节点", "节点状态", "负责人", "分组", "字段", "取值", "单位", "产生方式", "来源", "来源编号"]].concat(rows.slice(2)));
    if (typeof toast === "function") toast("⬇️", "已导出项目全流程节点数据（CSV）");
  }

  function autoHint(t) {
    if (t.status === "pending") return "";
    return `<div class="rec-detail" style="display:block;"><div class="rd-pt">系统自动办理（分配/认领类动作），无表单字段。</div></div>`;
  }

  /* 渲染横向流水线 + 节点确认卡，并绑定全部交互（阶段切换 / 节点选中 / 翻页 / 原文 / 确认办结） */
  function renderFlow(d, curKey) {
    const box = document.getElementById("sopFlow");
    if (!box) return;
    const gs = stageGroups(d);
    let g = gs.find((x) => x.nodes.some((n) => n.key === curKey));
    if (!g) g = gs.find((x) => x.nodes.some((n) => n.status === "active")) || gs[gs.length - 1];
    if (!curKey) {
      const pick = g.nodes.find((n) => n.status === "active") ||
                   g.nodes.filter((n) => n.status === "done").pop() || g.nodes[0];
      curKey = pick.key;
    }
    box.innerHTML = `
      <div class="mini-pipeline sf-flow" style="margin:0; border:none; padding:2px 0 0; background:transparent;">
        ${stageBarHtml(gs, curKey)}
        ${chainHtml(g, curKey)}
      </div>
      <div class="sf-node-card" id="nodeCard">${nodeCardHtml(d, curKey)}</div>`;
    box.querySelectorAll(".mp-row [data-stage]").forEach((el) => {
      el.onclick = () => {
        const g2 = gs.find((x) => x.stage === el.dataset.stage);
        if (!g2) return;
        const pick = g2.nodes.find((n) => n.status === "active") ||
                     g2.nodes.filter((n) => n.status === "done").pop() || g2.nodes[0];
        renderFlow(d, pick.key);
      };
    });
    box.querySelectorAll("[data-node]").forEach((el) => {
      el.addEventListener("click", (e) => { e.stopPropagation(); renderFlow(d, el.dataset.node); });
    });
    box.querySelectorAll("#nodeCard [data-nav]").forEach((el) => {
      el.onclick = () => {
        const all = d.timeline || [];
        const i = all.findIndex((t) => t.key === curKey);
        const j = Math.min(all.length - 1, Math.max(0, i + Number(el.dataset.nav)));
        if (all[j] && j !== i) renderFlow(d, all[j].key);
      };
    });
    box.querySelectorAll("#nodeCard [data-gsrc]").forEach((el) => {
      el.onclick = (e) => {
        e.stopPropagation();
        const srcId = el.getAttribute("data-src");
        if (srcId) {
          registerRecords(d);                 /* 档案页也落到这个项目的那条跟进记录 */
          const open = window.openSrcOrJump || window.openSrc;
          if (typeof open === "function") { open(srcId, el.getAttribute("data-srcfield") || ""); return; }
        }
        const sec = el.closest(".sf-rev-g") || el.closest(".rd-sec");
        const ex = sec && sec.querySelector(".proj-ex");
        if (ex) {
          const show = ex.style.display === "none";
          ex.style.display = show ? "block" : "none";
          if (show) loadSopExplain(ex, el, curKey);
        }
      };
    });
    /* 下载本节点数据：只读回看里每个已流转节点都能导出一份（CSV，Excel 直接开） */
    const dl = box.querySelector("#nodeCard [data-dl]");
    if (dl) dl.onclick = () => {
      const t = (d.timeline || []).find((x) => x.key === curKey);
      if (t) downloadNode(d, t);
    };
    /* 去办理：跳到该节点的原型办理页（表单页），办完回到这里看进展 */
    const op = box.querySelector("#nodeCard [data-open]");
    if (op) op.onclick = () => {
      const node = (d.timeline || []).find((x) => x.key === op.dataset.open);
      if (node) openSopNode(d, node, { backToProject: true });
    };
  }

  /* 项目详情整体渲染（顶部 KPI + 进展条 + 横向流水线区）。与 openProject 拆开：
   * 演示项目确认办结后在内存副本上推进并重渲染，不重新拉接口（后端 CANNED 数据保持不变） */
  /* ==================================================================
   * 项目详情：SOP 全流程之外的四个「沉淀」页签
   *   项目信息 = 所有已流转节点填过的字段（按字段去重，取最新值）
   *   客户信息 = 客户主数据 5 项 + 客户地址 3 项
   *   附件     = 全流程上传类字段已归档的文件 + 跟进记录里的往来附件
   *   活动日志 = 节点流转 / 客户往来 / 文档归档，按时间倒序
   * 数据全部来自同一个 /api/projects/{pid}（timeline + records + customer_profile），不新增请求：
   * 四个页签只是「同一份事实的四种切法」，谁都不另存一份数据。
   * ================================================================== */

  const hasVal = (f) => !(f.value === null || f.value === undefined || f.value === "" ||
    (Array.isArray(f.value) && !f.value.length));

  /* 项目信息：按字段去重。审核/复核类节点会把上游字段原样再带一遍（初步沟通 29 项 → 审核 33 项），
   * 不去重就是一屏三份同样的数据；去重后保留最新一次的值，并记下这个字段在几个节点里填过。 */
  function collectInfo(d) {
    const map = new Map();
    let filledNodes = 0, empty = 0;
    (d.timeline || []).forEach((t) => {
      if (t.preview) return;
      if ((t.fields || []).length) filledNodes++;
      (t.fields || []).forEach((f) => {
        if (!hasVal(f)) { empty++; return; }
        const key = f.field || f.label;
        const prev = map.get(key);
        map.set(key, {
          key, label: f.label || key, field: f.field,
          value: f.value, unit: f.unit || "", mode: f.mode, type: f.type,
          prov: f.provenance || null,
          node: t.label, stage: t.stage,
          count: prev ? prev.count + 1 : 1,
          firstNode: prev ? prev.firstNode : t.label,
        });
      });
    });
    const rows = [...map.values()];
    const groups = [];
    rows.forEach((r) => {
      let g = groups.find((x) => x.stage === r.stage);
      if (!g) groups.push(g = { stage: r.stage, rows: [] });
      g.rows.push(r);
    });
    return { rows, groups, filledNodes, empty };
  }

  function infoRowHtml(r, pid) {
    const p = r.prov || {};
    const srcRef = (p.rec && pid) ? ` data-src="SF:${pid}:rec-${p.rec}" data-srcfield="${esc0(r.label)}"` : "";
    const src = p.title
      ? `<button class="sf-rev-src" data-gsrc="1"${srcRef} title="查看来源：${esc0(p.title)}">${esc0(p.title)} ›</button>`
      : `<span>${r.mode === "calc" ? "规则引擎计算" : (r.mode === "manual" ? "人工录入" : "无外部来源")}</span>`;
    let v = Array.isArray(r.value) ? r.value.join("、") : r.value;
    const unit = r.unit ? ` <span class="u">${esc0(r.unit)}</span>` : "";
    const hay = (r.label + " " + r.node + " " + String(v)).toLowerCase();
    return `
      <div class="sf-info-r" data-f="${esc0(hay)}">
        <span class="sf-info-k">${esc0(r.label)}${r.count > 1 ? `<span class="sf-info-x" title="在 ${r.count} 个节点里填过（${esc0(r.firstNode)} 起），这里取最新一次">×${r.count}</span>` : ""}</span>
        <span class="sf-info-v">${esc0(String(v))}${unit}</span>
        <span class="sf-info-s"><b>${esc0(r.node)}</b><div>${src}</div></span>
      </div>`;
  }

  function paneInfoHtml(d, info) {
    const groupsHtml = info.groups.map((g) => `
      <div class="sf-rev-g">
        <div class="sf-rev-gh">
          <span>${esc0(g.stage)}</span>
          <span style="font-weight:400; color:var(--text-3); font-size:10.5px;">${g.rows.length} 项</span>
        </div>
        <div class="sf-info-th"><span>字段</span><span>取值（最新一次）</span><span>来源 · 记录节点</span></div>
        ${g.rows.map((r) => infoRowHtml(r, d.id)).join("")}
      </div>`).join("");
    return `
      <div class="sf-pane-hint">汇总口径：把 <b>${info.filledNodes}</b> 个已流转节点里填过的字段按「字段」去重，取<b>最新一次</b>的值；<span class="sf-info-x">×N</span> 表示这个字段在 N 个节点里填过（审核类节点会原样带上游字段，不去重就是一屏三份）。共 <b>${info.rows.length}</b> 项有值，另有 ${info.empty} 项在节点内未填。</div>
      <div class="sf-pane-bar">
        <input id="sfInfoQ" placeholder="搜字段名 / 取值 / 节点…">
        <span class="n" id="sfInfoCnt">共 ${info.rows.length} 项</span>
      </div>
      <div class="sf-rev" id="sfInfoBox">${groupsHtml || '<div style="padding:18px 16px; font-size:12px; color:var(--text-3);">还没有任何节点提交过字段——流程走到第一个节点并办结后，这里会自动汇总。</div>'}</div>`;
  }

  /* 客户信息：后端给 customer_profile 就用它，没有就现场从时间线/项目画像里拼一份等价数据 */
  function custOf(d) {
    const c = d.customer_profile;
    if (c) return c;
    const lead = (d.timeline || []).find((t) => t.key === "lead") || {};
    const fv = (field) => {
      const f = (lead.fields || []).find((x) => x.field === field);
      return f && hasVal(f) ? String(f.value) : "";
    };
    return {
      ctype: "终端客户 · 工商业", name: d.customer || d.name, legal: "",
      vat: "", source: fv("channel"), region: d.region || fv("region"),
      address: d.address || "", geo: (d.site || {}).geo || "", lat: "", lng: "",
      survey: (d.site || {}).survey || "",
      src: { ctype: "CRM 客户主数据", name: "CRM 客户主数据", vat: "CRM 客户主数据",
             source: "录入线索 · 渠道来源", region: "录入线索 · 地区", address: "录入线索 · 项目地址", geo: "卫星测绘" },
    };
  }

  function custRow(k, v, s, mono) {
    if (!v) return "";
    return `<div class="sf-cust-r"><span class="k">${k}</span>` +
      `<span class="v${mono ? " mono" : ""}">${v}</span>` +
      `<span class="s">${s || ""}</span></div>`;
  }

  function paneCustHtml(d) {
    const c = custOf(d);
    const nameV = esc0(c.name) + (c.legal ? ` <em>${esc0(c.legal)}</em>` : "");
    return `
      <div class="sf-pane-hint">客户主数据来自 CRM 客户档案，地址与坐标取自已录入的项目地址（与 📍 定位卡同源）。这里只读，改档案请到客户详情页。</div>
      <div class="sf-cust">
        <div class="sf-cust-card">
          <div class="sf-cust-hd">🏢 客户信息<span>5 项</span></div>
          ${custRow("客户类型", esc0(c.ctype), esc0(c.src.ctype))}
          ${custRow("客户名称", nameV, esc0(c.src.name))}
          ${custRow("企业工商号", esc0(c.vat || "—"), esc0(c.src.vat), true)}
          ${custRow("潜客来源", esc0(c.source || "—"), esc0(c.src.source))}
          ${custRow("地区", esc0(c.region || "—"), esc0(c.src.region))}
        </div>
        <div class="sf-cust-card">
          <div class="sf-cust-hd">📍 客户地址<span>3 项</span></div>
          ${custRow("详细地址", esc0(c.address || "地址待收集"), esc0(c.src.address))}
          ${custRow("纬度", esc0(c.lat || "—"), "地址解析 · WGS84", true)}
          ${custRow("经度", esc0(c.lng || "—"), "地址解析 · WGS84", true)}
          <div class="sf-geo"><span class="sf-geo-pin">📍</span><span class="sf-geo-cap">${esc0(c.geo || "坐标待解析")}${c.survey ? " · " + esc0(c.survey) : ""}</span></div>
        </div>
      </div>`;
  }

  /* 附件：上传类字段里的文件名 + 跟进记录的往来附件，同名同节点只算一份 */
  const FILE_ICON = { pdf: "📄", sheet: "📊", zip: "🗜", img: "🖼", doc: "📝", other: "📎" };
  const FILE_CN = { pdf: "PDF", sheet: "表格", zip: "压缩包", img: "图纸影像", doc: "文档", other: "其他" };

  function fileKind(name) {
    const ext = (String(name).match(/\.([a-z0-9]+)$/i) || [])[1];
    const e = (ext || "").toLowerCase();
    if (e === "pdf") return "pdf";
    if (["xls", "xlsx", "xlsm", "csv"].indexOf(e) >= 0) return "sheet";
    if (["zip", "rar", "7z", "tar", "gz"].indexOf(e) >= 0) return "zip";
    if (["jpg", "jpeg", "png", "tif", "tiff", "heic", "webp", "dwg", "dxf"].indexOf(e) >= 0) return "img";
    if (["doc", "docx"].indexOf(e) >= 0) return "doc";
    return "other";
  }

  function collectFiles(d) {
    const out = [], seen = {};
    /* 按文件名去重：同一个文件会被后续几个节点反复带上（初步沟通 → 初步沟通审核 都带 CPI 证明），
     * 归到最早出现的那个节点——那才是它真正被上传/归档的环节。 */
    const push = (o) => {
      if (seen[o.name]) return;
      seen[o.name] = 1;
      out.push(o);
    };
    (d.timeline || []).forEach((t) => {
      if (t.preview) return;
      (t.fields || []).forEach((f) => {
        if (f.type !== "upload" || !hasVal(f)) return;
        String(f.value).split(/[、,]/).map((s) => s.trim()).filter(Boolean).forEach((name) => push({
          name, node: t.label, stage: t.stage,
          src: (f.provenance || {}).title || "本节点上传", label: f.label || "",
        }));
      });
    });
    (d.records || []).forEach((r) => (r.files || []).forEach((name) => push({
      name, node: "跟进记录 · " + (r.type || "往来"), stage: r.date || "",
      src: r.title || "跟进记录", label: "往来附件",
    })));
    return out;
  }

  function paneFilesHtml(files) {
    const cnt = {};
    files.forEach((f) => { const k = fileKind(f.name); cnt[k] = (cnt[k] || 0) + 1; });
    const chips = [["all", "全部", files.length]].concat(
      Object.keys(cnt).map((k) => [k, FILE_CN[k] || k, cnt[k]]));
    const rows = files.map((f) => {
      const k = fileKind(f.name);
      return `
        <div class="sf-files-r" data-kind="${k}">
          <span class="sf-fname"><span>${FILE_ICON[k]}</span><span class="t" title="${esc0(f.name)}">${esc0(f.name)}</span></span>
          <span class="sf-ftype">${FILE_CN[k] || k}</span>
          <span class="sf-fnode" title="${esc0(f.stage + " · " + f.node)}">${esc0(f.node)}</span>
          <span class="sf-fsrc" title="${esc0(f.src)}">${esc0(f.src)}</span>
          <span class="sf-fact"><button class="sf-mini-btn" data-fview="1">预览</button><button class="sf-mini-btn" data-fdl="1">下载</button></span>
        </div>`;
    }).join("");
    return `
      <div class="sf-pane-hint">附件口径：全流程各节点「上传类字段」已归档的文件 + 跟进记录里的往来附件，按文件名去重后共 <b>${files.length}</b> 个——同一个文件会被后续节点反复带上，这里归到最早归档它的那个节点。文件本身存在 CRM 文档中心，这里只做归集。</div>
      <div class="sf-chips" id="sfFileChips">
        ${chips.map((c, i) => `<button class="sf-chip${i === 0 ? " on" : ""}" data-kind="${c[0]}">${esc0(c[1])} ${c[2]}</button>`).join("")}
      </div>
      <div class="sf-rev" id="sfFileBox" style="margin-top:2px;">
        <div class="sf-files-th"><span>文件</span><span>类型</span><span>所属节点</span><span>来源</span><span style="text-align:right">操作</span></div>
        ${rows || '<div style="padding:18px 16px; font-size:12px; color:var(--text-3);">这个项目还没有归档任何附件</div>'}
      </div>`;
  }

  /* 活动日志：节点流转（含节点备注里的日期）+ 客户往来 + 文档归档，按 MM-DD 倒序 */
  function collectLog(d) {
    const ev = [];
    /* 只认「开头就是 MM-DD」的备注：合同号 CT-2026-0871 里也含 26-08，松匹配会把日期取错 */
    const dateOf = (s) => {
      const m = String(s || "").match(/^(\d{2})-(\d{2})(?!\d)/);
      return m ? [m[1] + "-" + m[2], m[1] + m[2]] : ["", ""];
    };
    /* 正在办的节点还没有「办结日期」，用项目更新时间兜底，别让最新一条显得没数据 */
    const upd = String(d.updated || "").trim();
    const updShort = /^今天/.test(upd) ? "今天"
      : (/^\d{4}-\d{2}-\d{2}/.test(upd) ? upd.slice(5, 10) : upd);
    (d.timeline || []).forEach((t) => {
      if (t.preview) return;
      const note = String(t.note || "");
      const [dt, sort] = dateOf(note);
      const running = t.status === "active";
      ev.push({
        date: dt || (running ? updShort : ""), sort: sort || (running ? "9999" : "0000"),
        kind: "flow", ico: running ? "🟡" : "✅",
        ttl: (running ? "进行中 · " : "已办结 · ") + t.label,
        body: note.replace(/^\d{2}-\d{2}\s*/, "") || t.stage,
        meta: t.stage + " · 负责人 " + t.owner,
      });
      const ups = (t.fields || []).filter((f) => f.type === "upload" && hasVal(f));
      if (ups.length) {
        const names = [];
        ups.forEach((f) => String(f.value).split(/[、,]/).map((s) => s.trim()).filter(Boolean)
          .forEach((n) => { if (names.indexOf(n) < 0) names.push(n); }));
        ev.push({
          date: dt || (running ? updShort : ""), sort: sort || "0000", kind: "doc", ico: "📎",
          ttl: "归档附件 " + names.length + " 份", body: names.join("、"),
          meta: t.stage + " · " + t.label,
        });
      }
    });
    (d.records || []).forEach((r) => {
      const [dt, sort] = dateOf(r.date);
      ev.push({
        date: dt, sort: sort || "0000", kind: "rec", ico: "💬",
        ttl: (r.type || "跟进") + " · " + (r.title || ""),
        body: r.summary || "",
        meta: [r.date, r.dur, r.people].filter(Boolean).join(" · "),
      });
    });
    ev.sort((a, b) => (b.sort || "").localeCompare(a.sort || ""));
    return ev;
  }

  function paneLogHtml(log) {
    const groups = [["all", "全部", log.length],
      ["flow", "流程流转", log.filter((e) => e.kind === "flow").length],
      ["rec", "客户往来", log.filter((e) => e.kind === "rec").length],
      ["doc", "文档归档", log.filter((e) => e.kind === "doc").length]];
    const rows = log.map((e) => `
      <div class="sf-log-r" data-kind="${e.kind}">
        <span class="sf-log-d">${esc0(e.date || "—")}</span>
        <span class="sf-log-i">${e.ico}</span>
        <div style="min-width:0;">
          <div class="sf-log-t">${esc0(e.ttl)}</div>
          ${e.body ? `<div class="sf-log-b">${esc0(e.body)}</div>` : ""}
          <div class="sf-log-m">${esc0(e.meta)}</div>
        </div>
      </div>`).join("");
    return `
      <div class="sf-pane-hint">日志口径：节点流转（含节点备注里的日期）、客户往来（跟进记录）、文档归档（各节点上传的附件），按时间倒序。办理动作之外的催办、导出不在此列。</div>
      <div class="sf-chips" id="sfLogChips">
        ${groups.map((g, i) => `<button class="sf-chip${i === 0 ? " on" : ""}" data-kind="${g[0]}">${esc0(g[1])} ${g[2]}</button>`).join("")}
      </div>
      <div class="sf-rev" id="sfLogBox" style="margin-top:2px;">${rows || '<div style="padding:18px 16px; font-size:12px; color:var(--text-3);">还没有可显示的活动</div>'}</div>`;
  }

  /* 页签联动：切页签、切导出按钮文案、页签内的搜索/筛选 */
  function mountProjTabs(d, info, log) {
    const tabs = [...document.querySelectorAll("#sfTabs .sf-tab")];
    const panes = [...document.querySelectorAll("#sfPanes .sf-pane")];
    const act = document.getElementById("sfTabAct");
    const ACT = {
      flow: ["⬇ 导出全流程节点", () => downloadProject(d)],
      info: ["⬇ 导出项目信息", () => {
        downloadCsv(safeName((d.customer || d.name) + "-项目信息") + ".csv",
          [["阶段", "字段", "取值", "单位", "记录节点", "来源", "出现次数"]].concat(
            info.rows.map((r) => [r.stage, r.label,
              Array.isArray(r.value) ? r.value.join("、") : r.value, r.unit,
              r.node, (r.prov || {}).title || "", r.count])));
        if (typeof toast === "function") toast("⬇️", "已导出项目信息（" + info.rows.length + " 项字段，CSV）");
      }],
      cust: ["⬇ 导出客户信息", () => {
        const c = custOf(d);
        downloadCsv(safeName((c.name || d.name) + "-客户信息") + ".csv",
          [["客户类型", c.ctype], ["客户名称", c.name + (c.legal ? "（" + c.legal + "）" : "")],
           ["企业工商号", c.vat], ["潜客来源", c.source], ["地区", c.region],
           ["详细地址", c.address], ["纬度", c.lat], ["经度", c.lng]]);
        if (typeof toast === "function") toast("⬇️", "已导出客户信息（CSV）");
      }],
      file: ["📦 打包下载", () => {
        if (typeof toast === "function") toast("📦", "演示环境不产生压缩包：接入文档中心后这里直接下 zip");
      }],
      log: ["⬇ 导出活动日志", () => {
        downloadCsv(safeName((d.customer || d.name) + "-活动日志") + ".csv",
          [["时间", "类型", "事件", "说明", "相关人 / 阶段"]].concat(
            log.map((e) => [e.date, { flow: "流程流转", rec: "客户往来", doc: "文档归档" }[e.kind] || "",
              e.ttl, e.body, e.meta])));
        if (typeof toast === "function") toast("⬇️", "已导出活动日志（" + log.length + " 条，CSV）");
      }],
    };
    const setTab = (k) => {
      tabs.forEach((b) => b.classList.toggle("on", b.dataset.tab === k));
      panes.forEach((p) => { p.hidden = p.dataset.pane !== k; });
      const a = ACT[k];
      if (a && act) { act.textContent = a[0]; act.onclick = a[1]; }
    };
    tabs.forEach((b) => { b.onclick = () => setTab(b.dataset.tab); });
    /* 深链：?tab=info|cust|file|log 直接落到某个页签（演示时把某个页签发给别人看） */
    const want = (location.search.match(/[?&]tab=(flow|info|cust|file|log)\b/) || [])[1];
    setTab(want || "flow");

    /* 项目信息：字段搜索（按 字段名 / 取值 / 节点 过滤，整行显示/隐藏） */
    const q = document.getElementById("sfInfoQ");
    const cnt = document.getElementById("sfInfoCnt");
    if (q) q.oninput = () => {
      const kw = q.value.trim().toLowerCase();
      let n = 0;
      document.querySelectorAll("#sfInfoBox .sf-info-r").forEach((row) => {
        const hit = !kw || (row.dataset.f || "").indexOf(kw) >= 0;
        row.style.display = hit ? "" : "none";
        if (hit) n++;
      });
      document.querySelectorAll("#sfInfoBox .sf-rev-g").forEach((g) => {
        const any = [...g.querySelectorAll(".sf-info-r")].some((r) => r.style.display !== "none");
        g.style.display = any ? "" : "none";
      });
      if (cnt) cnt.textContent = kw ? "命中 " + n + " 项" : "共 " + info.rows.length + " 项";
    };
    /* 附件 / 日志：类型 chip 过滤 */
    const chipFilter = (barId, boxId) => {
      const bar = document.getElementById(barId);
      if (!bar) return;
      bar.onclick = (e) => {
        const b = e.target.closest(".sf-chip");
        if (!b) return;
        [...bar.querySelectorAll(".sf-chip")].forEach((x) => x.classList.toggle("on", x === b));
        const k = b.dataset.kind;
        document.querySelectorAll("#" + boxId + " [data-kind]").forEach((row) => {
          if (!row.classList.contains("sf-log-r") && !row.classList.contains("sf-files-r")) return;
          row.style.display = (k === "all" || row.dataset.kind === k) ? "" : "none";
        });
      };
    };
    chipFilter("sfFileChips", "sfFileBox");
    chipFilter("sfLogChips", "sfLogBox");
    /* 附件操作：演示环境没有真实文件，明确告知走哪条链路，不假装下载成功 */
    const box = document.getElementById("sfFileBox");
    if (box) box.onclick = (e) => {
      const b = e.target.closest("button");
      if (!b || typeof toast !== "function") return;
      const name = (b.closest(".sf-files-r") || {}).querySelector
        ? b.closest(".sf-files-r").querySelector(".sf-fname .t").textContent : "文件";
      toast(b.dataset.fdl ? "⬇️" : "👁", (b.dataset.fdl ? "下载" : "预览") + "「" + name + "」· 演示环境未接文档中心，接入后走同一入口");
    };
  }

  function renderProject(d, focusTask) {
    if (typeof beginView !== "function") return;
    beginView("proj-" + d.id, d.customer || d.name, "🏗");
    if (typeof setCtx === "function") setCtx(null);
    if (typeof setMode === "function") setMode("free", d.name);
    if (typeof navActive === "function") navActive("overview");
    wsHead(`工作台 / 项目查看 / <b>${esc0(d.name)}</b>`, d.name,
      `${d.related} · 更新于 ${d.updated}`, d.stage, "");
    const doneCnt = (d.timeline || []).filter(t => t.status === "done").length;
    const total = (d.timeline || []).length;
    /* 四个沉淀页签的数据先算一次：页签上的计数、页签内容、导出都复用这一份 */
    const info = collectInfo(d);
    const files = collectFiles(d);
    const log = collectLog(d);
    const waitCard = d.done
      ? `<div class="kpi"><div class="k">项目状态</div><div class="v" style="color:var(--success-ink); font-size:15px;">已归档成单</div><div class="d up">✓ 全流程办结</div></div>`
      : (d.waiting_me
          ? `<div class="kpi"><div class="k">等待我处理</div><div class="v" style="color:var(--error-ink); font-size:15px;">${esc0(d.current_task)}</div><div class="d down">▲ 流转回你手上</div></div>`
          : `<div class="kpi"><div class="k">当前卡在</div><div class="v" style="font-size:15px;">${esc0(d.current_owner)}</div><div class="d">${esc0(d.current_task)}</div></div>`);
    /* 版式：KPI 一条 → 最新进展一块（标题/状态一行、结论单独一行）→ 流程卡。
     * 旧版把 5 个元素塞进一行，1080 宽下换行像被打断的句子（2026-11-05 反馈「太挤」）。 */
    wsBody.innerHTML = `
      <div class="sf-proj">
        <div class="kpi-cards">
          <div class="kpi"><div class="k">当前阶段</div><div class="v" style="font-size:16px; line-height:1.35;">${esc0(d.stage)}</div><div class="d">${esc0(d.region || "")}</div></div>
          <div class="kpi"><div class="k">装机容量</div><div class="v" style="font-size:18px;">${esc0(d.capacity || "-")}</div><div class="d">${esc0(d.amount || "")}</div></div>
          ${waitCard}
          <div class="kpi"><div class="k">参与情况</div><div class="v" style="font-size:16px;">${doneCnt}/${total}</div><div class="d">已办结节点</div></div>
        </div>
        <div class="sf-now">
          <div class="sf-now-head">
            <span class="sf-now-ttl">📍 最新进展</span>
            <span class="sf-now-act">
              <button id="tlLocate" class="sf-ghost-btn">↺ 回到当前节点</button>
              ${d.waiting_me
                ? `<button class="btn-solid" id="projAct" style="font-size:12.5px; padding:8px 16px; white-space:nowrap;">🚀 去处理「${esc0(d.current_task)}」</button>`
                : (d.done ? "" : `<button class="btn-solid" id="projUrge" style="font-size:12.5px; padding:8px 16px; white-space:nowrap;">📣 催办 ${esc0(d.current_owner)}</button>`)}
            </span>
          </div>
          <div class="sf-now-meta">
            <span class="sf-now-chip">当前任务 <b>${esc0(d.current_task)}</b></span>
            <span class="sf-now-chip">负责人 <b>${esc0(d.current_owner)}</b></span>
          </div>
          <div class="sf-now-sum">${esc0(d.summary)}</div>
        </div>
        <div class="sf-flow-card">
          <div class="sf-tabs" id="sfTabs" role="tablist">
            <button class="sf-tab on" data-tab="flow" role="tab">🧭 SOP 全流程<span>${doneCnt}/${total} 已办结</span></button>
            <button class="sf-tab" data-tab="info" role="tab">🗂 项目信息<span>${info.rows.length} 项</span></button>
            <button class="sf-tab" data-tab="cust" role="tab">🏢 客户信息</button>
            <button class="sf-tab" data-tab="file" role="tab">📎 附件<span>${files.length}</span></button>
            <button class="sf-tab" data-tab="log" role="tab">🕘 活动日志<span>${log.length}</span></button>
            <span class="sf-tabs-act"><button class="sf-mini-btn" id="sfTabAct">⬇ 导出全流程节点</button></span>
          </div>
          <div id="sfPanes">
            <div class="sf-pane" data-pane="flow">
              <div class="sf-flow-hint">只读回看 · 任一点开节点即见当时的汇总复核表（字段 · 取值 · 来源），来源可追溯、数据可下载；未流转节点只有表单模板</div>
              <div id="sopFlow"></div>
            </div>
            <div class="sf-pane" data-pane="info" hidden>${paneInfoHtml(d, info)}</div>
            <div class="sf-pane" data-pane="cust" hidden>${paneCustHtml(d)}</div>
            <div class="sf-pane" data-pane="file" hidden>${paneFilesHtml(files)}</div>
            <div class="sf-pane" data-pane="log" hidden>${paneLogHtml(log)}</div>
          </div>
        </div>
      </div>`;
    if (typeof wsTop === "function") wsTop();
    renderFlow(d, focusTask);
    mountProjTabs(d, info, log);
    const locate = document.getElementById("tlLocate");
    if (locate) locate.onclick = () => {
      const hot = (d.timeline || []).find((t) => t.status === "active") || (d.timeline || [])[0];
      if (hot) renderFlow(d, hot.key);
    };
    const act = document.getElementById("projAct");
    if (act) act.onclick = () => {
      const hot = (d.timeline || []).find((t) => t.status === "active");
      if (hot) openSopNode(d, hot, { backToProject: true });
    };
    const urge = document.getElementById("projUrge");
    if (urge) urge.onclick = () => {
      if (typeof toast === "function") toast("📣", "已向 " + d.current_owner + " 发送催办提醒");
      say(`📣 已向 <b>${esc0(d.current_owner)}</b> 催办「${esc0(d.current_task)}」· 对方处理完成后，后续环节若回到你手上，会自动出现在左侧待办。`);
    };
    say(`🏗 打开项目 <b>${esc0(d.name)}</b>：SOP 走到「${esc0(d.stage)}」，${d.done ? "全流程已办结归档" : (d.waiting_me ? "有任务等待你处理" : "任务在 " + esc0(d.current_owner) + " 手上")}。点流水线节点可逐级查看字段与溯源。`);
    if (focusTask && !d.live) {
      say(`📌 从待办点进来的这个节点是<b>演示项目</b>的数据：它演示的是「这条商机走到这里、轮到你了」，节点表单里的值是按项目画像生成的样张；引擎实时旅程（华威科技）里的同类节点是可办理的真表单。`);
    }
  }

  /* ---------- 办理页：把「项目里的节点」翻译成原型的表单配置，直接复用原型办理视图 ----------
   * 原型本来就有一套节点办理页（阶段流水线 + AI 静默填充 + 分组「确认本组」+ AI 计算 + 提交），
   * 之前自造了一套横向卡片，样式与原型的 SOP 不一致。这里只做数据翻译：
   * 节点字段 → SOP_FORMS[kind].sections[0]，渲染与交互全部交给原型 showFormView，不复制样式。 */
  function stageIdxOf(stage) {
    const m = String(stage || "").match(/(\d{1,2})/);
    return m ? Math.max(0, Math.min(5, Number(m[1]) - 1)) : 0;
  }

  /* 后端字段画像 → 原型字段配置（n / type / v / need / calc / calcV / ai / manual / opts / preFiles / srcText / srcRef） */
  function protoField(f, pid) {
    const type = f.type === "upload" ? "upload"
      : f.type === "number" ? "number"
      : f.type === "multi" ? "multi"
      : f.type === "date" ? "date"
      : f.type === "select" ? "select" : "text";
    const prov = f.provenance || {};
    const o = { n: f.label, type, need: !!f.required, unit: f.unit || "", srcText: prov.title || f.rule_name || "" };
    /* 只读代入项：上游阶段已经填过、或由测算工具产出，本节点只展示不给改 */
    if (f.locked) o.locked = true;
    /* 空值占位（「采纳方案后自动代入」）：字段为空时给一句为什么空 */
    if (f.ph) o.ph = f.ph;
    /* 生成后才出现的项（报价单文件）：没生成前整行不占位 */
    if (f.hide_empty) o.hideEmpty = true;
    /* 只读项徽标文案（「📄 已生成」不同于「🔒 代入」） */
    if (f.lock_tag) o.lockTag = f.lock_tag;
    /* 只读文件也允许点开：报价单文件这一行展开后直接下载 PDF */
    if (f.open_files) o.openFiles = true;
    /* 同族数据（报价版本）：选项 → 该版本的签署件 / 签署日期 / 草稿，交给原型做「选版本即代入」。
       版本清单较长且要带副文案 → 渲染成原生下拉（drop），不再铺一圈选项胶囊。 */
    if (f.variants && Object.keys(f.variants).length) {
      o.variants = f.variants;
      o.link = f.link || {};
      if (type === "select") { o.drop = true; o.open = true; }   /* 版本选择常开：进页直接看到下拉 */
    }
    /* 签署日期常开：让「时间选择器」一进页就可见，不必先点开摘要行 */
    if (type === "date") o.open = true;
    /* 溯源落点：后端把每个预填指到某条跟进记录（call/visit/mail/expo/sys），
       点「✦ AI 建议」打开的必须是这次沟通的纪要，而不是一句泛泛的「CRM 附件库」。 */
    if (prov.rec && pid) o.srcRef = "SF:" + pid + ":rec-" + prov.rec;
    /* 飞书合同回读的字段：溯源落在「那张合同单据」上，不落跟进记录 */
    if (prov.kind === "feishu") o.srcRef = "FLD:" + f.field;
    if (type === "upload") {
      const names = String(f.value || "").split(/[、,]/).map((s) => s.trim()).filter(Boolean);
      o.preFiles = names.map((n) => ({ name: n, meta: "已归档 · " + (f.rule_name || "CRM 附件库") }));
      return o;
    }
    const hasV = f.value !== null && f.value !== undefined && f.value !== "";
    /* 选项：AI 已选中的项打 ai 标记（原型据此高亮），来源挂该项上 */
    if (type === "select" || type === "multi") {
      const chosen = String(f.value || "").split(/[、,]/).map((s) => s.trim()).filter(Boolean);
      const vs = f.variants || {};
      o.opts = (f.options || []).map((x) => {
        const v = vs[x];
        return {
          t: x, k: x, ai: chosen.indexOf(x) >= 0,
          /* 版本选项带一句副文案：期限 / 电价 / 有没有回签件，选之前就能分出差别 */
          sub: v ? v.term + " · €" + v.ppa + "/kWh · " + (v.signed ? "已回签" : "未回签") : "",
          tip: v ? (v.srcTitle || "") + (v.note ? " · " + v.note : "") : "",
          src: prov.title || f.rule_name || "",
        };
      });
      if (hasV) o.v = f.value;
      if (f.mode === "calc") { o.calc = f.note || f.rule_name || "规则引擎计算"; if (hasV) o.calcV = f.value; }
      if (!hasV && f.mode === "manual") { o.manual = true; if (f.note) o.ask = f.note; }
      return o;
    }
    if (f.mode === "calc") {
      o.calc = f.note || f.rule_name || "规则引擎计算";
      if (hasV) o.calcV = f.value;                 /* 有值就直接预填，按钮转为「复算/溯源」 */
    } else if (hasV) {
      o.v = f.value;
      if (f.mode === "silent" || f.mode === "suggest") o.ai = f.rule_name || prov.title || "CRM 带入";
    } else if (f.mode === "manual") {
      o.manual = true;                             /* 无数据源：原型会标「仅手动输入」 */
      if (f.note) o.ask = f.note;
    }
    return o;
  }

  /* 任务上下文：来自 CRM 商机库与当前角色权限（供判断参考，不随表单提交） */
  function ctxRowsOf(d, node) {
    const site = d.site || {};
    const chip = (k) => ((site.chips || []).find((c) => String(c.k).indexOf(k) >= 0) || {}).v || "";
    const files = (node.fields || [])
      .filter((f) => f.type === "upload" && f.value)
      .map((f) => String(f.value)).join(" / ");
    const who = info ? info.name + "（" + info.person + "）" : "—";
    return [
      { k: "商机名称", v: d.name || d.customer || "—" },
      { k: "项目地址", v: site.addr || "地址待收集", src: "卫星测绘", full: true },
      { k: "场地", v: [site.scope, chip("面积")].filter(Boolean).join(" · ") || "—", src: "收资记录", full: true },
      { k: "装机 / 合同额", v: [d.capacity, d.amount].filter(Boolean).join(" · ") || "—", src: "CRM" },
      { k: "当前节点", v: (node.label || "") + " · 负责：" + (node.owner || "—"), src: "SOP" },
      { k: "在办附件", v: files || "本节点无附件项", src: "附件库", full: true },
      { k: "我的角色", v: who + " · 只对本节点负责，提交后流转下一环节", src: "角色权限", full: true },
    ];
  }


  /* 把项目的跟进记录注册给原型：字段徽标（#1）与「在跟进记录中查看」(#2) 都走这里 */
  const REC_ICON = { 电话: "📞", 现场: "📍", 邮件: "✉️", 系统: "⚙️", 首次接触: "🤝", 签署: "✍️" };
  function registerRecords(d) {
    window.SF_SOURCES = window.SF_SOURCES || {};
    const recs = d.records || [];
    recs.forEach((r) => {
      window.SF_SOURCES["SF:" + d.id + ":" + r.id] = {
        ico: REC_ICON[r.type] || "📞",
        tag: "沟通记录 · " + r.type,
        title: r.title,
        meta: r.meta || [],
        quote: r.quote ? [r.quote] : null,
        pts: r.points || [],
        files: (r.files || []).map((n) => ({
          name: n, meta: "沟通纪要随附材料",
          info: "由 CRM 沟通记录自动关联，随纪要一并归档。",
        })),
        verdict: "real",
        verdictText: "以上预填值来自该次沟通的纪要与随附材料，可逐字核对，非 AI 臆造。",
        go: { label: "在跟进记录中查看 ↗", act: "record:" + r.id },
      };
    });
    window.SF_REC_CTX = {
      customer: d.customer || d.name || "项目",
      records: recs.map((r) => ({
        id: r.id, d: r.date, w: r.weekday, type: r.type, dur: r.dur,
        t: r.title, s: r.summary, meta: r.people || "", next: r.next || "",
        detail: {
          pts: r.points || [],
          quote: r.quote || "",
          files: (r.files || []).join(" · ") || "—",
        },
      })),
      insight: insightOf(d),
    };
  }

  /* 跟进记录页右侧「Agent 跟进洞察」：按这个项目当下卡在哪来说，不套样例话术 */
  function insightOf(d) {
    const hot = (d.timeline || []).find((x) => x.status === "active");
    const last = (d.records || []).slice().sort((a, b) => String(b.date).localeCompare(String(a.date)))[0];
    return [
      { t: "当前节奏", s: last
        ? "最近一次沟通是 <b>" + esc0(last.date) + " " + esc0(last.type) + " · " + esc0(last.title) + "</b>；此后无新增记录，建议今天跟进一次。"
        : "该项目还没有跟进记录，先补一次首次沟通。" },
      { t: "阻塞点", s: hot
        ? "卡在 <b>" + esc0(hot.label) + "</b>（" + esc0(hot.owner) + "）" + (hot.note ? "：" + esc0(hot.note) : "") + "。"
        : "全部节点已办结，可归档成单。" },
      { t: "意图信号", s: esc0(d.summary || d.current_task || "—") },
    ];
  }

  /* 节点专属的 AI 办理技能：一句话说清「这一步 AI 替你干了什么」。
     没登记的技能走通用话术（按来源分组、逐组确认），不硬套样例。 */
  const NODE_SKILL = {
    "quote.sign": {
      src: "✦ 上传客户回签件与意向合同 → AI 解析填入 3 项 → 点「AI核对」出草稿 / 版本对应关系 / 待确认项",
      chat: "已打开<b>报价单签署</b> · 把客户签字盖章的报价单和客户单签意向合同传上来，AI 会读取签字页日期、摘录客户反馈并核对合作模式，自动填入下方 3 项；报价文件传完后可点卡片下方的「AI核对」，生成签署记录草稿、历史报价单版本对应关系和待确认项。你核对后确认即可开踏勘。",
    },
  };
  /* 结项类节点的提交按钮：动作是「触发状态变化」，不是「填完提交」——
     按钮文案直接说会发生什么，销售才知道自己按下的是成单那一下。 */
  const NODE_BTN = {
    "closing.sign": "核对无误 · 完成签约并归档 →",
    "quote.generate": "核对无误 · 提交报价单并流转签署 →",
  };

  /* 报价版本的原件：每个版本都能被点开（页眉、签字页、版本关系、客户原话），
     这样选了 v1 再点 ↗ 问 AI，答的就是 v1 的材料，而不是永远引 v2。 */
  function registerVersionSources(node) {
    window.SF_SOURCES = window.SF_SOURCES || {};
    (node.fields || []).forEach((f) => {
      const vs = f.variants || {};
      Object.keys(vs).forEach((k) => {
        const v = vs[k];
        if (v && v.id && v.src) window.SF_SOURCES["VER:" + v.id] = Object.assign({}, v.src);
      });
    });
  }

  /* 外部系统回读类字段（飞书合同）：字段值不是「某次沟通的记录」，而是某个系统的单据，
     溯源必须能点开那张单据（合同详情 / 签署流程），不能落到「现场踏勘」这种不相干的记录上。
     约定：后端 provenance.kind === "feishu" 时，前端按字段名注册一张独立来源。 */
  function registerFieldSources(node) {
    window.SF_SOURCES = window.SF_SOURCES || {};
    (node.fields || []).forEach((f) => {
      const p = f.provenance || {};
      if (p.kind !== "feishu") return;
      window.SF_SOURCES["FLD:" + f.field] = {
        ico: "🔗", tag: "飞书合同 · 电子合同",
        title: p.title || "飞书合同 · 合同详情",
        meta: p.meta || [],
        quote: p.excerpt || [],
        pts: [], files: [],
        verdict: "real",
        verdictText: "字段取自飞书合同的合同详情与签署流程记录，可点开核对原文。",
      };
    });
  }

  /* 技能卡自带的证据来源（S12 合同准备）：五类证据各自能点开，
     而不是整张卡只指向一个来源。 */
  function registerSkillSources(node) {
    const s = node.skill;
    if (!s || !s.sources) return;
    window.SF_SOURCES = window.SF_SOURCES || {};
    Object.keys(s.sources).forEach((k) => {
      window.SF_SOURCES[k] = Object.assign({}, s.sources[k]);
    });
  }

  /* 采用版本 → 签署件 / 双签日期 / 客户反馈的溯源落点：
     这三项都跟着版本走，点 ↗ 问的必须是「这一版」的材料。 */
  function applyVersionLinks(fields) {
    const vf = fields.find((f) => f.variants && Object.keys(f.variants).length);
    if (!vf) return null;
    const labels = Object.keys(vf.variants);
    const label = (vf.v && vf.variants[vf.v]) ? vf.v
      : ((vf.opts || []).find((o) => o.ai) || {}).t || labels[labels.length - 1];
    const v = vf.variants[label] || vf.variants[labels[0]];
    const link = vf.link || {};
    vf.srcRef = "VER:" + v.id;
    [link.file, link.date, link.feedback].forEach((nm) => {
      const f = nm && fields.find((x) => x.n === nm);
      if (!f) return;
      f.srcRef = "VER:" + v.id;
      f.srcText = v.srcTitle || f.srcText;
    });
    return v;
  }

  function sopConfOf(d, node) {
    const fields = (node.fields || []).map((f) => protoField(f, d.id));
    /* 报价单签署页：在「客户签署报价文件」上方补一个只读的「报价单文件」附件，
       展示上一节点已出具的报价单 PDF（点「⬇ 下载」可存到本地）；并挂一条
       「生成合规报价单」动作，由原型渲染在该字段正下方。
       只在 quote.sign 这个节点注入，其他节点的字段集合一字不动。
       配置与项目画像都在前端组装，不改后端 Python，因此不需要重启服务。 */
    let signQuote = null;
    if (node.key === "quote.sign") {
      const plan = (node.form && node.form.aiCheck) || {};
      const up = (node.form && node.form.uploadFill) || {};
      const vrows = plan.verRows || [];
      const signed = vrows.filter(r => /已回签/.test(String(r[3] || ""))).pop() || vrows[vrows.length - 1] || [];
      const verTag = String(signed[0] || "v2").replace(/[（(].*$/, "").trim() || "v2";
      const ctx = {
        customer: d.customer || "客户",
        project: d.name || "",
        capacity: d.capacity || "",
        amount: d.amount || "",
        region: d.region || "",
        code: d.code || "",
        signedLabel: String(signed[0] || ""),
        termPrice: String(signed[2] || ""),
        signedDate: String(signed[3] || ""),
        versions: vrows.map(r => ({ label: r[0], date: r[1], term: r[2], status: r[3], rel: r[4] })),
        basis: up.basis || [],
        draft: plan.draft || "",
        issues: plan.issues || [],
      };
      /* 2026-11-27：报价员交付的两份真实合同文件，直接预置在「报价单文件」上。
         清单由原型主脚本 window.SQ_PRESET_FILES 统一定义（role.js 与生成弹窗共用），
         走 /api/preventivo/sample/{key} 下载原始 PDF。别的页面没有这份清单时，
         回退到旧的单条 canvas 假 PDF，保持原有形态不动。 */
      const presets = (typeof window !== "undefined" && Array.isArray(window.SQ_PRESET_FILES))
        ? window.SQ_PRESET_FILES : [];
      let qfPre;
      if (presets.length) {
        qfPre = presets.map(p => ({
          name: p.name,
          title: p.title || p.name,
          dlName: p.dlName || p.title || p.name,
          meta: p.meta,
          url: p.url,
          act: "signquote-dl",
        }));
      } else {
        const qfName = `报价单-${ctx.customer}-${verTag}.pdf`;
        let qfBlob = null;
        try { qfBlob = (typeof signQuotePdfBlob === "function") ? signQuotePdfBlob(ctx) : null; }
        catch (e) { qfBlob = null; }
        qfPre = [{ name: qfName, meta: `${ctx.signedLabel || verTag} · ${ctx.capacity || ""}`,
                   blob: qfBlob, act: "signquote-dl" }];
      }
      fields.unshift({
        n: "报价单文件", type: "upload", need: false, locked: true, openFiles: true,
        sqOpen: true,            /* 进页直接展开成附件行，不用先点摘要行才能看到下载 */
        lockTag: presets.length ? `📄 已就位 ${presets.length} 份` : "📄 已生成",
        srcText: presets.length ? "报价员交付 · 已放在本字段，可直接生成合规报价单" : "上一节点「生成报价单」· 已归档 PDF",
        preFiles: qfPre,
      });
      signQuote = {
        ctx,
        btn: "生成合规报价单",
        file: "合规报价单.pdf",
        busy: "⏳ 正在生成 8 页意大利语合规报价单…",
        tip: "按 WiseGlow 报价单规则生成 8 页 A4 横版意大利语合规报价单（Preventivo），不是售前演示提案",
        meta: "WiseGlow Preventivo · 合规报价单 · PDF",
        toast: "已生成「合规报价单.pdf」· 点文件名即可下载",
      };
    }
    /* 报价单签署：两个上传字段各自挂空态提示（后端 uploadFill.hints 逐字段给）。
       只有触发字段会启动 AI 解析，另一个附件只是「待上传」，都不说「CRM 已归档 0 个文件」。 */
    const upCfg = (node.form && node.form.uploadFill) || null;
    if (upCfg) {
      const hints = upCfg.hints || null;
      if (hints) {
        fields.forEach(f => { if (hints[f.n]) f.upHint = hints[f.n]; });
      } else {
        /* 兼容旧配置：没有 hints 时仍把 wait 挂到触发字段 */
        const tf = fields.find(f => f.n === upCfg.trigger);
        if (tf) tf.upHint = upCfg.wait || "";
      }
    }
    registerVersionSources(node);
    registerFieldSources(node);
    registerSkillSources(node);
    const nodeSkill = node.skill || null;
    const pickedVer = applyVersionLinks(fields);
    const verField = (node.fields || []).find((f) => f.variants && Object.keys(f.variants).length);
    const pickedVerCount = verField ? Object.keys(verField.variants).length : 1;
    const byName = {};
    fields.forEach((f) => { byName[f.n] = f; });
    const gs = node.groups && node.groups.length ? node.groups : [{ rule: "本节点字段", fields: node.fields || [] }];
    let decisions = gs.map((g) => ({
      t: g.rule || "本节点字段",
      q: "",
      fields: (g.fields || []).map((x) => x.label).filter((n) => byName[n]),
    })).filter((c) => c.fields.length);
    /* 只有一组时原型走「单卡直接提交」，就没有逐组确认了。字段够多就按「带入核对 / 需判断」拆两组，
       让办理页保持「一组一组确认」的节奏（与原型测算与报价页同一形态）。 */
    if (decisions.length === 1 && fields.length >= 3) {
      const quiet = fields.filter((f) => !f.calc && !f.manual && (f.ai || (f.type === "upload" && (f.preFiles || []).length) || f.v !== undefined));
      const judge = fields.filter((f) => quiet.indexOf(f) < 0);
      if (quiet.length >= 2 && judge.length >= 1) {
        decisions = [
          { t: "带入项 · 只需核对", q: "", fields: quiet.map((f) => f.n) },
          { t: "需判断项 · 计算 / 手填", q: "", fields: judge.map((f) => f.n) },
        ];
      }
    }
    /* 报价单签署页：注入的只读「报价单文件」不在后端 groups 里，手动排进第一组最前面。
       无论上面有没有把单组拆成两组，都保证它出现在表单里、且位于「客户签署报价文件」上方。 */
    if (signQuote && decisions.length) {
      decisions.forEach((c) => { c.fields = c.fields.filter((n) => n !== "报价单文件"); });
      decisions[0].fields.unshift("报价单文件");
    }
    const si = stageIdxOf(node.stage);
    const stageName = (typeof SOP_STAGES !== "undefined" && SOP_STAGES[si]) ||
      String(node.stage || "").replace(/^\d+\s*/, "");
    const nxt = (d.timeline || []).find((x) => x.status !== "done" && x.key !== node.key);
    const exec = [
      "字段 → 写入商机节点（" + node.label + "）",
      "附件 / 溯源 → 归档至商机附件库",
      nxt ? "流程 → 推进至「" + String(nxt.stage || "").replace(/^\d+\s*/, "") + "」· " + nxt.label
          : "流程 → 本节点为最后一环",
    ];
    return {
      stage: si,
      focus: (d.customer || d.name) + " · " + stageName,
      crumb: "工作台 / 项目：" + esc0(d.customer || d.name) + " / " + esc0(stageName),
      tag: "SOP 任务 · 办理中",
      tagCls: "",
      wsTitle: "「" + node.label + "」节点 · " + (d.customer || d.name),
      wsSub: (d.name || "") + " · SOP 第 " + (si + 1) + "/6 节点 · 负责：" + node.owner + " · " + (d.updated || ""),
      chatMsg: pickedVer
        ? ("已打开<b>" + node.label + "</b> · 上一个节点「生成报价单」共出具 "
           + pickedVerCount + " 个报价版本，采用版本已按客户回签预选 <b>" + pickedVer.label + "</b>（"
           + pickedVer.term + " PPA · €" + pickedVer.ppa + "/kWh），可下拉改选。"
           + "先核对表单（选版本 / 看签署件 / 定双签日期）；当你需要整理报价反馈、比对签署版本或核对签署材料完整性时，"
           + "下方的「报价签署办理技能」会按所选版本输出签署记录草稿、版本对应关系与待确认项。")
        : ((nodeSkill && nodeSkill.chat) || (NODE_SKILL[node.key] && NODE_SKILL[node.key].chat)
           || ("已打开<b>" + node.label + "</b> · 字段已按来源分好组，逐组确认即可推进。")),
      sections: [{
        /* 报价单签署页专属：只读「报价单文件」附件 + 「生成合规报价单」按钮（其余节点为 null） */
        signQuote,
        /* 任务回退：底部「确认，完成本节点 →」左侧的「任务回退」，只在这一页出。
           回退后节点恢复「未开始」、退出今日待办，但这次办理填过的值 / 附件以后端快照留存。 */
        rollback: node.key === "quote.sign"
          ? { pid: d.id, key: node.key, label: node.label, role: ROLE }
          : null,
        title: node.label,
        icon: "📋",
        src: (nodeSkill && nodeSkill.src)
          || (NODE_SKILL[node.key] && NODE_SKILL[node.key].src)
          || (node.note ? "✦ " + node.note : "✦ 本节点表单"),
        btn: NODE_BTN[node.key] || "确认，完成本节点 →",
        decisions,
        fields,
        /* 技能卡：两种来源——
           ① 版本联动（报价签署）：内容随「采用版本」变，原型切换版本时按 variant.skill 重出这张卡；
           ② 节点自带（意向合同签署 · S12）：由后端按项目画像算好整张卡（证据 / 差异清单 / 草稿）。
           两者都走 skillAfter：卡在表单下方、进页先「待启用」——人先把表单核对完，
           有了「整理 / 比对 / 核对归档」的实际需要，技能才被唤起输出。 */
        aiSkill: nodeSkill ? [nodeSkill]
          : (pickedVer ? [Object.assign({ icon: "✍️", src: "VER:" + pickedVer.id }, pickedVer.skill)] : undefined),
        skillAfter: !!(nodeSkill || pickedVer),
        /* 技能自己声明「本表单各组要一起看」时（生成报价单：容量/投资 ⇄ 电价），
           三组同时展开、底部一次确认，不做逐组往返。
           2026-11-20：生成报价单改成单卡 + 外嵌测算工具，不再「并行求解」——
           关掉 linked 分支，避免页头再冒一行旧流程提示（启用→代入→生成→提交）。 */
        parallel: !!(nodeSkill && nodeSkill.parallel) && node.key !== "quote.generate",
        parallelWhy: (nodeSkill && nodeSkill.parallelWhy) || "",
        /* 表单外的动作（生成报价单）：触发条件、产物字段、提示话术都由后端给 */
        gen: (node.form && node.form.gen) || null,
        /* 生成报价单（2026-11-20）：字段最下方的测算条 —— 外嵌 WiseGlow 收益测算工具，
           测算与出单都在工具里发生，本页只收「报价单文件」。文案 / 返回口径由后端给，
           项目号与回链在前端补齐（工具页要靠它「回到生成报价单」）。 */
        calc: (node.form && node.form.calc) ? Object.assign({
          pid: d.id,
          role: ROLE,
          key: node.key,
          backUrl: "/role/" + ROLE + "?entry=home&todo="
            + encodeURIComponent(d.id + ":" + node.key),
        }, node.form.calc) : null,
        /* 报价单签署：上传客户回签件 → AI 解析并自动填入 3 项（触发字段 / 代入值 / 依据，全由后端给） */
        uploadFill: (node.form && node.form.uploadFill) || null,
        /* 报价单签署：卡片下方「AI核对」按钮 + 点击后的三段产物（草稿 / 版本对应关系 / 待确认项） */
        aiCheck: (node.form && node.form.aiCheck) || null,
        /* 所有技能卡统一「点了才出」：进页一律待启用、不默认触发——
           人点了「启用」按钮（或唤起动作：改版本 / 传文件 / 汇总复核）才输出；
           文案由各技能自己的 dormant 给，不同节点说不同的话。 */
        exec,
      }],
      exec,
      done: "「" + node.label + "」已完成 ✅" +
        (nxt ? " 商机推进至<b>「" + nxt.label + "」</b>（" + nxt.owner + "）。"
             : " 本节点为最后一环，商机归档成单。"),
    };
  }

  /* 办理完成后：本地推进该项目的节点状态，再重算待办（演示项目不写后端，实时旅程推引擎） */
  function afterNodeDone(d, node) {
    node.status = "done";
    if (!d.live) markLocalDone(d.id, node.key);
    const nxt = (d.timeline || []).find((x) => x.status !== "done");
    if (nxt) {
      nxt.status = "active";
      d.current_task = nxt.label;
      d.current_owner = nxt.owner;
      d.stage = String(nxt.stage || "").replace(STAGE_NO, "");
      d.waiting_me = !!(info && String(nxt.owner || "").includes(info.name));
    } else {
      d.done = true;
      d.current_task = "全流程办结 · 已归档";
      d.waiting_me = false;
    }
    if (d.live) {
      const B = window.SUNFLOW_BRIDGE;
      if (B && B.sid) jpost("/api/" + B.sid + "/confirm", { edits: {}, task: node.key }).catch(() => {});
    }
    if (typeof window.SUNFLOW_ROLE_REFRESH === "function") window.SUNFLOW_ROLE_REFRESH();
  }

  /* 判断某个节点是不是「等我处理」：owner 里带我的角色名或本人姓名 */
  function isMine(node) {
    if (!info || !node) return false;
    const own = String(node.owner || "");
    return own.includes(info.name) || own.includes(info.person);
  }

  /* 办理页头部的「项目档案」：跳项目详情页，并停在这条待办所在的 SOP 阶段 / 子任务卡上。
     详情页读 ?node=<节点 key> 做落地（阶段条高亮 + 子任务卡高亮 + 字段面板展开），
     这样从任何一张办理单点过去，看的都是「我正在办的那一格」。 */
  function addProjectLink(d, node) {
    document.querySelectorAll(".sf-proj-link").forEach((el) => el.remove());
    const tagEl = document.getElementById("wsTag");
    if (!tagEl || !tagEl.parentNode) return;
    const key = node ? node.key : "";
    const b = document.createElement("button");
    b.className = "sf-mini-btn sf-proj-link";
    b.style.marginLeft = "6px";
    b.textContent = "🏗 项目档案";
    b.title = "打开项目详情，定位到这条待办所在的 SOP 阶段节点";
    b.onclick = (e) => {
      e.preventDefault();
      e.stopPropagation();
      location.href = "/home/" + ROLE + "/project/" + encodeURIComponent(d.id) +
        (key ? "?node=" + encodeURIComponent(key) : "");
    };
    tagEl.parentNode.insertBefore(b, tagEl.nextSibling);
  }

  /* 原型自带 SOP 表单的节点：这些表单的内容（分组 / AI 静默填充 / 单独追问 / 任务上下文 /
   * 📍 地址 / 溯源 → 跟进记录）原型已经做全了，办理页就该原样用它。
   * 之前按后端字段现造 conf 的做法，字段集合、分组、标题都对不齐原型——恢复为直接调原型表单。
   * 只有原型里没有的节点（意向合同签署 / 签约完成）才走下面的动态兜底。 */
  const PROTO_FORM_OF = {
    "ic.submit": "intake",
    "quote.claim": "quote",
    /* 「生成报价单」不再借用原型的恒力样例（那张表把生成 + 签署混在一页，字段也是恒力的）：
       它的办理单是原始产品的 6 项（容量 / 发电量 / 电价 / CAPEX / 账单 / 报价单文件）
       加本期测算口径，由后端按项目画像给；S02 三套方案也挂在这张表单下面。 */
    /* 报价单签署不走原型的「测算与报价」整段表单（那张是恒力样例、还混着生成报价单）：
       它的办理单就是一张签署登记表，字段与溯源由后端按项目现状给，和意向合同/正式签约同一条链路。 */
    /* 分配踏勘人员（IQ）/ 踏勘接单（SST）：单模块派单页，不再借用「踏勘和尽调」三段串行表单 */
    "survey.assign": "dispatch", "survey.accept": "dispatchAccept",
    /* 维护踏勘结果（SST）：业务方给的新表单（项目级信息 / 地块信息 两个页签），单独一套渲染 */
    "survey.result": "surveyResult", "survey.dd": "survey",
    /* 解决方案输出（2026-11-20）：设计人员的方案底稿 —— 顶部方案模板附件 + 9 项测算口径 +
       AI 编制辅助，不再借用「综合评估」那张法务/财务样例表 */
    "assess.assign": "assess", "assess.solution": "solution", "assess.material": "assess",
    /* 法务合规评估改用自己的办理单（空表单 + 合同模版 + AI 自动评估），不再借用
       「综合评估」那张写死的双组样例表单 */
    "assess.legal": "legalAssess", "assess.finance": "assess",
    /* 技经评估 / 线下投决 / 立项（2026-11-20）：这三张单改成由后端字段驱动渲染，
       不再借用原型里那张写死的「综合评估」样例表 —— 商机详情页子任务展开的字段
       与办理单必须同源，否则 4.8 / 4.9 / 4.10 两边对不上。 */
    /* 成本复核（PM · 2026-11-20）：服务项表 + 预算成本 + AI复核辅助，单独一套渲染 */
    "assess.cost": "costReview",
  };

  /* 派单 / 接单页：把项目上的派单记录灌进表单（刷新后还能看到上次派给谁、什么状态），
     人员候选换成业务数据那份（组织 / 技能 / 档期不写死在前端）。 */
  function prepDispatchForm(kind, d) {
    const conf = SOP_FORMS[kind];
    if (!conf || !conf.sections || !conf.sections[0]) return;
    const sec = conf.sections[0];
    const st = d.dispatch || null;
    sec.pid = d.id;
    sec.dispatchState = st;
    sec.dispatchUser = (ROLE === "iq" ? "李工" : "赵工");
    sec.acceptUser = (ROLE === "sst" ? "赵工" : "李工");
    if (!st) return;
    const set = (n, v) => {
      const f = (sec.fields || []).find((x) => x.n === n);
      if (f && v !== undefined && v !== "" && v !== null) { f.v = v; f.human = true; }
    };
    set("踏勘执行方式", st.mode);
    set("计划进场日期", st.plan_start);
    set("计划完成日期", st.plan_end);
    set("进场安排与资源说明", st.resource);
    set("现场对接人", st.contact);
    set("是否需无人机航拍", st.drone);
    set("接单状态", st.status);
    set("拒单原因", st.reject_reason);
    const pf = (sec.fields || []).find((x) => x.n === "踏勘人员");
    if (pf && st.person) {
      const ppl = (window.SF_PEOPLE && window.SF_PEOPLE.length)
        ? window.SF_PEOPLE
        : (typeof SF_PEOPLE !== "undefined" ? SF_PEOPLE : []);
      const hit = ppl.find((x) => x.name === st.person || x.id === st.person_id);
      pf.v = st.person;
      pf.person = {
        id: st.person_id || (hit && hit.id) || "",
        org: (hit && hit.org) || "",
        kind: (hit && hit.kind) || st.mode || "",
      };
    }
  }

  function openSopNode(d, node, opts) {
    if (typeof SOP_FORMS === "undefined" || typeof showFormView !== "function") {
      if (typeof toast === "function") toast("⚠️", "工作区未就绪，请刷新页面后重试");
      return false;
    }
    const orig = PROTO_FORM_OF[node.key];
    silentOpen = false;              /* 每次进节点：AI 预填总览回到默认收起，展开与否由用户点 */
    if (orig && SOP_FORMS[orig]) {
      /* 办完之后把进度接回本项目（待办收起、时间线推进）；表单内容一字不改。
         派单 / 接单调业务接口改状态（派单不归档、接单才办结），不走 afterDone。 */
      if (orig === "dispatch" || orig === "dispatchAccept") {
        prepDispatchForm(orig, d);
      } else if (orig === "legalAssess") {
        /* 法务合规评估：办理单本身是空表单（结论不预选），这里只做三件事——
           ① 换上项目上下文；② 每次进入复位成空表单（换项目 / 重进 = 重新评估）；
           ③ 挂办结回写，提交后待办收起、流程推进。 */
        const c = SOP_FORMS[orig];
        c.afterDone = () => afterNodeDone(d, node);
        c.focus = (d.customer || d.name || "") + " · 法务合规评估";
        c.crumb = `工作台 / 商机：<b>${esc0(d.name || d.customer || "")}</b> / 综合评估`;
        c.wsTitle = `「法务合规评估」节点 · ${esc0(d.customer || d.name || "")}`;
        c.wsSub = `商机：${esc0(d.name || "")} · SOP 第 4/6 节点 · 负责：法务（FL）`;
        const sec = (c.sections || [])[0];
        if (sec) {
          /* 2026-11-24：这张单不再有「合同模版 + AI 自动评估」技能卡，只剩
             4 项结论（人逐项选定）+ 法务尽调报告（4 项齐了点「法务尽调辅助」成稿）。
             进页一律复位：结论清空、报告与本次上传清空，避免看到上一个项目的结论。 */
          sec.skillOn = false;
          (sec.fields || []).forEach((f) => {
            f.v = undefined;
            f.human = false;
            f.srcText = "";
            f.ai = "";
            if (f.opts) f.opts = f.opts.map((o) => Object.assign({}, o, { ai: false }));
            if (f.type === "upload") { f.preFiles = []; f.upFiles = []; }
          });
        }
        /* 上一次的办理进度（已归档态）不能带进来 */
        if (typeof SOP_UI !== "undefined") delete SOP_UI[orig];
      } else if (orig === "solution") {
        /* 解决方案输出（设计人员）：办理单本身是空表 + 顶部附件；「AI 编制辅助」的代入值 /
           引用版本 / 待确认项由后端按项目画像注入。每次进入都复位，避免换项目后
           看到上一个项目的数字与文稿。 */
        const c = SOP_FORMS[orig];
        const sec = (c.sections || [])[0];
        c.afterDone = () => afterNodeDone(d, node);
        c.focus = (d.customer || d.name || "") + " · 综合评估";
        c.crumb = `工作台 / 商机：<b>${esc0(d.name || d.customer || "")}</b> / 综合评估`;
        c.wsTitle = `「解决方案输出」节点 · ${esc0(d.customer || d.name || "")}`;
        c.wsSub = `商机：${esc0(d.name || "")} · SOP 第 4/6 节点 · 负责：设计人员（DES）`;
        c.customer = d.customer || "";
        c.projectName = d.name || "";
        c.capacity = d.capacity || "";
        if (sec) {
          /* 方案文稿 / 逐年数据附件要用项目名命名，挂在 sec 上给原型直接取 */
          sec.customer = c.customer; sec.projectName = c.projectName; sec.capacity = c.capacity;
          sec.aiWrite = (node.form && node.form.aiWrite) || null;
          sec.aiWriteDone = false;
          sec.aiDoc = null;
          (sec.fields || []).forEach((f) => {
            f.v = undefined; f.human = false; f.ai = ""; f.srcText = "";
            f.preFiles = []; f.upFiles = [];
            if (f.opts) f.opts = f.opts.map((o) => Object.assign({}, o, { ai: false }));
          });
        }
        if (typeof SOP_UI !== "undefined") delete SOP_UI[orig];
      } else if (orig === "costReview") {
        /* 成本复核（PM）：服务项表由后端按项目画像给（值 + 逐格溯源），预算成本与 AI 检查
           结果都挂在同一个 sec.cost 上。每次进入都复位：换项目 / 重进 = 重新复核，
           不能带着上一个项目的服务项行与「已复核」状态。 */
        const c = SOP_FORMS[orig];
        const sec = (c.sections || [])[0];
        c.afterDone = () => afterNodeDone(d, node);
        c.focus = (d.customer || d.name || "") + " · 综合评估";
        c.crumb = `工作台 / 商机：<b>${esc0(d.name || d.customer || "")}</b> / 综合评估`;
        c.wsTitle = `「成本复核」节点 · ${esc0(d.customer || d.name || "")}`;
        c.wsSub = `商机：${esc0(d.name || "")} · SOP 第 4/6 节点 · 负责：PM（马PM）`;
        if (sec) {
          /* 深拷贝：node.form 会进 projCache，页面上改服务项 / 加删行不能污染缓存 */
          const cost = (node.form && node.form.cost) || null;
          sec.cost = cost ? JSON.parse(JSON.stringify(cost)) : null;
          sec.costCheckDone = false;
          sec.costBudget = false;
          sec.costBudgetName = "";
          (sec.fields || []).forEach((f) => {
            f.v = undefined; f.human = false; f.ai = ""; f.srcText = "";
            f.preFiles = []; f.upFiles = [];
            if (f.opts) f.opts = f.opts.map((o) => Object.assign({}, o, { ai: false }));
          });
        }
        if (typeof SOP_UI !== "undefined") delete SOP_UI[orig];
      } else if (orig === "surveyResult") {        /* 维护踏勘结果：把项目信息与派单排期交给表单（踏勘日期 = 计划进场日） */
        const c = SOP_FORMS[orig];
        c.pid = d.id;
        c.project = {
          pid: d.id, name: d.name, customer: d.customer,
          station: /车棚/.test(d.name || "") ? "车棚" : "屋顶",
          dispatch: d.dispatch || null,
        };
        c.wsSub = `商机：${d.customer || ""} · SOP 第 3/6 节点 · 负责：踏勘技术员（SST）`;
        c.crumb = `工作台 / 商机：<b>${esc0(d.name || "")}</b> / 踏勘和尽调`;
        /* 派单排期 → 踏勘日期，场站类型 → 地块名称 / 电站类型，客户名 → 附件名。
           表单结构换成分组卡片后，这一步仍走原型里的 srPrep（字段按名字找，结构无关）。 */
        if (typeof srPrep === "function") srPrep(c, c.project);
        /* 办理页没有 bridge 会话（SUNFLOW_BRIDGE.sid 为空），afterNodeDone 里那条
           /api/{sid}/confirm 回写不会触发 —— 踏勘结果必须显式落库，否则提交完待办还在。 */
        c.afterDone = () => {
          fetch("/api/projects/" + encodeURIComponent(d.id) + "/done", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ task: "survey.result", role: "sst" }),
          }).catch(() => {}).then(() => afterNodeDone(d, node));
        };
      } else {
        SOP_FORMS[orig].afterDone = () => afterNodeDone(d, node);
      }
      /* 溯源与跟进记录回落原型自带的 R1–R5，不残留上一个项目的注册数据 */
      window.SF_SOURCES = {};
      window.SF_REC_CTX = null;
      /* 卫星定位：静态表单（intake / legalAssess / surveyResult…）也挂本项目站点坐标，
         顶栏 📍 与项目详情页「项目地址」的卫星定位窗同源 */
      const s0 = d.site || {};
      if (typeof SOP_FORMS !== "undefined" && SOP_FORMS[orig]) {
        SOP_FORMS[orig].geo = {
          name: s0.scope || d.name || d.customer || "",
          address: s0.addr || d.address || "",
          coord: s0.geo || "",
        };
      }
      if (typeof doSop === "function") doSop(orig); else showFormView(orig);
      /* doSop 有 1s 打字动画，等项目档案回链插到已渲染好的头部 */
      setTimeout(() => addProjectLink(d, node), 1500);
      return true;
    }
    const kind = "sf-" + d.id + "-" + node.key;
    registerRecords(d);                       /* 字段溯源 → 这个项目的跟进记录 */
    const conf = sopConfOf(d, node);
    /* 设计方案输出（DES · 2026-11-20）：三专业左导航 + 物料清单 / 服务项明细。
       版式（layout 与三节字段归属）与两张明细表都由后端 design_form_meta 给，
       这里只按名字把字段分到三节里（字段本身来自 design_output，不做 AI 预填），
       并把提交要用的 pid / task 挂到 conf 上。 */
    if (node.key === "assess.design") {
      /* 后端 node_form_meta("assess.design") 的返回值就是这份版式本身（不再套一层
         design 键）；用 layout==="design" 认领，避免误吃其他节点的 form。 */
      const dm = (node.form && node.form.layout === "design") ? node.form : null;
      const all = (conf.sections || []).reduce((acc, s) => acc.concat(s.fields || []), []);
      const byName = {};
      all.forEach((f) => { byName[f.n] = f; });
      conf.layout = (dm && dm.layout) || "design";
      conf.design = dm;
      conf.pid = d.id;
      conf.task = node.key;
      if (dm && Array.isArray(dm.sections) && dm.sections.length) {
        conf.sections = dm.sections.map((s) => ({
          t: s.t,
          services: !!s.services,
          fields: (s.fields || []).map((n) => byName[n]).filter(Boolean),
        }));
      }
    }
    /* 卫星定位：把本项目站点地址 / 坐标带给办理页「任务上下文」左侧的 📍 按钮，
       弹窗样式与项目详情页「项目地址」的卫星定位窗一致（前端伪卫星底图，不接真实地图）。 */
    const site0 = d.site || {};
    conf.geo = {
      name: site0.scope || d.name || d.customer || "",
      address: site0.addr || d.address || "",
      coord: site0.geo || "",
    };
    conf.afterDone = () => afterNodeDone(d, node);
    conf.ctxRows = ctxRowsOf(d, node);
    /* 项目地址卡：注册到原型 ADDR，页签 📍 与任务上下文就能指向这个项目的地址，
       而不是回落到原型写死的「宏发 · Roma」样例。 */
    const hasSite = !!(d.site && d.site.addr);
    if (hasSite && typeof ADDR !== "undefined") {
      ADDR[kind] = { ...d.site, key: kind, missing: !d.site.addr || d.site.addr === "地址待收集" };
    }
    SOP_FORMS[kind] = conf;
    /* 有地址就挂上对象上下文（页签出现 📍，任务上下文浮层显示本项目数据） */
    if (typeof SOP_CTX_KEY !== "undefined") SOP_CTX_KEY[kind] = hasSite ? kind : null;
    if (typeof SOP_UI !== "undefined") delete SOP_UI[kind];             /* 每次从待办进入都是干净的办理进度 */
    showFormView(kind);
    if (typeof wsMeta !== "undefined" && wsMeta["sop-" + kind]) {
      wsMeta["sop-" + kind].label = node.label;   /* 页签用节点短名，不用长标题 */
      if (typeof renderTabs === "function") renderTabs();
    }
    addProjectLink(d, node);
    say(`📋 已打开 <b>${esc0(d.customer)} · ${esc0(node.label)}</b> 的节点表单 · ${(node.fields || []).length} 项字段按来源分组，逐组「确认本组」后提交；计算项可点「AI 计算」复算。` +
        ((opts && opts.fromProject) ? "头部「🏗 项目档案」打开项目详情，并定位到这条待办所在的阶段节点。" : ""));
    return true;
  }

  async function openTodoNode(pid, key) {
    let d = projCache[pid];
    if (!d || d.live) {
      try {
        d = await jget("/api/projects/" + encodeURIComponent(pid) + (ROLE ? "?role=" + ROLE : ""));
      } catch (e) {
        if (typeof toast === "function") toast("⚠️", "项目详情加载失败：" + e.message);
        return;
      }
      if (!d.live) projCache[pid] = d;
    }
    const node = (d.timeline || []).find((x) => x.key === key);
    if (!node) {
      if (typeof toast === "function") toast("ℹ️", "该节点不在当前项目里，稍后自动刷新");
      return;
    }
    openSopNode(d, node);
  }

  async function openProjects() {
    let data;
    try {
      data = await jget("/api/projects" + (ROLE ? "?role=" + ROLE : "?role=ism"));
    } catch (e) {
      if (typeof toast === "function") toast("⚠️", "项目数据加载失败：" + e.message);
      say("⚠️ 项目数据加载失败：" + e.message + "（后端服务是否在运行？）");
      return;
    }
    if (typeof beginView !== "function" || typeof wsBody === "undefined") {
      if (typeof toast === "function") toast("⚠️", "工作区未就绪，请刷新页面后再试");
      return;
    }
    try {
      renderProjects(data);
    } catch (e) {
      console.warn("[projects] render failed:", e);
      if (typeof toast === "function") toast("⚠️", "项目视图渲染失败：" + e.message);
    }
  }

  function renderProjects(data) {
    const k = data.kpis || {};
    beginView("projects", "项目查看", "📁");
    if (typeof setCtx === "function") setCtx(null);
    if (typeof setMode === "function") setMode("free", "项目查看");
    if (typeof navActive === "function") navActive("overview");
    wsHead(`工作台 / <b>项目查看</b>`, "与我相关的项目",
      `共 ${k.total || 0} 个 · 相关口径：由我录入线索，或转商机时我为负责人 · 卡在你这 → 点进去直接办理；在别人手上 → 只读档案（节点数据可看可下载）`,
      "项目查看", "");
    wsBody.innerHTML = `
      <div class="kpi-cards" style="margin-bottom:12px;">
        <div class="kpi"><div class="k">相关项目</div><div class="v">${k.total || 0}</div><div class="d">流转主体是项目</div></div>
        <div class="kpi"><div class="k">等待我处理</div><div class="v" ${k.waiting_me ? 'style="color:var(--error-ink)"' : ""}>${k.waiting_me || 0}</div><div class="d ${k.waiting_me ? "down" : "up"}">${k.waiting_me ? "▲ 需要我推进" : "当前无"}</div></div>
        <div class="kpi"><div class="k">推进中（他人手上）</div><div class="v">${k.others || 0}</div><div class="d">可进入项目催办</div></div>
        <div class="kpi"><div class="k">已签约</div><div class="v">${k.done || 0}</div><div class="d">归档成单</div></div>
      </div>
      <div class="dash-grid" style="grid-template-columns:minmax(0,1.7fr) minmax(0,1fr);">
        <div class="dash-card" style="padding:2px 16px 8px;">
          ${(data.projects || []).map(projRow).join("")}
        </div>
        <div class="dash-card">
          <h3>🤖 Agent 项目洞察</h3>
          <div class="tl-item" style="padding-left:0; margin-left:0; border:none; padding-bottom:10px;">
            <div class="tl-t">点进项目会分两条路</div>
            <div class="tl-s">正卡在你这（等待我处理）→ 和点待办一样，直接进 SOP 节点办理页，一组一组确认；卡在别人手上 → 只读项目档案，逐节点回看当时的汇总复核表。</div>
          </div>
          <div class="tl-item" style="padding-left:0; margin-left:0; border:none; padding-bottom:10px;">
            <div class="tl-t">催办入口</div>
            <div class="tl-s">进入项目详情，可看到当前卡在谁手上，直接发起催办——流程不会因为你不办而停下，但会因为没人催而变慢。</div>
          </div>
          <div class="tl-item" style="padding-left:0; margin-left:0; border:none; padding-bottom:12px;">
            <div class="tl-t">全节点可回溯 · 可下载</div>
            <div class="tl-s">已流转节点都保留字段值、产生方式与来源原始单据；按汇总复核表逐行核对，单个节点或整个项目都能导出 CSV。未流转的节点只有表单模板，不含任何数据。</div>
          </div>
          <button class="btn-solid" id="projGoSop" style="width:100%; font-size:12px; padding:8px;">🚀 回到待办推进 SOP</button>
        </div>
      </div>`;
    if (typeof wsTop === "function") wsTop();
    wsBody.querySelectorAll("[data-proj]").forEach((el) => { el.onclick = () => openProject(el.dataset.proj); });
    const back = document.getElementById("projGoSop");
    if (back) back.onclick = () => {
      const card = [...document.querySelectorAll(".stall-card")].find((c) =>
        c.style.display !== "none" && (c.dataset.sftask || c.dataset.sfopen));
      if (card) card.click(); else if (typeof toast === "function") toast("✅", "当前没有等待你办理的 SOP 任务");
    };
    say(`📁 已打开<b>项目查看</b>：与你相关的 ${k.total || 0} 个项目，其中 <b>${k.waiting_me || 0} 个</b>等待你处理、${k.others || 0} 个在他人手上（可进入催办）。`);
  }

  /* 项目数据前端缓存：演示项目确认办结只改这份内存副本，后端的演示数据不受影响 */
  const projCache = {};

  /* opts.detail=true：强制进「项目详情档案」，不走「卡在你这 → 直接开节点表单」的近路。
   * 应用首页的项目列表用的是这条路（列表 → 详情 → 想办再点「去处理」），
   * 而「项目查看」列表保持原口径（能办就直接办，少一次跳转）。 */
  async function openProject(pid, focusTask, opts) {
    let d = projCache[pid];
    if (!d || d.live) {   /* 引擎实时项目每次重拉，保证看到的是引擎最新状态 */
      try {
        d = await jget("/api/projects/" + encodeURIComponent(pid) + (ROLE ? "?role=" + ROLE : ""));
      } catch (e) {
        if (typeof toast === "function") toast("⚠️", "项目详情加载失败：" + e.message);
        return;
      }
      if (!d.live) projCache[pid] = d;
    }
    /* 从「项目查看」点进项目分两种情况：
     * ① 项目正好卡在等我处理的节点 → 和点待办同一条路径，直接进节点办理页（一组一组确认）；
     * ② 项目在别人手上 / 已办结 → 只读项目档案：全流程节点可回看，已流转节点的数据按汇总复核表可看可下载。 */
    const hot = (d.timeline || []).find((t) => t.status === "active");
    const forceDetail = !!(opts && opts.detail);
    if (!forceDetail && !focusTask && !d.done && d.waiting_me && hot && isMine(hot)) {
      if (openSopNode(d, hot, { fromProject: true })) return;
    }
    renderProject(d, focusTask);
  }

  /* 对外一个入口：应用首页的项目列表点行 → /role/{role}?entry=home&proj=<pid>，
   * home-bridge.js 拿到这个钩子直接把详情页渲染出来（不用先落到「项目查看」列表再点一次）。 */
  window.SUNFLOW_OPEN_PROJECT = openProject;

  /* ---------- 0b. 左侧待办：由后端按「所有项目里等我处理的节点」现算 ----------
   * 为什么不再只信静态卡：静态卡是原型写死的 8 项，而待办的真实语义是「哪个项目卡在你这」。
   * 后端把引擎实时旅程 + 各项目 active 节点一起算，每条都带停留时长和交接语义；
   * 点击 → 实时旅程的节点走引擎确认，演示项目的节点直接进项目详情定位到那一节。
   * 卡面版式对齐原型：客户名 + 阶段 + 停滞天数，一行不多；交接语义（hint）放悬停提示。 */
  function todoCard(t) {
    const el = document.createElement("div");
    el.className = "stall-card";
    el.dataset.todo = t.id;
    el.title = (t.hint ? t.hint + "\n" : "") + "点击推进，表单将在中间工作区打开";
    const stage = t.task === "convert"
      ? (t.label || "线索转商机")                       /* 前置节点没有阶段名，用任务名（同原型） */
      : String(t.stage || t.label || "").replace(/^\d+\s*/, "");
    const days = t.task === "convert" ? "SOP 未明确" : "停滞 " + (t.days || 1) + " 天";
    const act = t.task === "convert" ? "去转商机" : "去推进";
    el.innerHTML = `
      <div class="stall-flag">${esc0(t.flag || "🚨")}</div>
      <div class="stall-body">
        <div class="stall-title">${esc0(t.customer)}</div>
        <div class="stall-meta"><span class="tag tag-node">${esc0(stage)}</span><span class="stall-days">${esc0(days)}</span></div>
      </div>
      <button class="stall-btn">${esc0(act)}</button>`;
    el.onclick = () => openTodo(t);
    return el;
  }

  function openTodo(t) {
    if (t.live) {
      /* 实时旅程：交给原型/引擎既有链路（转商机开表单、SOP 卡走确认办结），不重造一套。
       * 后端待办用的是 SOP 节点 key（如 ic.submit），原型静态卡用的是表单 kind
       * （如 intake），两套命名要经 KIND2TASK 反查一次；否则引擎推进到「完成初步沟通」
       * 时按 t.task 找不到卡，只会 toast 一下停在总览，看起来像「点不进表单」。
       * 静态卡此时是按「让位给后端待办」隐藏的，按钮被禁用过——先放开再点，
       * 否则原型那层 go() 会因为 disabled 直接吞掉这次点击。 */
      const kinds = Object.keys(KIND2TASK).filter((k) => KIND2TASK[k] === t.task);
      const keys = [t.task].concat(kinds);
      const card = keys.reduce(
        (found, k) => found || document.querySelector(
          '.stall-card[data-task="' + k + '"], .stall-card[data-sftask="' + k + '"]'),
        null);
      if (card) {
        const btn = card.querySelector(".stall-btn");
        if (btn) btn.disabled = false;
        card.click();
        return;
      }
      if (typeof toast === "function") toast("ℹ️", "「" + t.label + "」当前不在引擎等待中，稍后自动刷新");
      return;
    }
    /* 演示项目：直接打开这个节点的办理页（原型 SOP 表单视图），不是项目档案页 */
    openTodoNode(t.project_id, t.task);
  }

  /* 演示项目的节点办结只在前端生效（后端演示数据不动），但办过的那条待办不能再刷回来 */
  const DONE_LOCAL = {};
  function markLocalDone(pid, key) {
    (DONE_LOCAL[pid] = DONE_LOCAL[pid] || {})[key] = 1;
  }

  function renderTodos(todos) {
    const sec = document.querySelector(".rail-sec");   /* 第一个 rail-sec = 今日待办 */
    if (!sec) return;
    sec.querySelectorAll(".stall-card[data-todo]").forEach((el) => el.remove());
    const frag = document.createDocumentFragment();
    (todos || [])
      .filter((t) => !(DONE_LOCAL[t.project_id] && DONE_LOCAL[t.project_id][t.task]))
      .forEach((t) => frag.appendChild(todoCard(t)));
    sec.appendChild(frag);
  }

  function esc0(s) { return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }

  document.addEventListener("DOMContentLoaded", () => {
    /* ---------- 冷启动看板：快速开始卡的角色可见性 + 「项目查看」接线 ---------- */
    document.querySelectorAll(".qa[data-role]").forEach((q) => {
      const roles = (q.dataset.role || "").split(/\s+/).filter(Boolean);
      q.style.display = (!ROLE || roles.includes(ROLE)) ? "" : "none";
    });
    /* 快速开始卡的点击走「文档级捕获」接管：
     * 原型的点击是 document 上的委托，未知 data-qa 会兜底 doSop(k)（SOP_FORMS 里没有 projects → 报错无反应）。
     * 捕获阶段先于原型冒泡处理，且不依赖卡片是哪一次渲染出来的（切回总览会从缓存恢复 DOM）。 */
    const goFirstTodo = () => {
      const card = document.querySelector(".stall-card[data-todo]") ||
        [...document.querySelectorAll(".stall-card")].find((c) =>
          c.style.display !== "none" && !c.dataset.empty && c.dataset.task !== "visit" &&
          (c.dataset.sftask || c.dataset.sfopen || c.dataset.task));
      if (card) card.click();
      else {
        if (typeof toast === "function") toast("🎉", "当前没有流转到你手上的 SOP 任务");
        say("🎉 当前没有流转到你手上的 SOP 任务——可以去「项目查看」看看各项目卡在谁手上，需要的话催办。");
      }
    };
    document.addEventListener("click", (e) => {
      const qa = e.target && e.target.closest ? e.target.closest(".qa") : null;
      if (!qa) return;
      /* 冷启动定制瓦片（data-qa-cold）：动作由 data-act 指定，捕获阶段接管并阻断原型委托 */
      if (qa.dataset.qaCold) {
        const act = qa.dataset.act;
        if (act === "sop") { e.preventDefault(); e.stopPropagation(); goFirstTodo(); }
        else if (act === "projects") { e.preventDefault(); e.stopPropagation(); openProjects(); }
        else if (act === "lead" && typeof send === "function") { e.preventDefault(); e.stopPropagation(); send("录入一条新线索：华威科技，能源展名片"); }
        else if (act === "dash" && typeof send === "function") { e.preventDefault(); e.stopPropagation(); send("打开本月的数据看板"); }
        else { e.preventDefault(); e.stopPropagation(); if (typeof toast === "function") toast("🧪", "演示占位：真实系统接入后开放"); }
        return;
      }
      const k = qa.dataset.qa;
      if (k === "projects") {
        e.preventDefault();
        e.stopPropagation();
        openProjects();
      } else if (k === "sop") {
        /* 优先点第一条待办卡（后端现算的 data-todo）；没有则退回静态引擎卡；
         * visit 是拜访日程卡，不算 SOP 任务 */
        e.preventDefault();
        e.stopPropagation();
        goFirstTodo();
      }
    }, true);

    if (!ROLE || !info) return;   /* "/" 汇总视图：只做上面的接线，不做角色过滤 */

    const railTitle = document.querySelector(".rail-title");

    /* ---------- 0.5 冷启动首页增强（设计稿 design/role-home.html v3 落地，10 角色全覆盖） ----------
     * 原型结构零改动：Hero/能力条插在总览视图顶部（wsBody 重建后由 MutationObserver 重挂），
     * KPI 与快速开始按角色重写内容（ISM 保留原型六卡与原 KPI），左栏加「✦ AI 今日判断」。
     * 动态位：待办数 / 焦点阶段（停滞最久的待办，无待办回落到角色本职阶段）/ 拜访时间，全部现算。
     * 静态位（h1 句式 / Hero 副文案 / 标签 / 能力条 / 两种工作方式 / AI 判断话术 / KPI / 瓦片）取自设计稿 v3。 */
    const STAGE_NO = { "初步沟通": 1, "测算与报价": 2, "踏勘和尽调": 3, "综合评估": 4, "意向合同签署": 5, "签约完成": 6 };
    /* h1: 待办数的句式按角色定；stage: 没有停滞待办时环形仪表回落到的「本职阶段」；
     * quick 瓦片第 4 位是动作：sop=点第一条待办 / projects=项目查看 / lead=录入线索 / dash=数据看板 / demo=演示占位 */
    const COLD_HOME_ALL = {
      ism: {
        pos: "你的岗位",
        h1: (n) => `今天有 <b>${n} 项待办</b> 等你推进`,
        sub: `<i>Agent 已按停滞时长排好优先级</i>，左侧点开即可推进`,
        stage: { no: "05", name: "意向合同签署" },
        tags: ['AI 静默填充 <b>68%</b> 字段', "门禁自动把关", "Agent 主动盯办"],
        caps: [
          ["◈", "SOP 全流程编排", "6 阶段 · 21 个节点，<b>门禁</b>自动把关，不过审不流转"],
          ["✦", "AI 静默填充", "已替你预填 <b>68%</b> 字段，每一格都能<b>溯源</b>到那次沟通"],
          ["◎", "Agent 主动盯办", "<b>3 个</b>项目卡在别人手上，已备好催办话术"],
        ],
        ways: [
          ["推进 SOP 时（流程执行者）", "定位到商机时顶部显示<b>项目地址与派生数据</b>；中间工作区随任务切换形态，右侧 Agent 常驻指挥。"],
          ["脱离 SOP 时（随身助手）", "画像、记录、话术、看板——<b>工作区形态随你那句话变</b>。"],
        ],
        railNote: "恒力纺织最急：客户已回签扫描件，<b>只差你确认归档</b>，签完 05 就闭环。",
        subHead: "AI 原生 CRM · 一条光伏 EPC 的 6 段 SOP，从线索到签约全由 AI 编排，你只做决策与签署",
        kpis: null,   /* ISM 保留原型 4 张 KPI */
        quick: null,  /* ISM 保留原型六卡（拜访/推进SOP/录线索/项目/记录/看板） */
      },
      sm: {
        pos: "你的岗位",
        h1: (n) => `今天有 <b>${n} 份</b> 初步沟通等你过审`,
        sub: `其中 <i>1 份已超 24h SLA</i> · 通过后自动开启「测算与报价」并通知报价员认领`,
        stage: { no: "01", name: "初步沟通审核" },
        tags: ['AI 预审 <b>16</b> 项字段', "超时自动预警", "过审自动开 02"],
        caps: [
          ["◈", "SOP 全流程编排", "你是门禁角色：<b>不过审，后续 5 个阶段</b>一个都不会启动"],
          ["✦", "AI 预审", "字段完成度、口径冲突、溯源缺口，<b>AI 先过一遍</b>"],
          ["◎", "SLA 盯办", "超 24h 未审自动标红，并推给提交人与你的主管"],
        ],
        ways: [
          ["推进 SOP 时（门禁）", "你的一句话决定 <b>后续 5 个阶段是否启动</b>；退回件回到销售手上，SLA 计时暂停。"],
          ["脱离 SOP 时（质检）", "翻线索池质量、看审核效率、查口径冲突，<b>AI 先把可疑项标出来</b>。"],
        ],
        railNote: "宏发机械已超 24h SLA，<b>先过审再处理其余</b>，它卡住的是 02 的开启。",
        subHead: "AI 原生 CRM · 每份初步沟通都由 AI 预审、你只做通过或退回，通过即自动开下一段 SOP",
        kpis: [["2", "待我审核", "1 份已超时", "down"], ["5", "今日已过审", "▲ 4 通过 / 1 退回", "up"], ["3.6", "平均审核时长", "h · 目标 ≤ 4h", "up"], ["18", "线索池", "▲ 6 本周新增", "up"]],
        quick: [
          ["✅", "待我审核", "2 份 · 1 份已超 SLA", "sop"],
          ["🔍", "线索池", "18 条 · 6 条本周新增", "demo"],
          ["🧠", "AI 预审报告", "16 项字段完成度与口径冲突", "demo"],
          ["⏱", "SLA 预警", "超 24h 自动标红 · 连续 3 周达标", "demo"],
          ["📊", "审核看板", "通过率与平均时长", "demo"],
          ["📁", "项目查看", "与我相关的项目 · 全节点信息", "projects"],
        ],
      },
      iq: {
        pos: "你的岗位",
        h1: (n) => `今天有 <b>${n} 个项目</b> 在你手上`,
        sub: `天马精工的报价单待签署确认 · <i>威盛包装的踏勘等你派单</i>，对方接单前还能改派`,
        stage: { no: "02", name: "测算与报价" },
        tags: ['PPA 敏感性 <b>3 组</b>', "踏勘派单待确认", "接单前可改派"],
        caps: [
          ["◈", "SOP 全流程编排", "<b>认领即负责人</b>，负责人一路继承到踏勘派单"],
          ["✦", "AI 测算", "PPA / IRR / 毛利三张表自动跑，<b>红线自动比对</b>"],
          ["◎", "派单盯办", "选人 + 排期后派单，<b>对方接单前任务一直挂在你手上</b>"],
        ],
        ways: [
          ["推进 SOP 时（报价执行者）", "认领即负责人：<b>负责人一路继承到踏勘分配</b>，交接有据可查。"],
          ["脱离 SOP 时（算手）", "跑 PPA、比竞品报价、看毛利，<b>一句话出一版新报价</b>。"],
        ],
        railNote: "天马精工今天签完，<b>03 能提前 2 天开</b>；踏勘分配别忘了继承负责人。",
        subHead: "AI 原生 CRM · 从认领到报价单签署，AI 跑完 3 组 PPA 敏感性，你只确认口径与让价空间",
        kpis: [["2", "待认领", "1 个未认领超 1 天", "down"], ["3", "报价中", "今明到期 1 个", ""], ["8", "本月出单", "▲ 3 环比", "up"], ["1.8", "平均出具", "天 · 目标 ≤ 2 天", "up"]],
        quick: [
          ["💰", "报价任务池", "2 个待认领 · 3 个报价中", "sop"],
          ["🧮", "PPA 测算", "210 kWp · 3 组敏感性", "demo"],
          ["📍", "分配踏勘", "威盛包装 · 2.6 MWp", "sop"],
          ["✍️", "待签报价单", "天马精工 · 今天到期", "sop"],
          ["📄", "报价单库", "8 份 · 支持一键导出", "demo"],
          ["📊", "报价看板", "毛利与中标率趋势", "demo"],
        ],
      },
      sst: {
        pos: "你的岗位",
        h1: (n) => `今天有 <b>${n} 个站点</b> 要跑`,
        sub: `威盛包装 09:00 · <i>接单后 4 小时内有雨</i>，Agent 已把屋面承重与并网点列为必测项`,
        stage: { no: "03", name: "踏勘和尽调" },
        tags: ["离线踏勘表", "照片即回填", "实测直连 IRR"],
        caps: [
          ["◈", "SOP 全流程编排", "接单前任务仍挂分配人，<b>接单后负责人变更为你</b>"],
          ["✦", "AI 预填实测", "历史同类项目数据先填一遍，<b>现场只改差异项</b>"],
          ["◎", "并行盯办", "你回填完这条支线，<b>尽调那条才可能汇合</b>"],
        ],
        ways: [
          ["推进 SOP 时（执行者）", "接单 → 实测 → 回填，<b>每一步都写回同一条 SOP 支线</b>。"],
          ["脱离 SOP 时（技术眼）", "查历史同类屋面、比承重方案、看并网条件。"],
        ],
        railNote: "今日站点有雨，<b>建议 09:00 前完成屋面实测</b>，下午回填不赶。",
        subHead: "AI 原生 CRM · 踏勘单自动派到你手上，现场拍照即回填，实测数据直接进技经模型",
        kpis: [["1", "待接单", "威盛包装 · 今日 09:00", ""], ["2", "在勘", "本周排期 3 站", ""], ["6", "本月完成", "▲ 2 环比", "up"], ["3.2", "平均周期", "天 · 目标 ≤ 4 天", "up"]],
        quick: [
          ["📥", "待我接单", "威盛包装 · 2.6 MWp", "sop"],
          ["📍", "我的踏勘", "2 个在勘 · 本周 3 站", "demo"],
          ["📝", "结果回填", "盛丰电子待回填 4 张照片", "sop"],
          ["🗂", "同类屋面档案", "历史承重与并网数据", "demo"],
          ["📁", "项目查看", "与我相关的项目 · 全节点信息", "projects"],
          ["📊", "踏勘统计", "周期与问题类型分布", "demo"],
        ],
      },
      sol: {
        pos: "你的岗位",
        h1: (n) => `今天有 <b>${n} 个项目</b> 等你派人和出方案`,
        sub: `盛丰电子卡在分配 2 天 · <i>它后面还压着 PMO、法务∥财务、技经、投决</i>`,
        stage: { no: "04", name: "综合评估 · 分配" },
        tags: ["技术路线可对比", "方案复用推荐", "交付窗口倒排"],
        caps: [
          ["◈", "SOP 全流程编排", "你是固定分配人，<b>指定人员可多人协同</b>"],
          ["✦", "AI 推荐", "按技术路线相似度 + 团队在途量<b>推荐接单人</b>"],
          ["◎", "工期倒排", "投决日期反推方案交付窗口，<b>晚一天就标红</b>"],
        ],
        ways: [
          ["推进 SOP 时（分配者）", "你定人，<b>方案输出由指定人员办</b>，你只确认技术路线。"],
          ["脱离 SOP 时（技术方案脑）", "比技术路线、算成本拆分、复用旧方案骨架。"],
        ],
        railNote: "盛丰电子每拖 1 天，<b>投决窗口后移 1 天</b>，建议今天定人。",
        subHead: "AI 原生 CRM · 综合评估的前两步由你定人定方案，AI 按团队负荷推荐接单人",
        kpis: [["2", "待分配", "1 个已超 2 天", "down"], ["3", "方案输出中", "本周交付 2 个", ""], ["5", "本月投决通过", "▲ 1 环比", "up"], ["83", "方案通过率", "% · 近 10 个项目", "up"]],
        quick: [
          ["👤", "待我分配", "2 个 · 1 个超 2 天", "sop"],
          ["📐", "方案输出", "华威科技 · 初稿 70%", "sop"],
          ["♻️", "同类方案复用", "按技术路线相似度推荐", "demo"],
          ["🛤", "技术路线对比", "彩钢瓦 / 车棚 / 地面", "demo"],
          ["📁", "项目查看", "与我相关的项目 · 全节点信息", "projects"],
          ["📊", "方案看板", "通过率与交付周期", "demo"],
        ],
      },
      pmo: {
        pos: "你的岗位",
        h1: (n) => `资料与投决 · 今天有 <b>${n} 项</b> 等你处理`,
        sub: `盛丰电子缺环评批复 · <i>华威科技已可排 11-06 投决</i>，五个角色 + PM 待通知`,
        stage: { no: "04", name: "综合评估 · 投决" },
        tags: ['资料完整率 <b>92%</b>', "投决倒排提醒", "门禁自动阻断"],
        caps: [
          ["◈", "SOP 全流程编排", "资料是门禁：<b>不齐，法务/财务的并行评估不会启动</b>"],
          ["✦", "AI 收资", "按项目类型自动生成资料清单，<b>缺哪份点哪份</b>"],
          ["◎", "会议编排", "按评估完成度<b>自动推荐投决日期与参会人</b>"],
        ],
        ways: [
          ["推进 SOP 时（中枢）", "你补一份资料，<b>两个并行支线同时解锁</b>；评估齐了才排投决。"],
          ["脱离 SOP 时（组合视角）", "看全公司在途项目、卡点分布、投决通过率。"],
        ],
        railNote: "华威科技资料已齐，<b>今天发通知即可锁定 11-06 投决</b>。",
        subHead: "AI 原生 CRM · 你是综合评估的中枢，资料不齐评估就不启动，评估齐了你排投决",
        kpis: [["4", "待补资料", "涉及 2 个项目", "down"], ["2", "待组织投决", "最早 11-06", ""], ["92", "资料完整率", "% · ▲ 4pt", "up"], ["3", "本周投决", "场 · 通过率 67%", ""]],
        quick: [
          ["🗂", "资料完整度", "4 项缺口 · 2 个项目", "sop"],
          ["🗓", "投决排期", "2 场待排 · 本周 3 场", "sop"],
          ["📊", "项目组合看板", "7 个在途 · 18.6 MWp", "demo"],
          ["🚧", "全流程卡点", "哪些项目卡在谁手上", "demo"],
          ["📁", "项目查看", "与我相关的项目 · 全节点信息", "projects"],
          ["📝", "会议纪要", "投决结论自动归档", "demo"],
        ],
      },
      fl: {
        pos: "你的岗位",
        h1: (n) => `今天有 <b>${n} 份</b> 合规评估等你出结论`,
        sub: `你和财务是并行支线，<i>你这条先出结论，整体就能早一天</i>进技经`,
        stage: { no: "04", name: "综合评估 · 法务" },
        tags: ['条款比对 <b>AI 先跑</b>', "高风险 1 项", "并行不排队"],
        caps: [
          ["◈", "SOP 全流程编排", "与财务并行：<b>谁先出结论都不影响对方</b>"],
          ["✦", "AI 条款比对", "EMC/租赁协议逐条比标准模板，<b>差异自动标红</b>"],
          ["◎", "风险归档", "高风险项<b>自动带进投决会专项说明</b>"],
        ],
        ways: [
          ["推进 SOP 时（并行支线）", "你出结论，<b>财务那条同时推进</b>；两条都完成才汇合进技经。"],
          ["脱离 SOP 时（条款眼）", "查模板差异、翻风险库、比对历史同类合同。"],
        ],
        railNote: "盛丰电子 8.2 条是<b>唯一高风险项</b>，其余 2 处可接受，建议会上说明。",
        subHead: "AI 原生 CRM · 合同条款由 AI 先比标准模板，你只判风险等级与是否放行",
        kpis: [["2", "待我评估", "1 份今日到期", "down"], ["14", "本月完成", "▲ 3 环比", "up"], ["1.2", "平均时长", "天 · 目标 ≤ 2 天", "up"], ["1", "高风险项目", "需投决会专项说明", ""]],
        quick: [
          ["⚖️", "待我评估", "2 份 · 1 份今日到期", "sop"],
          ["📄", "合同模板", "EMC / 租赁 / 施工 3 类标准版", "demo"],
          ["🚩", "风险条款库", "37 条历史高风险条款", "demo"],
          ["📊", "评估看板", "时长与风险分布", "demo"],
          ["📁", "项目查看", "与我相关的项目 · 全节点信息", "projects"],
          ["📝", "已出结论", "14 份 · 可一键导出", "demo"],
        ],
      },
      fin: {
        pos: "你的岗位",
        h1: (n) => `今天有 <b>${n} 份</b> 财务评估等你出结论`,
        sub: `盛丰电子 IRR 8.1% 贴红线 · <i>补贴退坡假设一变，结论就翻</i>，需你定口径`,
        stage: { no: "04", name: "综合评估 · 财务" },
        tags: ["IRR 自动比对", '敏感性 <b>3 组</b>', "并行不排队"],
        caps: [
          ["◈", "SOP 全流程编排", "与法务并行，<b>结论合并后一起进技经</b>"],
          ["✦", "AI 测算", "IRR / 回收期 / 现金流自动跑，<b>红线自动报警</b>"],
          ["◎", "敏感性", "补贴退坡、用电量下滑等 <b>3 组情形一键出表</b>"],
        ],
        ways: [
          ["推进 SOP 时（并行支线）", "口径一变，<b>下游技经全得重算</b>——所以你先定口径再出结论。"],
          ["脱离 SOP 时（算账脑）", "跑敏感性、比项目经济性、看毛利与回款。"],
        ],
        railNote: "补贴退坡若按 3 年算，<b>IRR 掉到 7.6%</b>，建议会上给出双口径。",
        subHead: "AI 原生 CRM · IRR 与现金流由 AI 先算，你只定口径、判是否过红线",
        kpis: [["2", "待我评估", "1 份今日到期", "down"], ["13", "本月完成", "▲ 2 环比", "up"], ["1", "IRR 未达标", "低于红线 8%", "down"], ["1.4", "平均时长", "天 · 目标 ≤ 2 天", "up"]],
        quick: [
          ["📊", "待我评估", "2 份 · 1 份今日到期", "sop"],
          ["🎛", "敏感性分析", "退坡 / 用电下滑 3 组情形", "demo"],
          ["🚨", "红线监控", "IRR 低于 8% 自动标红", "demo"],
          ["📈", "财务看板", "毛利与回款趋势", "demo"],
          ["📁", "项目查看", "与我相关的项目 · 全节点信息", "projects"],
          ["📝", "已出结论", "13 份 · 可一键导出", "demo"],
        ],
      },
      des: {
        pos: "你的岗位",
        h1: (n) => `今天有 <b>${n} 个项目</b> 等技经结论`,
        sub: `华威科技 IRR 9.1% 已达标 · <i>你的结论直接决定能不能上投决会</i>`,
        stage: { no: "04", name: "综合评估 · 技经" },
        tags: ['IRR 红线 <b>8%</b>', "同类项目对标", "成本拆分自动"],
        caps: [
          ["◈", "SOP 全流程编排", "技经是投决的上游：<b>你出结论当天，PMO 才会排投决</b>"],
          ["✦", "AI 测算", "EPC 成本自动拆分，<b>与同类项目逐项对标</b>"],
          ["◎", "红线比对", "低于 8% 自动标红<b>并给出优化建议</b>"],
        ],
        ways: [
          ["推进 SOP 时（技术判官）", "你的结论就是 <b>投决会的入场券</b>，低于红线要写优化路径。"],
          ["脱离 SOP 时（算手）", "跑 IRR、拆成本、比同类项目技术路线。"],
        ],
        railNote: "华威科技钢构成本高 4%，<b>有 1 条优化路径可省 €18k</b>。",
        subHead: "AI 原生 CRM · 方案由你出，技经由 AI 先算，你只判红线与技术一致性",
        kpis: [["2", "待我技经", "1 个已等 1 天", "down"], ["9", "本月技经", "▲ 2 环比", "up"], ["78", "IRR 达标率", "% · 红线 8%", ""], ["2.0", "平均出具", "天 · 目标 ≤ 2 天", "up"]],
        quick: [
          ["📐", "待我技经", "2 个 · 1 个已等 1 天", "sop"],
          ["🔎", "同类项目对标", "EPC 成本逐项比价", "demo"],
          ["📚", "技术方案库", "彩钢瓦 / 车棚 / 地面", "demo"],
          ["📊", "技经看板", "达标率与优化空间", "demo"],
          ["📁", "项目查看", "与我相关的项目 · 全节点信息", "projects"],
          ["📝", "已出结论", "9 份 · 可一键导出", "demo"],
        ],
      },
      pm: {
        pos: "你的岗位",
        h1: (n) => `今天有 <b>${n} 个项目</b> 等你立项`,
        sub: `华威科技 11-04 投决通过 · <i>立项材料已从纪要抽好</i>，只差项目号与里程碑`,
        stage: { no: "04", name: "综合评估 · 立项" },
        tags: ["立项包自动生成", "项目号规则", "里程碑倒排"],
        caps: [
          ["◈", "SOP 全流程编排", "立项是最后一关：<b>立项完成 → 意向合同签署 → 正式签约</b>"],
          ["✦", "AI 成包", "投决纪要自动抽成立项包，<b>项目号按规则生成</b>"],
          ["◎", "交付倒排", "开工、并网、运维交接<b>三段里程碑自动倒排</b>"],
        ],
        ways: [
          ["推进 SOP 时（签发者）", "立项一签，<b>流程回到销售手上签意向合同</b>，交付同时启动。"],
          ["脱离 SOP 时（交付视角）", "看在途项目健康度、资源冲突、并网节点。"],
        ],
        railNote: "华威立项一签，<b>陈经理那边就能签意向合同</b>，别让销售空等。",
        subHead: "AI 原生 CRM · 投决通过后立项由你签发，立项完成即回销销售签意向合同",
        kpis: [["2", "待我立项", "1 个已通过投决", "down"], ["4", "本月立项", "▲ 1 环比", "up"], ["1.5", "平均立项", "天 · 目标 ≤ 2 天", "up"], ["7", "在途项目", "18.6 MWp 总装机", ""]],
        quick: [
          ["🚀", "待我立项", "2 个 · 1 个已通过投决", "sop"],
          ["📁", "在途项目", "7 个 · 18.6 MWp", "projects"],
          ["🗓", "里程碑倒排", "从投决日期反推三段节点", "demo"],
          ["📈", "交付看板", "开工 / 并网 / 运维交接", "demo"],
          ["📄", "立项档案", "可一键导出立项包", "demo"],
          ["🧭", "项目查看", "与我相关的项目 · 全节点信息", "projects"],
        ],
      },
    };
    const COLD_HOME = COLD_HOME_ALL[ROLE] || null;
    const coldHomeOn = !!COLD_HOME && !!info && !HUB;   /* ism2 走集团入口版，不套冷启动 Hero */
    if (coldHomeOn) document.body.classList.add("sf-cold-home");
    if (HUB) document.body.classList.add("sf-hub");
    const WAY_NOTE = "同一个 Agent：推进 SOP 时是流程执行者，脱离 SOP 时是随身助手——工作区形态随你那句话变。";

    function ringSVG(done) {
      const R = 62, C = 2 * Math.PI * R, seg = C / 6, gap = 5;
      let arcs = "";
      for (let i = 0; i < 6; i++) {
        const cur = i === done - 1, past = i < done - 1;
        const col = cur ? "#5eead4" : past ? "rgba(138,180,255,.55)" : "rgba(255,255,255,.13)";
        arcs += `<circle cx="80" cy="80" r="${R}" fill="none" stroke="${col}" stroke-width="${cur ? 9 : 7}" stroke-linecap="round" ` +
          `stroke-dasharray="${seg - gap} ${C - (seg - gap)}" stroke-dashoffset="${-i * seg}" transform="rotate(-90 80 80)"${cur ? ' filter="url(#sfGlow)"' : ""}/>`;
      }
      return `<svg width="160" height="160" viewBox="0 0 160 160" aria-hidden="true">
        <defs><filter id="sfGlow" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
        </filter></defs>
        <circle cx="80" cy="80" r="76" fill="none" stroke="rgba(255,255,255,.12)" stroke-width="1" stroke-dasharray="2 7"/>
        <circle cx="80" cy="80" r="52" fill="none" stroke="rgba(255,255,255,.07)" stroke-width="1"/>
        ${arcs}</svg>`;
    }

    /* 焦点阶段 = 停滞最久的待办所在阶段；没有待办时回落到角色本职阶段（设计稿 ring），阶段号补零成 01-06 */
    function coldStage() {
      const cards = [...document.querySelectorAll(".stall-card[data-todo]")].filter((c) => c.style.display !== "none");
      let best = null, bestDays = -1;
      cards.forEach((c) => {
        const m = ((c.querySelector(".stall-days") || {}).textContent || "").match(/停滞\s*(\d+)\s*天/);
        const d = m ? +m[1] : 0;
        if (d > bestDays) { bestDays = d; best = c; }
      });
      const name = best ? ((best.querySelector(".tag-node") || {}).textContent || "").trim() : "";
      if (name) return { name, no: String(STAGE_NO[name] || COLD_HOME.stage.no).padStart(2, "0") };
      return { name: COLD_HOME.stage.name, no: String(COLD_HOME.stage.no).padStart(2, "0") };
    }

    function railNoteHTML() {
      const cards = [...document.querySelectorAll(".stall-card[data-todo]")].filter((c) => c.style.display !== "none");
      if (cards.length) {
        /* 设计稿的「AI 今日判断」话术点名了当前在办的客户 → 直接采用；否则按第一条待办现算 */
        const names = cards.map((c) => ((c.querySelector(".stall-title") || {}).textContent || "").trim()).filter(Boolean);
        const lead = COLD_HOME.railNote.split(/[，。；：,;·]/)[0];
        if (names.some((n) => lead.includes(n))) return COLD_HOME.railNote;
      } else {
        return "当前没有流转到你手上的任务 · 引擎一推进就会出现在这里。";
      }
      const top = cards[0];
      const cust = ((top.querySelector(".stall-title") || {}).textContent || "").trim();
      const stage = ((top.querySelector(".tag-node") || {}).textContent || "").trim();
      const hint = (top.title || "").split("\n")[0];
      return "<b>" + esc0(cust) + "</b>（" + esc0(stage) + "）最急" + (hint ? "：" + esc0(hint) : "，左侧点开即可推进");
    }

    function heroHTML(total, st, visitTxt) {
      /* 待办为 0 时不要写成「今天有 0 项」——换成空态句，读起来才像话 */
      const headline = total > 0 ? COLD_HOME.h1(total) : "今天暂无待办，<b>Agent 在替你盯流程</b>";
      return `<div class="sf-hero">
        <div class="sf-glow2"></div><div class="sf-beam"></div>
        <div class="sf-hero-l">
          <div class="sf-eyebrow"><span class="sf-pulse"></span>${COLD_HOME.pos} · <b>${st.no} ${esc0(st.name)}</b><em>·</em>AI 就绪</div>
          <h1>${headline}</h1>
          <p>${visitTxt}${COLD_HOME.sub}</p>
          <div class="sf-hero-tags">${COLD_HOME.tags.map((t) => `<span class="sf-htag"><span class="d"></span>${t}</span>`).join("")}</div>
        </div>
        <div class="sf-hero-r">${ringSVG(+st.no)}
          <div class="sf-ring-txt"><div class="n">${st.no}<small>/06</small></div><div class="s">${esc0(st.name)}</div></div>
        </div>
      </div>`;
    }

    /* 总览视图在时挂/更新 Hero。
     * 写不写由数据签名（dataset.sig）决定——不能用 innerHTML 全串比对：
     * 模板串与浏览器序列化串有细微差异时会「永远不相等」，写一次触发一次
     * MutationObserver，形成无限重写循环（wsBody 观察器盯着自己）。 */
    function mountColdHome(total) {
      if (!coldHomeOn) return;
      const body = document.getElementById("wsBody");
      if (!body || !document.getElementById("ovGreet")) return;
      const t = total == null ? lastTodoCount : total;
      const st = coldStage();
      /* 用 data-role 判定，而不是 style.display：角色过滤晚于首次挂载，
       * 只看 display 会在别的角色页上误判成「有拜访卡」，日程第一行就串了。 */
      const visit = [...document.querySelectorAll('.stall-card[data-task="visit"]')]
        .find((c) => c.style.display !== "none" && (!c.dataset.role || c.dataset.role === ROLE));
      const tm = visit ? ((visit.querySelector(".stall-title") || {}).textContent || "").match(/(\d{1,2}:\d{2})/) : null;
      const visitTxt = visit ? (tm ? tm[1] : "稍后") + "有一次客户拜访 · " : "";
      let host = body.querySelector(".sf-hero-host");
      if (!host) {
        host = document.createElement("div");
        host.className = "sf-hero-host";
        host.dataset.sig = "";
        document.getElementById("ovGreet").before(host);
      }
      const sig = t + "|" + st.no + st.name + "|" + (visitTxt || "-");
      if (host.dataset.sig !== sig) {
        host.dataset.sig = sig;
        host.innerHTML = heroHTML(t, st, visitTxt) + capsHTML();
      }
      mountKpis();
      mountQuick();
      const note = document.querySelector(".sf-rail-note");
      if (note) {
        const noteTxt = railNoteHTML();
        if (note.dataset.note !== noteTxt) {
          note.dataset.note = noteTxt;
          note.innerHTML = '<div class="hd">✦ 已按优先级排好</div>' + noteTxt;
        }
      }
    }

    function capsHTML() {
      return `<div class="sf-caps">${COLD_HOME.caps.map((c) => `<div class="sf-cap"><div class="ic">${c[0]}</div><div>
        <div class="t">${c[1]}</div><div class="d">${c[2]}</div></div></div>`).join("")}</div>`;
    }

    /* KPI 四格按角色改写（设计稿 v3 的口径）。ISM 配 null → 保留原型四格。
     * 只在总览视图改：项目查看等视图也复用 .kpi-cards，靠 #ovGreet 在场判断。
     * 签名防重写循环同 Hero。 */
    function mountKpis() {
      if (!COLD_HOME.kpis) return;
      const body = document.getElementById("wsBody");
      const wrap = body && document.getElementById("ovGreet") && body.querySelector(".kpi-cards");
      if (!wrap) return;
      const sig = COLD_HOME.kpis.map((k) => k.join("|")).join(";");
      if (wrap.dataset.coldSig === sig) return;
      wrap.dataset.coldSig = sig;
      wrap.innerHTML = COLD_HOME.kpis.map((k) =>
        `<div class="kpi"><div class="k">${k[1]}</div><div class="v">${k[0]}</div><div class="d ${k[3] || ""}">${k[2]}</div></div>`
      ).join("");
    }

    /* 快速开始六瓦片按角色重写（设计稿 v3）。ISM 配 null → 保留原型六卡。
     * 瓦片动作挂在 data-act 上，由文档级捕获监听器接管（原型委托对未知 data-qa 会兜底 doSop 报错）。
     * 第一张 act=sop 的瓦片带上 #sopQaSub，副标题继续由 syncQaSub 跟真实待办走。 */
    function mountQuick() {
      if (!COLD_HOME.quick) return;
      const body = document.getElementById("wsBody");
      const grid = body && document.getElementById("ovGreet") && body.querySelector(".qa-grid");
      if (!grid) return;
      const sig = COLD_HOME.quick.map((q) => q.join("|")).join(";");
      if (grid.dataset.coldSig !== sig) {
        grid.dataset.coldSig = sig;
        grid.innerHTML = COLD_HOME.quick.map((q) =>
          `<button class="qa" data-qa-cold="1" data-act="${q[3]}"><span class="q-ico">${q[0]}</span><span>` +
          `<span class="q-t">${q[1]}</span><br><span class="q-s">${q[2]}</span></span></button>`
        ).join("");
        /* id 只能有一个：第一张 sop 瓦片的副标题挂 #sopQaSub，继续由 syncQaSub 跟真实待办走 */
        const firstSop = grid.querySelector('.qa[data-act="sop"] .q-s');
        if (firstSop) firstSop.id = "sopQaSub";
      }
      syncQaSub();
      /* 没有待办时，sop 瓦片的副标题也要跟着空——否则 Hero 说「暂无待办」、瓦片写「2 份已超 SLA」自相矛盾 */
      const s = grid.querySelector("#sopQaSub");
      if (s && !document.querySelector(".stall-card[data-todo]") && s.textContent !== "当前没有待办") {
        s.textContent = "当前没有待办";
      }
    }

    /* 「Agent 的两种工作方式」卡：换成双块版式（与设计稿一致，探针不依赖其文案）。
     * 一页一角色，ways 文案不会变；卡片从缓存恢复时 .sf-way 仍在 → 直接返回，避免重写 DOM 触发观察器 */
    function mountWays() {
      if (!coldHomeOn) return;
      const card = [...document.querySelectorAll(".ov-card")].find((x) => {
        const h = x.querySelector("h3");
        return h && h.textContent.includes("两种工作方式");
      });
      if (!card || card.querySelector(".sf-way")) return;
      const p = card.querySelector("p");
      if (p) p.remove();
      card.insertAdjacentHTML("beforeend",
        COLD_HOME.ways.map((w) => `<div class="sf-way"><div class="wt"><span class="dot"></span>${w[0]}</div><div class="wd">${w[1]}</div></div>`).join("") +
        `<div class="sf-way-note">${WAY_NOTE}</div>`);
    }

    /* ---------- 0.6 集团入口版工作台（/role/ism2）----------
     * 定位迁移：从「AI 原生 CRM 工作台」→「集团统一入口里的个人工作台」。
     * 同一个人在不同业务领域各有身份与待办（CRM / 供应链 / 项目推进），首页要把三边合成一个队列：
     *   · CRM 域仍走真实待办（.stall-card[data-todo]，点开仍是同一张表单，功能零变化）
     *   · 供应链 / 项目推进为演示行（模块未接入），只为把「跨域」这件事摆出来
     * 页面结构由本函数生成，视觉全部在 skin-ism2.css —— 换风格不碰这里。 */
    const HUB_TERR = {
      crm: { name: "CRM", hint: "客户 / 报价 / 合同" },
      sc: { name: "供应链", hint: "采购 / 到货 / 供应商" },
      prj: { name: "项目推进", hint: "并网 / 验收 / 工期" },
    };
    /* 演示用的跨领域待办：原型的「跨域」演示行（PO-2841 供应链采购单）已下线——
     * 业务口径收窄为「处理队列只收 CRM 域」，供应链条目不再进队列，领域页签也一并取消。
     * 机制（terr / kind / 徽标 / 环的分段弧）保留：将来接入真数据，只需往这里塞条目。 */
    const HUB_DEMO = [];
    /* ---------- 队列里的两类「非标准待办」----------
     * 队列不只有「分到我头上的 SOP 待办」，还有两类按角色权限展示的数据：
     *   待认领（HUB_POOL）：公共任务池里的活，谁认领归谁（抢单）。角色没有认领权限 → 不配置 → tab 不渲染。
     *     becomes = 认领后这条变成什么待办（转入「我的待办」时的卡面）。
     *   可发起（HUB_START）：这个角色能从 0 发起的 SOP 起点（无中生有）。角色不能发起 → 不配置 → tab 不渲染。
     *     act = lead 走真实录入线索链路；act = say 由 Agent 给这个角色口径的发起说明。
     * 没写进表里的角色 = 两种权限都没有（如 iq/sst/fl/fin/des 是流程中角色，不发起 SOP；
     * pmo/pm 是分发与立项的一方，不从公共池抢单）。 */
    const HUB_POOL = {
      ism: [
        { terr: "crm", flag: "🧭", pool: "踏勘任务池", title: "踏勘任务待接单", stage: "待接单 · 3 站",
          hint: "威盛包装 / 盛丰电子 / 天马精工 · 本周内需排出首站", who: "本组 4 人可见",
          becomes: { flag: "🧭", title: "踏勘任务 3 站 · 待排期", stage: "踏勘排期", hint: "接单后 24h 内排出首站时间 · 屋面资料已附" },
          say: "已从【踏勘任务池】认领 <b>3 站踏勘任务</b>——排期 SLA 从现在起算（24h 内排出首站时间），屋面资料和现场联系人已放进你的待办。" },
      ],
      sm: [
        { terr: "crm", flag: "📥", pool: "审核池", title: "待审件 2 份", stage: "待认领",
          hint: "AI 预审已过 · 认领即开始计 SLA", who: "销管组 3 人可见",
          becomes: { flag: "✅", title: "待审件 2 份 · 人工复核", stage: "审核中", hint: "SLA 24h 起算 · 宏发机械那份优先" },
          say: "已认领 <b>2 份待审件</b>——SLA 24h 起算。宏发机械字段完成度 92% 但装机容量口径冲突，建议先审这份。" },
      ],
      iq: [
        { terr: "crm", flag: "💰", pool: "报价任务池", title: "报价单 2 单", stage: "待认领",
          hint: "踏勘报告已齐 · 认领后 24h 内出报价", who: "报价组 3 人可见",
          becomes: { flag: "💰", title: "报价单 2 单 · 测算中", stage: "报价制作", hint: "PPA 模板已预载 · 24h SLA" },
          say: "已从【报价任务池】认领 <b>2 单</b>——踏勘报告和屋面照片都齐，PPA 测算模板已预载，24h SLA 起算。" },
      ],
      sst: [
        { terr: "crm", flag: "📍", pool: "踏勘工单池", title: "踏勘工单 2 站", stage: "待认领",
          hint: "威盛包装 / 盛丰电子 · 按片区认领", who: "踏勘组 5 人可见",
          becomes: { flag: "📍", title: "踏勘 2 站 · 排期中", stage: "踏勘执行", hint: "两站直线 18km · 建议同日" },
          say: "已认领 <b>2 站踏勘</b>——两站直线 18km，建议排在同一天；威盛有雨，承重必测项已标。" },
      ],
      sol: [
        { terr: "crm", flag: "📐", pool: "方案任务池", title: "华威科技 2.8 MWp 方案", stage: "待认领",
          hint: "初稿要求本周出", who: "方案组 3 人可见",
          becomes: { flag: "📐", title: "华威科技方案 · 初稿", stage: "方案输出", hint: "彩钢瓦骨架可复用 · 本周交" },
          say: "已认领 <b>华威科技方案</b>——「彩钢瓦-夹具式」骨架可复用，只改容量与屋顶分区，初稿排进本周。" },
      ],
      fl: [
        { terr: "crm", flag: "⚖️", pool: "法务评估池", title: "合同评估 2 份", stage: "待认领",
          hint: "盛丰电子 8.2 条命中高风险", who: "法务 2 人可见",
          becomes: { flag: "⚖️", title: "合同评估 2 份 · 进行中", stage: "法务评估", hint: "高风险条款已标红" },
          say: "已认领 <b>2 份评估</b>——盛丰电子这份命中并网延期免责条款，按风险条款库第 1 类给修改建议。" },
      ],
      fin: [
        { terr: "crm", flag: "📊", pool: "财务评估池", title: "财务评估 2 份", stage: "待认领",
          hint: "1 份贴红线区（8.0–8.3%）", who: "财务 2 人可见",
          becomes: { flag: "📊", title: "财务评估 2 份 · 测算中", stage: "财务评估", hint: "贴线那份按退坡 3 年重算" },
          say: "已认领 <b>2 份财务评估</b>——贴线那份按补贴退坡 3 年情形重算，给双口径结论。" },
      ],
      des: [
        { terr: "crm", flag: "🧮", pool: "技经任务池", title: "技经任务 2 个", stage: "待认领",
          hint: "华威 EPC 比价 + 威盛加固测算", who: "设计组 4 人可见",
          becomes: { flag: "🧮", title: "技经 2 个 · 进行中", stage: "技经分析", hint: "先核钢构用量优化路径" },
          say: "已认领 <b>2 个技经任务</b>——华威科技 EPC 比均值高 4%，先核钢构用量那条优化路径。" },
      ],
      /* pmo / pm：他们是分发与立项的一方，不从公共池抢单 → 不配置，tab 不渲染 */
    };
    const HUB_START = {
      ism: [
        { flag: "📝", title: "录入线索", hint: "名片 / 展会秒建档 · 走线索 SOP", act: "lead" },
        { flag: "🚀", title: "新建商机", hint: "已有客户直接开商机流程", act: "say",
          say: "「新建商机」直接从客户档案开单：选客户 → 填容量与用电 → 自动挂踏勘申请。客户主数据接入后，这里就是从 0 到 1 的起点。" },
      ],
      sm: [
        { flag: "📥", title: "批量导入线索", hint: "展会名单 Excel 一次入池", act: "say",
          say: "「批量导入」支持 Excel 名单直接入线索池：自动去重、按片区预分配给销售，导入报告实时出。" },
      ],
      sol: [
        { flag: "🧪", title: "发起技术评审", hint: "对方案初稿开评审流", act: "say",
          say: "「发起技术评审」选方案稿 → 自动拉设计 / 财务 / 法务三方的评审任务，结论归档到方案版本。" },
      ],
      pmo: [
        { flag: "🗓", title: "发起投决评审会", hint: "锁定项目直接排会", act: "say",
          say: "「发起投决会」选项目 → 自动生成评审材料清单，缺口项直接 @责任人，排期同步进日历。" },
      ],
      pm: [
        { flag: "🚀", title: "发起立项", hint: "投决通过后从 0 建档", act: "say",
          say: "「发起立项」从投决结论一键建档：里程碑倒排、采购申请、施工排期三条线同时拉起来。" },
      ],
      /* iq / sst / fl / fin / des：流程中角色，任务由上游分发，不直接发起 SOP → 不配置，tab 不渲染 */
    };
    /* 运行时状态：认领过的池条目（config 不动），和认领后转入「我的待办」的行 */
    const hubPoolTaken = new Set();
    const hubClaimed = [];
    function hubPoolLeft() {
      return (HUB_POOL[ROLE] || []).map((p, i) => Object.assign({ pidx: i }, p)).filter((p) => !hubPoolTaken.has(p.pidx));
    }

    /* 角色能力卡（千人千面）：同一套工作台骨架，按 ROLE 拼不同的能力卡。
     * [图标, 名称, 副标题(现状), 动作]
     *   sop      → 打开左侧第一项待办（和「逐条处理」同链路）
     *   projects → 项目查看（原型 beginView，新开一页）
     *   visit    → 拜访准备卡（左栏 data-task=visit 那张，点开就是原来的拜访视图）
     *   lead / dash → 交给 Agent 走原型原有动作
     *   agent    → Agent 在这个角色口径下给一段具体结论（话术见 HUB_TOOL_SAY）
     * 顺序按「这个角色今天最可能点的」排：办事 > 查底稿 > 看板。 */
    const HUB_TOOLS = {
      ism: [
        ["🎯", "客户拜访准备", "宏发机械 · 10:30", "visit"],
        ["🚀", "推进 SOP 任务", "同左侧第一项待办", "sop"],
        ["📁", "项目查看", "3 个在途 · 全节点", "projects"],
        ["📝", "录入线索", "名片 / 展会秒建档", "lead"],
        ["📊", "数据看板", "漏斗与转化趋势", "dash"],
      ],
      sm: [
        ["✅", "待我审核", "2 份 · 1 份超 SLA", "sop"],
        ["🔍", "线索池", "18 条 · 6 条本周新增", "agent"],
        ["🧠", "AI 预审报告", "16 项字段与口径冲突", "agent"],
        ["⏱", "SLA 预警", "超 24h 自动标红", "agent"],
        ["📁", "项目查看", "与我相关的项目", "projects"],
      ],
      iq: [
        ["💰", "报价任务池", "2 待认领 · 3 报价中", "sop"],
        ["🧮", "PPA 测算", "210 kWp · 3 组敏感性", "agent"],
        ["📍", "分配踏勘", "威盛包装 · 2.6 MWp", "sop"],
        ["✍️", "待签报价单", "天马精工 · 今天到期", "sop"],
        ["📁", "项目查看", "3 个在途 · 全节点", "projects"],
      ],
      sst: [
        ["📥", "待我接单", "威盛包装 · 今日 09:00", "sop"],
        ["📍", "我的踏勘", "2 个在勘 · 本周 3 站", "agent"],
        ["📝", "结果回填", "盛丰电子 4 张照片", "sop"],
        ["🗂", "同类屋面档案", "历史承重与并网", "agent"],
        ["📁", "项目查看", "与我相关的项目", "projects"],
      ],
      sol: [
        ["👤", "待我分配", "2 个 · 1 个超 2 天", "sop"],
        ["📐", "方案输出", "华威科技 · 初稿 70%", "sop"],
        ["🛤", "技术路线对比", "彩钢瓦 / 车棚 / 地面", "agent"],
        ["♻️", "同类方案复用", "按相似度推荐", "agent"],
        ["📁", "项目查看", "与我相关的项目", "projects"],
      ],
      pmo: [
        ["🗂", "资料完整度", "4 项缺口 · 2 个项目", "sop"],
        ["🗓", "投决排期", "2 场待排 · 本周 3 场", "sop"],
        ["📊", "项目组合看板", "7 个在途 · 18.6 MWp", "agent"],
        ["🚧", "全流程卡点", "谁手上压着事", "agent"],
        ["📁", "项目查看", "与我相关的项目", "projects"],
      ],
      fl: [
        ["⚖️", "待我评估", "2 份 · 1 份今日到期", "sop"],
        ["📄", "合同模板", "EMC / 租赁 / 施工", "agent"],
        ["🚩", "风险条款库", "37 条历史高风险", "agent"],
        ["📊", "评估看板", "时长与风险分布", "agent"],
        ["📁", "项目查看", "与我相关的项目", "projects"],
      ],
      fin: [
        ["📊", "待我评估", "2 份 · 1 份今日到期", "sop"],
        ["🎛", "敏感性分析", "退坡 / 用电下滑 3 组", "agent"],
        ["🚨", "红线监控", "IRR < 8% 自动标红", "agent"],
        ["📈", "财务看板", "毛利与回款趋势", "agent"],
        ["📁", "项目查看", "与我相关的项目", "projects"],
      ],
      des: [
        ["📐", "待我技经", "2 个 · 1 个已等 1 天", "sop"],
        ["📚", "技术方案库", "18 套 · 3 类屋顶", "agent"],
        ["🔎", "同类项目对标", "EPC 成本逐项比价", "agent"],
        ["📊", "技经看板", "达标率与优化空间", "agent"],
        ["📁", "项目查看", "与我相关的项目", "projects"],
      ],
      pm: [
        ["🚀", "待我立项", "2 个 · 1 个已过投决", "sop"],
        ["📁", "在途项目", "7 个 · 18.6 MWp", "projects"],
        ["🗓", "里程碑倒排", "从投决反推三段", "agent"],
        ["📈", "交付看板", "开工 / 并网 / 运维", "agent"],
        ["📄", "立项档案", "一键导出立项包", "agent"],
      ],
    };
    /* Agent 口径：点能力卡不是弹「演示占位」，而是当场给这个角色的一句话结论。
     * 只给真正有专属知识的那几张写；其余走通用兜底（带出副标题里的现状）。 */
    const HUB_TOOL_SAY = {
      "客户拜访准备": "宏发机械 · 张经理 <b>10:30</b>：近 3 次沟通、屋面照片、竞品报价（€0.098）已经并成一页简报；话术备了两条线——<b>电价上涨怎么算</b>、<b>并网周期怎么保</b>。",
      "PPA 测算": "210 kWp、自发自用 80%，三档电价跑完：€0.102 / €0.098 / €0.094 对应 IRR <b>9.4% / 8.7% / 7.9%</b>——第三档跌破 8% 红线，<b>让价空间到 €0.096 为止</b>。",
      "风险条款库": "37 条历史高风险条款按命中频次排：并网延期免责 12 次、电价调整机制 9 次、屋顶产权瑕疵 7 次。<b>盛丰电子这次命中的就是第 1 类</b>，合同 8.2 条。",
      "合同模板": "EMC / 租赁 / 施工 3 类标准版（2026-09 修订）。盛丰电子用的是<b>租赁版 v3</b>，与你手上这份有 <b>2 处条款差异</b>，已标红。",
      "技术方案库": "彩钢瓦 / 车棚 / 地面 3 类共 18 套。华威科技 2.8 MWp 与「彩钢瓦-夹具式-2025-11」<b>相似度 86%</b>，复用骨架能省 2 天出图。",
      "同类项目对标": "华威科技 vs 6 个同类：EPC 成本 €0.62/W，<b>比均值高 4%</b>（钢构用量 +11%），有 1 条优化路径可省 <b>€18k</b>。",
      "敏感性分析": "补贴退坡按 3 年 / 5 年 / 不退三种情形：IRR <b>7.6% / 8.1% / 8.9%</b>。3 年情形下盛丰电子不达标，建议会上<b>给双口径</b>。",
      "红线监控": "本月 13 份财务评估：1 份低于红线（盛丰电子 <b>7.6%</b>），另有 2 份在 8.0–8.3% 的贴线区，补贴退坡假设一变就掉出去。",
      "全流程卡点": "7 个在途项目里 3 个卡在交接：盛丰电子等 PMO 补环评、华威科技等法务出结论、天马精工等你排投决。",
      "项目组合看板": "7 个在途 · <b>18.6 MWp</b>：4 个在评估、2 个待投决、1 个本周并网；本季投决通过率 <b>67%</b>。",
      "AI 预审报告": "今天 2 份待审件：宏发机械字段完成度 92%，但<b>装机容量与屋面面积口径冲突</b>；另一份缺并网方式，建议退回补。",
      "SLA 预警": "宏发机械已超 <b>26h</b>（SLA 24h），再拖会连带 02 阶段顺延；连续 3 周达标记录会在今天断。",
      "我的踏勘": "今天 2 站在勘：威盛包装 09:00（有雨，屋面湿滑，承重必测）、盛丰电子下午；两站直线距离 18km，建议先去威盛。",
      "同类屋面档案": "同区域彩钢瓦屋面 12 例：平均承重余量 18%，其中 3 例因檩条锈蚀改加固——威盛包装这栋建于 2011 年，建议按加固方案预留。",
      "技术路线对比": "三条路线并排：彩钢瓦夹具式 €0.58/W、车棚 €0.79/W、地面 €0.51/W；威盛包装屋面荷载只够夹具式，车棚要另做基础。",
      "同类方案复用": "威盛包装与「彩钢瓦-夹具式-2025-11」相似度 <b>91%</b>，技术路线、并网方案可直接复用，只需改容量与屋顶分区。",
    };

    let hubFilter = "all";   /* 一级：业务域（all / crm / sc）。没有二级——
     * 待认领 / 可发起不是层级，是队列里两类特殊「条目」，跟在 CRM 待办后面，靠徽标与按钮区分。 */
    let hubLastSig = "";
    let hubBriefOpen = false;      /* Hero 里的「展开判断」：四档详情，默认收起 */

    function hubCards() {
      return [...document.querySelectorAll(".stall-card[data-todo]")].filter((c) => c.style.display !== "none");
    }
    function hubItems() {
      const real = hubCards().map((c) => {
        const days = (((c.querySelector(".stall-days") || {}).textContent || "").match(/停滞\s*(\d+)/) || [])[1];
        return {
          terr: "crm",
          flag: ((c.querySelector(".stall-flag") || {}).textContent || "🚨").trim(),
          title: ((c.querySelector(".stall-title") || {}).textContent || "").trim(),
          stage: ((c.querySelector(".tag-node") || {}).textContent || "").trim(),
          hint: ((c.querySelector(".stall-days") || {}).textContent || "").trim(),
          days: days ? +days : 0,
          task: (c.dataset.todo || "").split(":")[1] || "",     /* 节点 key，判断话术按它选模板 */
          rawHint: (c.title || "").split("\n")[0].trim(),       /* 悬停里那条交接语义 */
          el: c,
        };
      });
      /* 顺序：真实 CRM 待办 → 刚认领转入的 → 跨域演示行 */
      return real.concat(hubClaimed, HUB_DEMO.map((d) => Object.assign({ demo: true, el: null }, d)));
    }

    function hubGreetWord() {
      const h = new Date().getHours();
      return h < 6 ? "凌晨好" : h < 12 ? "上午好" : h < 14 ? "中午好" : h < 18 ? "下午好" : "晚上好";
    }
    function hubDateTxt() {
      const D = new Date(), WK = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];
      return (D.getMonth() + 1) + "月" + D.getDate() + "日 " + WK[D.getDay()];
    }

    /* ---------- AI 今日判断：不是待办罗列，是 Agent 的判断 ----------
     * 四档内容，按「谁最需要眼球」排：
     *   最急 = 停滞最久的 CRM 待办，话术按节点 key 走模板（为什么急 + 怎么收），不是复述卡面；
     *   风险 = 供应链域判断（demo 行自带 judge）；
     *   建议 = 项目推进域判断（demo 行自带 judge）；
     *   监控 = 和待办无关也能说话：阶段堵点 / 节奏建议 / 漏斗观察，按现算数据挑一条。 */
    const HUB_JUDGE = {
      "ic.submit": () => "只缺变压器容量一项——今天 10:30 拜访当面补，见完就能提交审核，别让单子在 01 停满 3 天。",
      "contract.sign": () => "只差你确认归档——客户已回签、条款（€82,400 / €0.102）都在桌上，签完 05 就闭环，回款节奏别卡在最后一步。",
      "closing.sign": () => "合同已经签完了——AI 把完成摘要、状态依据和 3 条遗留事项都摊好了，你核对一遍点办结，这单今天就成单。",
      "quote.sign": () => "单子已经做好，你签个字就能发——报价多压一天，客户就多一分改主意的空间。",
      "survey.dd": () => "尽调资料可以并行先收——踏勘组还在实测，尽调不闭环，后面的报价和评估都排不进去。",
      "convert": () => "线索已停 3 天——新鲜度就 72 小时，趁客户还记得我们，今天把它转进商机池。",
    };
    function hubJudgeTop(t) {
      const f = HUB_JUDGE[t.task];
      const base = f ? f(t) : "「" + esc0(t.stage) + "」已停 " + t.days + " 天——" + esc0(t.rawHint || "左侧点开即可推进");
      return "<b>" + esc0(t.title) + "</b>（停 " + t.days + " 天）" + base;
    }
    /* 监控线：和待办无关也能说话——先看阶段堵点，再把数据指标（转化率）接上，
     * 最后给一句动作。纯待办复述不算监控。 */
    function hubWatchLine(crm) {
      const by = {};
      crm.forEach((i) => { by[i.stage] = (by[i.stage] || 0) + 1; });
      const worst = Object.keys(by).map((k) => [k, by[k]]).sort((a, b) => b[1] - a[1])[0];
      if (worst && worst[1] >= 2) {
        return "堵点在「" + esc0(worst[0]) + "」：" + worst[1] + " 单都卡在这儿——同一环节积压越久，到报价段漏得越多（本月 58%，比上月 -6pp），今天集中清一批。";
      }
      const near = crm.filter((i) => /意向|签约|签署/.test(i.stage));
      const far = crm.filter((i) => /初步|测算|踏勘|尽调|线索/.test(i.stage));
      if (near.length && far.length) {
        return "本月报价转化率 58%（比上月 -6pp），而你手上的 " + crm.length + " 单里有 " + near.length + " 单正卡在临门一脚（" +
          near.map((i) => esc0(i.title)).join("、") + "）——尾段挤压直接拖回款，上午先签这两单，长流程留到下午。";
      }
      return "本月新增商机 12 个、报价转化率 58%（比上月 -6pp）：报价段是主要流失口，待办清完建议核一下那几单的报价配比。";
    }
    function hubJudgeLine(k, tag, text) {
      return '<div class="hub-j ' + k + '"><span class="hub-j-tag">' + tag + '</span><span class="hub-j-x">' + text + "</span></div>";
    }
    function hubBriefHTML(items) {
      const crm = items.filter((i) => i.terr === "crm");
      const lines = [];
      const top = crm.slice().sort((a, b) => b.days - a.days)[0];
      if (top) lines.push(hubJudgeLine("hot", "最急", hubJudgeTop(top)));
      items.filter((i) => i.terr === "sc" && i.judge).forEach((i) => lines.push(hubJudgeLine("risk", "风险", "<b>" + esc0(i.title.split(" ")[0]) + "</b>：" + esc0(i.judge))));
      items.filter((i) => i.kind === "prj" && i.judge).forEach((i) => lines.push(hubJudgeLine("tip", "建议", "<b>" + esc0(i.title) + "</b>：" + esc0(i.judge))));
      /* 非销售角色：判断末行换成「这个角色自己的盯办口径」（各角色冷启动页那句 AI 判断），
       * 而不是继续念销售的转化率——千人千面在判断区也要成立。 */
      if (ROLE !== "ism" && COLD_HOME && COLD_HOME.railNote) {
        lines.push(hubJudgeLine("role", "角色", "<b>" + esc0(info.name) + "视角</b>：" + COLD_HOME.railNote));
      } else {
        const watch = hubWatchLine(crm);
        if (watch) lines.push(hubJudgeLine("watch", "监控", watch));
      }
      /* 「待办清空」这类状态放最后：折叠态只露一行时，露出的应该是判断，不是空态 */
      if (!top) lines.push(hubJudgeLine("calm", "状态", "CRM 域今天没有卡在你手上的事——上面几条是 Agent 盯到的跨域动向。"));
      return lines.join("");
    }

    /* 角色能力卡：一条横带，左边写清「这是按你的角色拼的」，右边 5 张卡。
     * 卡片数量固定 5 张（不同角色换内容，不换骨架），高度才稳。 */
    function hubToolsHTML() {
      const list = HUB_TOOLS[ROLE] || [];
      if (!list.length) return "";
      const tiles = list.map((t) =>
        '<button class="hub-tool" data-tool="1" data-act="' + esc0(t[3]) + '" data-name="' + esc0(t[1]) +
        '" data-sub="' + esc0(t[2]) + '"><span class="ht-ic">' + t[0] + '</span>' +
        '<span class="ht-b"><span class="ht-t">' + esc0(t[1]) + '</span>' +
        '<span class="ht-s">' + esc0(t[2]) + "</span></span></button>").join("");
      return '<section class="hub-tools"><div class="hub-tools-h" title="按你的角色拼装，不是所有人的工作台都长这样">' +
        '<div class="ht-h-t">快速开始 <em>' + list.length + " 项</em></div>" +
        '<div class="ht-h-r">' + esc0(info.name) + "</div></div>" +
        '<div class="hub-tools-g">' + tiles + "</div></section>";
    }
    /* 点能力卡：能真办的直接办（办事 > 查底稿 > 看板），办不了的由 Agent 当场给结论 */
    function hubToolRun(btn) {
      const act = btn.dataset.act || "agent";
      const name = btn.dataset.name || "";
      if (act === "sop") { if (typeof goFirstTodo === "function") goFirstTodo(); return; }
      if (act === "projects") { openProjects(); return; }
      if (act === "visit") {
        const v = [...document.querySelectorAll('.stall-card[data-task="visit"]')].find((c) => c.style.display !== "none");
        if (v) { v.click(); return; }
      }
      if (act === "lead" && typeof send === "function") { send("录入一条新线索：华威科技，能源展名片"); return; }
      if (act === "dash" && typeof send === "function") { send("打开本月的数据看板"); return; }
      const text = HUB_TOOL_SAY[name] ||
        ("已按「" + esc0(name) + "」的口径准备好：" + esc0(btn.dataset.sub || "") + "。真实模块接入后，这里直接打开它自己的页面。");
      if (typeof toast === "function") toast("✦", name + " · Agent 已准备好");
      if (typeof say === "function") say("✦ <b>「" + esc0(name) + "」</b> " + text);
    }

    /* 右侧「今日」：小日历 + 最近的日程（日程直接读左栏那张拜访卡，数据同源） */
    function hubCalHTML() {
      const D = new Date(), y = D.getFullYear(), m = D.getMonth();
      const first = new Date(y, m, 1);
      const lead = (first.getDay() + 6) % 7;               /* 周一为首列 */
      const days = new Date(y, m + 1, 0).getDate();
      const marks = { [D.getDate()]: 1, [Math.min(days, D.getDate() + 2)]: 1, [Math.min(days, D.getDate() + 5)]: 1 };
      let cells = "";
      for (let i = 0; i < lead; i++) cells += '<i class="hub-cal-pad"></i>';
      for (let d = 1; d <= days; d++) {
        const cls = "hub-cal-d" + (d === D.getDate() ? " on" : "") + (marks[d] ? " mk" : "");
        cells += '<i class="' + cls + '">' + d + "</i>";
      }
      return '<div class="hub-cal-h">' + y + "年" + (m + 1) + "月</div>" +
        '<div class="hub-cal-w"><span>一</span><span>二</span><span>三</span><span>四</span><span>五</span><span>六</span><span>日</span></div>' +
        '<div class="hub-cal-g">' + cells + "</div>";
    }
    function hubAgendaHTML() {
      /* 用 data-role 判定，而不是 style.display：角色过滤晚于首次挂载，
       * 只看 display 会在别的角色页上误判成「有拜访卡」，日程第一行就串了。 */
      const visit = [...document.querySelectorAll('.stall-card[data-task="visit"]')]
        .find((c) => c.style.display !== "none" && (!c.dataset.role || c.dataset.role === ROLE));
      const raw = visit ? ((visit.querySelector(".stall-title") || {}).textContent || "").trim() : "";
      const m = raw.match(/(\d{1,2}:\d{2})\s*(.*)$/);
      /* 有拜访卡（销售线）就用真实日程；其余角色没有外出安排，第一行给「今天的正事」——
       * 不能硬套销售的拜访日程，那会让法务/技经的页面第一眼就是错的。 */
      const all = window.SUNFLOW_HUB_ITEMS || [];
      const crmN = all.filter((i) => i.terr === "crm").length;
      const time = visit ? (m ? m[1] : "10:30") : "10:00";
      const what = visit ? (m && m[2] ? m[2] : "拜访宏发机械 · 张经理")
        : (crmN ? "集中处理今日待办 · " + crmN + " 项"
          : all.length ? "处理跨域待办 · " + all.length + " 项" : "今日无待办 · 处理跨域事项");
      const sub = visit ? "CRM 域 · Agent 已备好资料与话术" : "CRM 域 · Agent 已按停滞时长排好顺序";
      return '<div class="hub-ag"><span class="hub-ag-t">' + time + '</span><div><div class="hub-ag-w">' + esc0(what) + "</div>" +
        '<div class="hub-ag-s">' + sub + "</div></div></div>" +
        '<div class="hub-ag muted"><span class="hub-ag-t">14:00</span><div><div class="hub-ag-w">采购周会 · 供应商异常复盘</div>' +
        '<div class="hub-ag-s">供应链域 · 平台日程</div></div></div>' +
        '<div class="hub-ag muted"><span class="hub-ag-t">16:30</span><div><div class="hub-ag-w">威盛并网验收对接会</div>' +
        '<div class="hub-ag-s">项目推进域 · 平台日程</div></div></div>' +
        '<div class="hub-week">本周 3 场会 · 2 个跨域协同 · 1 个里程碑待确认</div>';
    }

    /* ============ 千人千面的骨架 ============
     * 不是所有人的工作台都长一样：
     *  - right：右栏放什么。"today" = 日历+日程（跑外勤/要排期的岗）；
     *    其余 key 走 HUB_PANELS 换成这个角色自己的面板（法务看条款雷达、财务盯红线…），
     *    日历不是标配，案头岗不给。
     *  - band：pmo/pm 用「项目/投决横带」替掉右栏，队列拿满宽。
     *  - 「快速开始栏」位置固定：Hero 下面第一屏就能看见（各角色一致，不埋到底部）。
     *    骨架的差异靠右栏面板 / 横带 / 要不要日历区分，不靠把能力条挪走。 */
    const HUB_LAYOUT = {
      ism: { right: "today" },                 /* 销售：拜访排期就是命 */
      sst: { right: "today" },                 /* 踏勘：现场排期同理 */
      sm:  { right: "gate" },                  /* 销管：门禁概览 */
      iq:  { right: "calc" },                  /* 报价员：PPA 测算速览 */
      sol: { right: "team" },                  /* 方案负责人：团队分工 */
      pmo: { band: "pmo" },                    /* PMO：项目/投决横带 + 全宽队列，无右栏 */
      fl:  { right: "clause" },                /* 法务：条款雷达 */
      fin: { right: "redline" },               /* 财务：红线监控 */
      des: { right: "scheme" },                /* 设计：方案速查 */
      pm:  { band: "pm" },                     /* PM：交付横带 + 全宽队列，无右栏 */
    };
    /* 右侧面板内容：静态底稿 + 实时口径各一半。都返回 {t:标题, s:副题, b:正文HTML} */
    const HUB_PANELS = {
      gate: () => ({ t: "门禁概览", s: "今日 09:30 更新",
        b: '<div class="hub-kpis"><div><b>3</b><i>待我审</i></div><div><b>2</b><i>今日已审</i></div>' +
           '<div><b>2.1h</b><i>平均耗时</i></div><div><b>92%</b><i>一次通过</i></div></div>' +
           '<div class="hub-pv"><span class="hub-pv-k">恒力纺织 · 收资审核</span><span class="hub-pv-v ok">已通过</span></div>' +
           '<div class="hub-pv"><span class="hub-pv-k">联盛家居 · 意向合同</span><span class="hub-pv-v ok">已通过</span></div>' +
           '<div class="hub-pv"><span class="hub-pv-k">华威科技 · 尽调收资</span><span class="hub-pv-v warn">SLA 剩 4h</span></div>' }),
      calc: () => ({ t: "PPA 测算速览", s: "宏发机械 · 三档电价",
        b: '<div class="hub-bar"><span>€0.102</span><div class="hub-bar-t"><i style="width:86%"></i></div><b>IRR 9.4%</b></div>' +
           '<div class="hub-bar"><span>€0.096</span><div class="hub-bar-t"><i style="width:72%"></i></div><b>IRR 8.7%</b></div>' +
           '<div class="hub-bar bad"><span>€0.090</span><div class="hub-bar-t"><i style="width:58%"></i></div><b>IRR 7.9% ⚠</b></div>' +
           '<div class="hub-pnote">第三档跌破红线（8%）——让价到 €0.096 为止，再低要上会。</div>' }),
      team: () => ({ t: "方案分工", s: "在途 4 个方案",
        b: '<div class="hub-pv"><span class="hub-pv-k">王工 · 联盛家居</span><span class="hub-pv-v">初设中 · 在途 2</span></div>' +
           '<div class="hub-pv"><span class="hub-pv-k">陈工 · 华威科技</span><span class="hub-pv-v">待踏勘回填</span></div>' +
           '<div class="hub-pv"><span class="hub-pv-k">可派单</span><span class="hub-pv-v ok">赵工 / 钱工 空闲</span></div>' +
           '<div class="hub-pnote">投决 11-12 倒排：联盛方案最晚 11-08 出稿，晚一天标红。</div>' }),
      ic: () => ({ t: "投决排期", s: "按资料完成度推荐",
        b: '<div class="hub-pv"><span class="hub-pv-k">11-12（周三）</span><span class="hub-pv-v ok">恒力纺织 · 资料齐</span></div>' +
           '<div class="hub-pv"><span class="hub-pv-k">11-14（周五）</span><span class="hub-pv-v warn">联盛家居 · 差法务结论</span></div>' +
           '<div class="hub-pv"><span class="hub-pv-k">待定</span><span class="hub-pv-v">华威科技 · 尽调 60%</span></div>' +
           '<div class="hub-pnote">两场会的议程与参会人草稿已备好，点头即可发。</div>' }),
      clause: () => ({ t: "条款雷达", s: "近 90 天高风险条款命中",
        b: '<div class="hub-bar"><span>并网延期免责</span><div class="hub-bar-t"><i style="width:92%"></i></div><b>12 次</b></div>' +
           '<div class="hub-bar"><span>电价调整机制</span><div class="hub-bar-t"><i style="width:70%"></i></div><b>9 次</b></div>' +
           '<div class="hub-bar bad"><span>屋顶产权瑕疵</span><div class="hub-bar-t"><i style="width:54%"></i></div><b>7 次</b></div>' +
           '<div class="hub-pnote">盛丰电子 8.2 条命中第 1 类——标准函模板已附在评估单里。</div>' }),
      redline: () => ({ t: "红线监控", s: "在途项目 IRR vs 红线 8%",
        b: '<div class="hub-bar"><span>恒力纺织</span><div class="hub-bar-t"><i style="width:88%"></i></div><b>9.6%</b></div>' +
           '<div class="hub-bar"><span>联盛家居</span><div class="hub-bar-t"><i style="width:74%"></i></div><b>8.8%</b></div>' +
           '<div class="hub-bar bad"><span>华威科技</span><div class="hub-bar-t"><i style="width:57%"></i></div><b>7.9% ⚠</b></div>' +
           '<div class="hub-pnote">华威跌破红线：电价敏感性 ±0.5 分，建议压 EPC 价或上会说明。</div>' }),
      scheme: () => ({ t: "方案速查", s: "华威科技 · 相似项目",
        b: '<div class="hub-pv"><span class="hub-pv-k">彩钢瓦-夹具式-2025-11</span><span class="hub-pv-v ok">相似 86%</span></div>' +
           '<div class="hub-pv"><span class="hub-pv-k">彩钢瓦-导轨式-2025-08</span><span class="hub-pv-v">相似 71%</span></div>' +
           '<div class="hub-pv"><span class="hub-pv-k">混凝土-配重式-2025-05</span><span class="hub-pv-v">相似 63%</span></div>' +
           '<div class="hub-pnote">复用 86% 那套，荷载复算 + 排布微调即可，省约 2 天出图。</div>' }),
      mile: () => ({ t: "里程碑倒排", s: "在交付 2 个项目",
        b: '<div class="hub-pv"><span class="hub-pv-k">威盛包装 · 并网验收</span><span class="hub-pv-v warn">D-0 今日</span></div>' +
           '<div class="hub-pv"><span class="hub-pv-k">恒力纺织 · 并网</span><span class="hub-pv-v">D-12</span></div>' +
           '<div class="hub-pv"><span class="hub-pv-k">联盛家居 · 竣工</span><span class="hub-pv-v">D-21</span></div>' +
           '<div class="hub-pnote">威盛验收资料缺 3 项——先补消防验收和并网申请，能锁住下周排期。</div>' }),
    };
    /* 第三种骨架：项目横带（PM / PMO）——不切左右栏，队列拿满宽。
     * 交付岗看的是「几个项目各自到哪了」，横着铺一条比缩在右栏里更像项目盘。 */
    const HUB_BAND = {
      pm: [
        { t: "威盛包装 2.6 MWp", s: "并网验收 · 今日到期", p: 82, tag: "资料缺 3 项", bad: true, n: "补消防验收 + 并网申请" },
        { t: "恒力纺织 1.8 MWp", s: "并网 · D-12", p: 78, tag: "施工正常", bad: false, n: "确认施工队进场日" },
        { t: "联盛家居 1.2 MWp", s: "竣工 · D-21", p: 64, tag: "待排验收", bad: false, n: "排竣工验收会" },
      ],
      pmo: [
        { t: "11-12 投决会", s: "恒力纺织 · 资料齐", p: 100, tag: "4 位参会已确认", bad: false, n: "发议程与参会人" },
        { t: "11-14 投决会", s: "联盛家居 · 差法务结论", p: 72, tag: "待补 1 份", bad: true, n: "催法务结论" },
        { t: "待定", s: "华威科技 · 尽调 60%", p: 45, tag: "评估未齐", bad: false, n: "收齐尽调 3 份" },
      ],
    };
    function hubBandHTML() {
      const lay = HUB_LAYOUT[ROLE] || {};
      const list = HUB_BAND[lay.band];
      if (!list) return "";
      const cards = list.map((c) =>
        '<div class="hub-band-c' + (c.bad ? " bad" : "") + '">' +
        '<div class="hb-t">' + esc0(c.t) + "</div>" +
        '<div class="hb-s">' + esc0(c.s) + "</div>" +
        '<div class="hb-p"><i style="width:' + c.p + '%"></i></div>' +
        '<div class="hb-f"><span>' + c.p + "%</span><em>" + esc0(c.tag) + "</em></div>" +
        '<div class="hb-n">下一步 · ' + esc0(c.n || "") + "</div></div>").join("");
      return '<section class="hub-band">' + cards + "</section>";
    }

    function hubSideHTML() {
      const lay = HUB_LAYOUT[ROLE] || {};
      if (!lay.right || lay.right === "today") {
        return '<aside class="hub-card hub-today"><div class="hub-card-h">' +
          '<div class="hub-card-t">今日</div><button class="hub-link" data-hub="cal">日历 ›</button></div>' +
          hubCalHTML() + '<div class="hub-ags">' + hubAgendaHTML() + "</div></aside>";
      }
      const P = HUB_PANELS[lay.right];
      const p = P ? P() : null;
      if (!p) return "";
      return '<aside class="hub-card hub-side" data-panel="' + esc0(lay.right) + '"><div class="hub-card-h">' +
        '<div class="hub-card-t">' + esc0(p.t) + "</div>" +
        '<div class="hub-card-n">' + esc0(p.s) + "</div></div>" +
        '<div class="hub-side-b">' + p.b + "</div></aside>";
    }

    /* ---------- Hero：首页的「抓手」----------
     * 旧版冷启动页那一条深色 Hero 之所以抓眼，是因为它只讲一件事：
     * 「今天有 N 个 X 等你」，数字大、有环、有三枚结论小签。
     * 集团入口版同样需要这一条——它替代原来的「问候 + 判断条」，
     * 把 5 项待办压成一句有数字、有对象、有后果的话；四档判断收进可展开的详情。 */
    const HUB_SHORT = {
      "ic.submit": "只缺变压器容量一项，今天拜访当面补",
      "contract.sign": "客户已回签，只差你确认归档",
      "closing.sign": "合同已双签，核对收尾事项即可成单",
      "quote.sign": "报价单已做好，你签个字就能发",
      "survey.dd": "踏勘还在实测，尽调可以并行先收",
      "convert": "线索已停 3 天，新鲜度只剩 72 小时",
    };
    function hubHeroTitle(items) {
      const n = items.length;
      if (!n) return "今天没有待办，<b>Agent 在替你盯着</b>";
      const near = items.filter((i) => i.terr === "crm" &&
        /contract\.sign|closing\.sign|quote\.sign|ic\.review/.test(i.task)).length;
      if (near >= 1) return "今天有 <b>" + n + "</b> 项待办，其中 <b>" + near + " 单</b>就差你最后一步";
      const today = items.filter((i) => /今日/.test(i.warn || "")).length;
      if (today) return "今天有 <b>" + n + "</b> 项待办，其中 <b>" + today + " 项</b>今天到期";
      return "今天有 <b>" + n + "</b> 项待办，<b>最急的一条</b>等你推一步";
    }
    function hubHeroSub(items, top) {
      if (!items.length) return "今天没有卡在你手上的事——Agent 在盯流程，有动静会推给你。";
      /* 副行只讲「最急那一单为什么急」，另外两个域交给下面的小签——
       * 三处都说一遍会把这一行撑到省略号，反而看不出重点。 */
      if (top) {
        const why = HUB_SHORT[top.task] || ("「" + esc0(top.stage) + "」已停 " + top.days + " 天");
        return "<b>" + esc0(top.title) + "</b> 最急（停 " + top.days + " 天）：" + why;
      }
      const sc = items.filter((i) => i.terr === "sc")[0];
      if (sc) return "供应链 <b>" + esc0(sc.title.split(" ")[0]) + "</b>：" + esc0(sc.hint || "待处理");
      const prj = items.filter((i) => i.kind === "prj")[0];
      if (prj) return "项目推进 <b>" + esc0(prj.title.split(" ")[0]) + "</b>：" + esc0(prj.hint || "待处理");
      return "共 " + items.length + " 项跨域待办，Agent 已按紧急程度排好。";
    }
    function hubHeroTags(items, top) {
      const tags = [];
      if (top) tags.push('<span class="hub-htag hot"><i>最急</i><b>' + esc0(top.title) + "</b>停 " + top.days + " 天</span>");
      items.filter((i) => i.terr === "sc").forEach((i) => tags.push(
        '<span class="hub-htag risk"><i>风险</i><b>' + esc0(i.title.split(" ")[0]) + "</b>" + esc0(i.warn || "") + "</span>"));
      items.filter((i) => i.kind === "prj").forEach((i) => tags.push(
        '<span class="hub-htag tip"><i>建议</i><b>' + esc0(i.title.split(" ")[0]) + "</b>" + esc0(i.warn || "") + "</span>"));
      return tags.join("");
    }
    /* 环：按业务域切三段弧（CRM 蓝 / 供应链 青 / 项目推进 琥珀），中心是待办总数。
     * 比旧版的「06 个阶段」更贴这一页的语义——一眼看出「几件事、分布在几个域」。 */
    function hubRingSVG(cnt, n) {
      const R = 56, C = 2 * Math.PI * R, gap = 9; /* stroke 9：缩到 100px 后仍有 6px 视觉粗细 */
      const parts = [["crm", "#8ab4ff"], ["sc", "#5eead4"], ["prj", "#fbbf24"]];
      let off = 0, arcs = "";
      parts.forEach(([k, col]) => {
        const v = cnt[k] || 0;
        if (!v || !n) return;
        const len = (C - gap * 3) * (v / n);
        const draw = Math.max(len - gap, 3);
        arcs += '<circle cx="80" cy="80" r="' + R + '" fill="none" stroke="' + col + '" stroke-width="9" stroke-linecap="round" ' +
          'stroke-dasharray="' + draw + " " + (C - draw) + '" stroke-dashoffset="' + (-off) +
          '" transform="rotate(-90 80 80)" filter="url(#hubGlow)"/>';
        off += len;
      });
      return '<svg width="150" height="150" viewBox="0 0 160 160" aria-hidden="true">' +
        '<defs><filter id="hubGlow" x="-50%" y="-50%" width="200%" height="200%">' +
        '<feGaussianBlur stdDeviation="3.5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>' +
        '<circle cx="80" cy="80" r="72" fill="none" stroke="rgba(255,255,255,.13)" stroke-width="1" stroke-dasharray="2 7"/>' +
        '<circle cx="80" cy="80" r="44" fill="none" stroke="rgba(255,255,255,.06)" stroke-width="1"/>' +
        arcs + "</svg>";
    }

    function hubRowHTML(it, i) {
      const t = HUB_TERR[it.terr] || HUB_TERR.crm;
      /* 「项目推进」是 CRM 域内的一类（不是平级域）：徽标用琥珀色标类型，域仍是 CRM */
      const isPrj = it.kind === "prj";
      const warn = it.warn ? '<span class="hub-row-warn' + (it.claimed ? " new" : "") + '">' + esc0(it.warn) + "</span>" : "";
      return '<div class="hub-row' + (it.demo ? " is-demo" : "") + '" data-idx="' + i + '" data-terr="' + it.terr +
        '" data-kind="' + (it.kind || "todo") + '">' +
        '<span class="hub-badge ' + (isPrj ? "prj" : it.terr) + '">' + esc0(isPrj ? "项目推进" : t.name) + "</span>" +
        '<span class="hub-row-ic">' + esc0(it.flag) + "</span>" +
        '<div class="hub-row-b"><div class="hub-row-t">' + esc0(it.title) +
        '<span class="hub-row-st">' + esc0(it.stage) + "</span>" + warn + "</div>" +
        '<div class="hub-row-h">' + esc0(it.hint) + "</div></div>" +
        '<div class="hub-row-a"><button data-act="open">打开</button><button data-act="later">稍后</button></div>' +
        "</div>";
    }

    /* 待认领池的行：徽标是池名（不是领域），动作只有「认领」——认领是主动作，不藏在 hover 里 */
    function hubPoolRowHTML(p) {
      return '<div class="hub-row is-pool" data-pidx="' + p.pidx + '">' +
        '<span class="hub-badge pool">' + esc0(p.pool || "公共池") + "</span>" +
        '<span class="hub-row-ic">' + esc0(p.flag) + "</span>" +
        '<div class="hub-row-b"><div class="hub-row-t">' + esc0(p.title) +
        '<span class="hub-row-st">' + esc0(p.stage) + "</span></div>" +
        '<div class="hub-row-h">' + esc0(p.hint) + (p.who ? " · " + esc0(p.who) : "") + "</div></div>" +
        '<div class="hub-row-a"><button data-act="claim">认领</button></div></div>';
    }
    /* 可发起 SOP 起点的行：徽标是「SOP 起点」，动作只有「发起」 */
    function hubStartRowHTML(s, i) {
      return '<div class="hub-row is-start" data-sidx="' + i + '">' +
        '<span class="hub-badge start">SOP 起点</span>' +
        '<span class="hub-row-ic">' + esc0(s.flag) + "</span>" +
        '<div class="hub-row-b"><div class="hub-row-t">' + esc0(s.title) +
        '<span class="hub-row-st">可发起</span></div>' +
        '<div class="hub-row-h">' + esc0(s.hint) + "</div></div>" +
        '<div class="hub-row-a"><button data-act="start">发起</button></div></div>';
    }

    /* 认领：池条目 → 我的待办。池里那条消失，新行带「刚认领」标插到待办顶部（当前视图原地可见） */
    function hubClaim(pidx) {
      const cfg = (HUB_POOL[ROLE] || [])[pidx];
      if (!cfg || hubPoolTaken.has(pidx)) return;
      hubPoolTaken.add(pidx);
      const b = cfg.becomes || {};
      hubClaimed.unshift({
        terr: cfg.terr || "crm", flag: b.flag || "✅", title: b.title || cfg.title,
        stage: b.stage || "刚认领", hint: b.hint || cfg.hint, days: 0, warn: "刚认领",
        task: "", rawHint: "从【" + (cfg.pool || "公共池") + "】认领", el: null, claimed: true,
      });
      mountHub();
      if (typeof toast === "function") toast("✅", "已认领 · 转入你的待办");
      if (typeof say === "function") say("✅ " + (cfg.say || ("已认领「" + esc0(cfg.title) + "」，这条已转入你的待办。")));
    }
    /* 发起：能走真实链路的直接走（录入线索），其余由 Agent 给这个角色口径的发起说明 */
    function hubStartRun(sidx) {
      const cfg = (HUB_START[ROLE] || [])[sidx];
      if (!cfg) return;
      if (cfg.act === "lead" && typeof send === "function") { send("录入一条新线索：华威科技，能源展名片"); return; }
      if (typeof toast === "function") toast("🚀", cfg.title + " · 已发起");
      if (typeof say === "function") say("🚀 <b>「" + esc0(cfg.title) + "」</b>" + (cfg.say || "已为你开好流程起点，后续节点进入标准 SOP 流转。"));
    }

    function hubHTML(items) {
      const n = items.length;
      /* 计数口径：业务域只有 CRM / 供应链；「项目推进」是 CRM 域内的一类（kind=prj），
       * 环上仍单独画一段弧（琥珀），但一级页签里没有它。 */
      const cnt = { crm: 0, sc: 0, prj: 0 };
      items.forEach((i) => { const k = i.kind === "prj" ? "prj" : i.terr; cnt[k] = (cnt[k] || 0) + 1; });
      const terrN = items.reduce((a, i) => (a.indexOf(i.terr) < 0 ? a.concat(i.terr) : a), []).length;
      const pool = hubPoolLeft();
      const starts = HUB_START[ROLE] || [];
      const tab = (k, label, c) => '<button class="' + (hubFilter === k ? "on" : "") + '" data-terr="' + k + '">' +
        label + " <em>" + c + "</em></button>";
      /* 队列本体：我的待办（含 CRM 域内的项目推进行）。
       * 试验页（HUB）收窄为只收 CRM 域，没有领域页签 → 行集合恒定 = items，不受 hubFilter 影响。 */
      const rows = (HUB || hubFilter === "all") ? items : items.filter((i) => i.terr === hubFilter);
      let rowsHTML = rows.length ? rows.map((it) => hubRowHTML(it, items.indexOf(it))).join("") : "";
      /* 池条目 / 起点条目：不是 tab、不是层级，直接作为队列里的特殊行跟在待办后面
       * （它们是 CRM 域内的概念，所以只在 全部 / CRM 视图出现；没权限的角色一行都不渲染）。 */
      if (hubFilter === "all" || hubFilter === "crm" || HUB) {
        if (pool.length) {
          rowsHTML += '<div class="hub-gdiv">公共池 · 按你的角色（' + esc0(info.name) +
            '）开放——认领后转入你的待办，SLA 从认领时刻起算</div>' +
            pool.map((p) => hubPoolRowHTML(p)).join("");
        }
        if (starts.length) {
          rowsHTML += '<div class="hub-gdiv">SOP 起点 · 你的角色可从 0 发起的流程——发起后进入标准 SOP 流转</div>' +
            starts.map((s, i) => hubStartRowHTML(s, i)).join("");
        }
      }
      if (!rowsHTML) rowsHTML = '<div class="hub-empty">这个领域暂时没有等你处理的事</div>';
      /* 行块多了就进密集模式：一屏放下是硬指标，池/起点内联后队列变长，
       * 超过 7 个行块时压缩行距（视觉仍舒适，但不允许总览出纵向滚动） */
      const blockN = rows.length +
        ((hubFilter === "all" || hubFilter === "crm" || HUB) ? pool.length + starts.length + (pool.length ? 1 : 0) + (starts.length ? 1 : 0) : 0);
      const dense = blockN >= 8;
      /* 卡头说明：徽标区分条目类型——只列当前队列里真实存在的类型 */
      const typeNames = ["待办"];
      if (cnt.prj) typeNames.push("项目推进");
      if (pool.length) typeNames.push("公共池");
      if (starts.length) typeNames.push("SOP 起点");
      const lay = HUB_LAYOUT[ROLE] || {};
      const bandSec = hubBandHTML();
      const gridSec = '<div class="hub-grid' + (bandSec ? " solo" : (lay.right && lay.right !== "today" ? " no-cal" : "")) + '">' +
          '<section class="hub-card hub-queue' + (dense ? " dense" : "") + '"><div class="hub-card-h">' +
            '<div class="hub-card-t">处理队列 <span>' + n + " 项待办</span></div>" +
            '<div class="hub-card-n">' + (HUB ? "CRM 域待办 · 徽标区分条目类型：" : "同一队列、不同领域 · 徽标区分条目类型：") +
              typeNames.join(" / ") + "</div></div>" +
            (HUB ? "" : '<div class="hub-tabs">' + tab("all", "全部", n) + tab("crm", "CRM", cnt.crm + cnt.prj || 0) +
              tab("sc", "供应链", cnt.sc || 0) + "</div>") +
            '<div class="hub-rows">' + rowsHTML + "</div>" +
            '<div class="hub-queue-f">' + (HUB
              ? "＋ 处理队列只收 CRM 域（客户 / 报价 / 合同）的待办；排在最前的永远是最急的那条"
              : "＋ 供应链等其它域接入后，这里的行会直接带出它们自己的单据与 SLA；入口、领域标签、排序规则与 CRM 行完全一致") + "</div>" +
          "</section>" +
          (bandSec ? "" : hubSideHTML()) +
        "</div>";
      const toolsSec = hubToolsHTML();
      const crmTop = items.filter((i) => i.terr === "crm").sort((a, b) => b.days - a.days)[0] || null;
      return '<div class="hub">' +
        '<div class="hub-hero' + (hubBriefOpen ? " is-open" : "") + '">' +
          '<div class="hub-hero-beam"></div><div class="hub-hero-glow"></div>' +
          '<div class="hub-hero-row">' +
            '<div class="hub-hero-l">' +
              '<div class="hub-eyebrow"><span class="hub-pulse"></span>' + hubGreetWord() + "，" + esc0(info.person) +
                '<em>·</em><b>' + esc0(info.name) + "</b><em>·</em>" +
                  (HUB ? "CRM 域" : terrN + " 个业务域") + "<em>·</em>AI 已排好序</div>" +
              '<h1 class="hub-hi-t">' + hubHeroTitle(items) + "</h1>" +
              '<p>' + hubHeroSub(items, crmTop) + "</p>" +
              '<div class="hub-hero-tags">' + hubHeroTags(items, crmTop) +
                '<button class="hub-brief-x" data-hub="brief">' + (hubBriefOpen ? "收起判断" : "展开判断") + " ›</button></div>" +
            "</div>" +
            '<div class="hub-hero-r">' +
              '<div class="hub-acts">' +
                '<button class="hub-primary" data-hub="run">▶ 逐条处理</button>' +
                '<button class="hub-icon" data-hub="expand" title="全屏工作区" aria-label="全屏工作区">' +
                  '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round">' +
                  '<path d="M6 2.5H3.5A1 1 0 0 0 2.5 3.5V6M10 2.5h2.5a1 1 0 0 1 1 1V6M6 13.5H3.5a1 1 0 0 1-1-1V10M10 13.5h2.5a1 1 0 0 0 1-1V10"/></svg>' +
                "</button></div>" +
              '<div class="hub-ring">' + hubRingSVG(cnt, n) +
                '<div class="hub-ring-t"><b>' + n + "</b><i>项待办</i></div></div>" +
            "</div>" +
          "</div>" +
          '<div class="hub-brief-b"><div class="hub-brief-d">' + hubBriefHTML(items) + "</div></div>" +
        "</div>" +
        bandSec + toolsSec + gridSec +
      "</div>";
    }

    /* 挂/更新集团入口首页。只在总览视图（#ovGreet 在场）挂，进表单自动让位。
     * 写不写由数据签名决定（同 Hero 的防死循环做法）。 */
    function mountHub(total) {
      if (!HUB) return;
      const body = document.getElementById("wsBody");
      const ovGreet = document.getElementById("ovGreet");
      document.body.classList.toggle("sf-hub-ov", !!(body && ovGreet));   /* 只有总览态隐藏原型头部 */
      if (!body || !ovGreet) return;
      let host = body.querySelector(".hub-host");
      if (!host) {
        host = document.createElement("div");
        host.className = "hub-host";
        ovGreet.before(host);
        host.addEventListener("click", hubOnClick);
      }
      const items = hubItems();
      window.SUNFLOW_HUB_ITEMS = items;   /* 探针/调试用 */
      /* 认领/发起会改 pool 余量与 claimed 数，签名里带上，否则视图不重挂 */
      const sig = items.map((i) => i.terr + i.title + i.stage + i.hint + (i.warn || "")).join("|") +
        "#" + hubFilter + "#p" + hubPoolLeft().length + "c" + hubClaimed.length;
      if (host.dataset.sig === sig) return;
      host.dataset.sig = sig;
      host.innerHTML = hubHTML(items);
      /* 「推进 SOP 任务」这张卡的副标题跟真实待办走，别写死数字 */
      const dyn = host.querySelector('.hub-tool[data-name="推进 SOP 任务"] .ht-s');
      if (dyn) dyn.textContent = items.filter((i) => i.terr === "crm").length ?
        items.filter((i) => i.terr === "crm").length + " 项 · 从最急的开始" : "当前没有待办";
      if (total != null) body.dataset.hubTotal = String(total);
      const nb = document.querySelector(".hub-nav-badge");
      if (nb) nb.textContent = String(items.length);
    }

    function hubOnClick(e) {
      const tool = e.target.closest(".hub-tool");
      if (tool) { hubToolRun(tool); return; }
      const tab = e.target.closest(".hub-tabs button");
      if (tab) { hubFilter = tab.dataset.terr; mountHub(); return; }
      const act = e.target.closest(".hub-row-a button");
      if (act) {
        const row = act.closest(".hub-row");
        if (act.dataset.act === "claim") { hubClaim(+row.dataset.pidx); return; }
        if (act.dataset.act === "start") { hubStartRun(+row.dataset.sidx); return; }
        const it = (window.SUNFLOW_HUB_ITEMS || [])[+row.dataset.idx];
        if (!it) return;
        if (act.dataset.act === "later") {
          row.classList.add("is-later");
          act.textContent = "已稍后";
          act.disabled = true;
          if (typeof toast === "function") toast("🕗", "已稍后 · 今天 18:00 再提醒你");
          return;
        }
        hubOpen(it);
        return;
      }
      const btn = e.target.closest("[data-hub]");
      if (!btn) return;
      const k = btn.dataset.hub;
      if (k === "run") { if (typeof goFirstTodo === "function") goFirstTodo(); }
      else if (k === "expand") { const x = document.getElementById("wsExpand"); if (x) x.click(); }
      else if (k === "brief") {
        /* 只切 Hero 的展开态，不重挂整块 DOM：重挂会丢滚动位置，也没必要 */
        const d = btn.closest(".hub-hero");
        hubBriefOpen = !hubBriefOpen;
        if (d) d.classList.toggle("is-open", hubBriefOpen);
        btn.textContent = hubBriefOpen ? "收起判断 ›" : "展开判断 ›";
      } else if (k === "cal") { if (typeof toast === "function") toast("📅", "日历由集团平台提供（演示）"); }
    }

    /* 打开一条队列项：CRM 走原链路（与左栏卡片同一个 click），其他先给出口径说明 */
    function hubOpen(it) {
      if (it.el) { it.el.click(); return; }
      if (it.claimed) {
        if (typeof say === "function") say("这条是你刚从公共池认领的——办理链路接进来后，点开就是它自己的表单页（与 CRM 待办同一套交互）。");
        return;
      }
      if (it.kind === "prj") {
        /* 项目推进不是平级域，是 CRM 流程的尾段（并网 / 验收 / 工期） */
        if (typeof say === "function") {
          say("这条属于 <b>CRM 域 · 项目推进</b>：" + esc0(it.title) + " · " + esc0(it.stage) +
            "。<br>项目推进是 CRM 流程走到交付段的待办——链路接进来后，<b>点开就是它自己的单据页</b>，" +
            "入口、标签、排序规则和 CRM 待办完全一样。");
        }
        return;
      }
      const t = HUB_TERR[it.terr] || HUB_TERR.crm;
      if (typeof toast === "function") toast("🧩", t.name + "域模块尚未接入 · 演示行");
      if (typeof say === "function") {
        say("这一条属于 <b>【" + t.name + "】</b>域：" + esc0(it.title) + " · " + esc0(it.stage) +
          "。<br>本次演示只接了 CRM 域的办理链路——" + t.name + "域接进集团平台后，<b>点开就是它自己的单据页</b>，" +
          "但入口、领域标签、排序规则和这一页完全一样。");
      }
    }

    /* 一句话 → 领域：先按词表打分，未命中落回 CRM（与「默认在 CRM 域」的现状一致） */
    function hubClassify(text) {
      const s = String(text || "");
      const HIT = [
        ["sc", /采购|到货|供应商|库存|入库|物流|发货|质检|抽检|对账|付款申请|PO[-\s]?\d|订单号/i],
        ["prj", /并网|验收|开工|里程碑|工期|施工|交付|运维|排期|工地|进度款/i],
        ["crm", /客户|商机|线索|报价|合同|拜访|跟进|画像|话术|签约|回款|看板|商机/],
      ];
      let best = "", score = 0;
      HIT.forEach((h) => {
        const m = s.match(new RegExp(h[1].source, "gi"));
        const n = m ? m.length : 0;
        if (n > score) { score = n; best = h[0]; }
      });
      return { key: best || "crm", hit: score > 0 };
    }

    /* 领域标签的展示口径：业务域只有 CRM / 供应链；「项目推进」是 CRM 域内的一段，
     * 在 Chat 识别里也写成 CRM · 项目推进，不与两个域平级。 */
    function hubTerrDisp(k) { return k === "prj" ? "CRM · 项目推进" : HUB_TERR[k].name; }

    /* 跨领域 Chat：同一句话落在不同领域，动作不一样——先把「我按哪个域理解」摆出来，再决定做什么。 */
    function hubRouteCard(terr, text, opts) {
      const t = HUB_TERR[terr];
      const o = opts || {};
      const chips = ["crm", "sc", "prj"].map((k) =>
        '<button class="hub-rc' + (k === terr ? " on" : "") + '" data-r="' + k + '">' + hubTerrDisp(k) + "</button>").join("");
      const d = document.createElement("div");
      d.className = "hub-route";
      d.innerHTML = '<div class="hub-route-h"><span class="hub-route-l">领域识别</span>' +
        '<span class="hub-route-d">' + (o.hit === false ? "没听出领域关键词，先按默认域处理" : "按你的措辞判断") + "</span></div>" +
        '<div class="hub-route-b">' + chips + '<span class="hub-route-q">「' + esc0(String(text).slice(0, 26)) + (String(text).length > 26 ? "…" : "") + "」→ " +
        '<b>' + hubTerrDisp(terr) + " · " + t.hint + "</b></span></div>";
      document.getElementById("chatArea").appendChild(d);
      d.querySelectorAll(".hub-rc").forEach((b) => {
        b.onclick = () => {
          if (b.dataset.r === terr) return;
          d.remove();
          hubRoute(text, b.dataset.r);
        };
      });
      if (typeof scrollBottom === "function") scrollBottom();
      return d;
    }

    /* 非 CRM 域：给这个领域的「动作」而不是 CRM 的动作，并说明它的单据不在这套表单里 */
    function hubOtherReply(terr, text) {
      const t = HUB_TERR[terr];
      /* 所有 chat 问答统一走真实工作 Agent；本地脚本回复只在 Agent 不可用时兜底 */
      if (typeof askWorkAgent === "function") { askWorkAgent("【" + t.name + "域】" + String(text || "")); return; }
      const ACT = {
        sc: { a: "已按采购口径核对：PO-2841 到货批次抽检不合格，供应商 48h 内需给出 8D 报告。", b: ["催供应商回复", "冻结该批入库", "转质检复核"] },
        prj: { a: "已按项目口径核对：并网验收资料缺 3 项（消防验收、并网申请、竣工图），需先定验收排期。", b: ["补齐验收资料", "约电网验收", "调整并网计划"] },
      }[terr] || { a: "", b: [] };
      const d = document.createElement("div");
      d.className = "hub-reply";
      /* 层级口径：项目推进不是平级域，是 CRM 域内的一段；供应链才是另一个域 */
      const head = terr === "prj"
        ? '这条是 <b>CRM 域 · 项目推进</b> 段的事，我按项目口径先做了一轮：'
        : '这块在 <b>' + t.name + "</b> 域，我按那边的口径先做了一轮：";
      const foot = terr === "prj"
        ? "注：项目推进段的单据页由交付模块提供，本页只做<b>统一入口 + 判断 + 待办</b>；客户 / 合同段的活，我会直接打开那张表单。"
        : "注：" + t.name + "域的单据页由对应模块提供，本页只做<b>统一入口 + 判断 + 待办</b>；" +
          "换到 CRM 域的话，我会直接打开客户/合同那张表单。";
      d.innerHTML = '<div class="hub-reply-h">' + head + "</div>" +
        '<div class="hub-reply-a">' + esc0(ACT.a || "已记录，等你补充单据号。") + "</div>" +
        (ACT.b.length ? '<div class="hub-reply-b">可选动作：' + ACT.b.map((x) => "<i>" + x + "</i>").join("") + "</div>" : "") +
        '<div class="hub-reply-f">' + foot + "</div>";
      document.getElementById("chatArea").appendChild(d);
      if (typeof scrollBottom === "function") scrollBottom();
    }

    /* 接管 send：CRM 域原样交给原型（功能不变），其他域给跨域答复；两种都先插一条「领域识别」 */
    function setupHubChrome() {
      if (!HUB) return;
      /* 顶栏：从「CRM 工作台」改成集团入口口径 */
      document.title = "集团工作台 · " + info.name;
      const logoTxt = document.querySelector(".topbar .logo");
      if (logoTxt) logoTxt.innerHTML = '<div class="logo-mark">☀</div>集团工作台<span class="hub-logo-sub">SunFlow · 统一入口</span>';
      const search = document.querySelector(".tb-search");
      if (search) search.textContent = "搜索全站：客户 / 合同 / 采购单 / 项目…";
      const badge = document.querySelector(".role-badge");
      if (badge) badge.textContent = "CRM 域 · " + info.name;
      const chatTitle = document.querySelector(".chat-title");
      if (chatTitle) chatTitle.textContent = "集团 Agent";
      const chatSub = document.querySelector(".chat-sub");
      if (chatSub && chatSub.childNodes.length >= 2) chatSub.childNodes[1].textContent = "全域 · ";
      const hint = document.querySelector(".chat-stream .empty-hint");
      if (hint) hint.innerHTML = "我听你说话，也帮你判断这句话落在<b>哪个领域</b>。<br>CRM 的活我直接办（含项目推进段）；供应链的活先给你口径和动作。";
      /* 消息署名也跟着改：这页的 Agent 是「集团 Agent」，不是某个域里的助手 */
      const _addAgent = window.addAgent;
      if (typeof _addAgent === "function" && !window.__hubAgentWrapped) {
        window.__hubAgentWrapped = true;
        window.addAgent = function (mode, inner) {
          const d = _addAgent(mode, inner);
          const n = d && d.querySelector ? d.querySelector(".agent-name") : null;
          if (n && n.childNodes[0]) n.childNodes[0].nodeValue = "集团 Agent ";
          return d;
        };
      }
      const input = document.getElementById("cmdInput");
      if (input) input.placeholder = "说一句话，我来判断是哪个领域的事…";
      /* 输入框上方：领域指示条（项目推进标注为 CRM 域内的一段，不与两个域平级） */
      const foot = document.querySelector(".chat-foot");
      if (foot && !foot.querySelector(".hub-domains")) {
        const bar = document.createElement("div");
        bar.className = "hub-domains";
        bar.innerHTML = '<span class="hub-domains-l">自动识别</span>' +
          ["crm", "sc", "prj"].map((k) => '<span class="hub-domains-d ' + k + '">' + hubTerrDisp(k) + "</span>").join("") +
          '<span class="hub-domains-n">同一句话，不同领域不同动作</span>';
        foot.insertBefore(bar, foot.firstChild);
      }
      /* 左栏：导航补上集团其它领域（图标栏，仅入口示意）。
       * 没有「项目推进」入口——它不是独立域，是 CRM 域内的一段。 */
      const nav = document.querySelector(".rail .nav");
      if (nav && !nav.querySelector('[data-hub-nav]')) {
        const EXTRA = [
          ["todo", "🚨", "待办", "badge"],
          ["sc", "🏭", "供应链", ""],
          ["msg", "💬", "消息", ""],
          ["set", "⚙️", "设置", ""],
        ];
        EXTRA.forEach((x) => {
          const el = document.createElement("div");
          el.className = "nav-item hub-nav";
          el.dataset.hubNav = x[0];
          el.title = x[2] + (x[0] === "todo" ? " · 跨领域统一队列" : " · 由集团平台提供");
          el.innerHTML = '<span class="n-ico">' + x[1] + "</span>" + x[2] +
            (x[3] ? '<i class="hub-nav-badge">0</i>' : "");
          el.onclick = (e) => {
            e.stopPropagation();
            if (x[0] === "todo") { const q = document.querySelector(".hub-queue"); if (q) q.scrollIntoView({ block: "nearest", behavior: "smooth" }); return; }
            if (typeof toast === "function") toast("🧩", x[2] + " · 由集团平台提供（演示）");
          };
          if (x[0] === "todo") nav.appendChild(el); else if (nav.children[0]) nav.appendChild(el);
          else nav.appendChild(el);
        });
      }
      /* 待办角标跟真实数量走 */
      const syncBadge = () => {
        const b = document.querySelector('.hub-nav-badge');
        const items = window.SUNFLOW_HUB_ITEMS || [];
        if (b) b.textContent = items.length;
      };
      syncBadge();
      setInterval(syncBadge, 2000);
      /* 接管发送：CRM 原样下游，其他域给跨域答复 */
      const _send = window.send;      if (typeof _send === "function" && !window.__hubSendWrapped) {
        window.__hubSendWrapped = true;
        window.send = function (text) {
          const t = (text !== undefined ? text : ((document.getElementById("cmdInput") || {}).value || "")).trim();
          if (!t) return _send(text);
          const c = hubClassify(t);
          hubRouteCard(c.key, t, { hit: c.hit });
          if (c.key === "crm") { try { setMode("sop", "CRM 域"); } catch (e) {} return _send(t); }
          try { setMode("free", HUB_TERR[c.key].name + " 域"); } catch (e) {}
          if (typeof addUser === "function") addUser(t);
          const inp = document.getElementById("cmdInput");
          if (inp) inp.value = "";
          hubOtherReply(c.key, t);
        };
      }
    }
    /* 供路由卡片切换领域后重放 */
    function hubRoute(text, key) {
      const c = { key: key || hubClassify(text).key, hit: true };
      hubRouteCard(c.key, text, { hit: c.hit });
      if (c.key === "crm") {
        if (typeof say === "function") say("切到 <b>CRM 域</b>：这类事我直接给你开客户/合同那张表单——用左侧待办或上面的入口都行。");
        return;
      }
      try { setMode("free", HUB_TERR[c.key].name + " 域"); } catch (e) {}
      hubOtherReply(c.key, text);
    }


    /* ---------- 1. 待办过滤：只显示「引擎已流转到本角色手上」的任务 ---------- */
    /* 规则：挂引擎任务的卡，仅当后端 waiting 包含该任务且卡面角色含本角色时可见；
     * 未挂引擎任务的卡（拜访准备等），仅按角色归属过滤。
     * 关键：引擎状态「未知」时一律不隐藏——待办不能因为一次请求失败就凭空消失。 */
    let engineReady = false;
    let emptyEl = null;
    function showEmpty(show) {
      if (show && !emptyEl) {
        emptyEl = document.createElement("div");
        emptyEl.className = "stall-card";
        emptyEl.dataset.empty = "1";
        emptyEl.style.cursor = "default";
        emptyEl.innerHTML = '<div class="stall-flag">🎉</div><div class="stall-body">' +
          '<div class="stall-title">当前没有流转到你手上的任务</div>' +
          '<div class="stall-meta"><span class="stall-days">流程到达时会自动出现在这里</span></div></div>';
        const host = document.querySelector(".stall-card:not([data-empty])");
        if (host && host.parentNode) host.parentNode.appendChild(emptyEl);
      } else if (!show && emptyEl) {
        emptyEl.remove();
        emptyEl = null;
      }
    }

    function allCards() {
      return [...document.querySelectorAll(".stall-card")].filter((c) => !c.dataset.empty);
    }

    function applyCards(waiting, engineKnown, replaced) {
      let visible = 0;
      const cards = allCards();
      cards.forEach((c) => {
        if (c.dataset.todo) return;                       /* 后端待办卡由 renderTodos 管，这里不碰 */
        const roles = (c.dataset.role || "").split(/\s+/).filter(Boolean);
        const mine = !roles.length || (!!ROLE && roles.includes(ROLE));
        const task = taskOfCard(c);
        let show;
        if (!mine) show = false;
        else if (task === null) show = true;              /* 非 SOP 卡（拜访准备等）按角色常显 */
        else if (!engineKnown) show = true;               /* 引擎状态未知：保留，不隐藏 */
        else if (replaced) show = false;                  /* 待办已按项目现算，静态引擎卡让位（否则会重复） */
        else show = waiting.includes(task);
        c.style.display = show ? "" : "none";
        const btn = c.querySelector(".stall-btn");
        if (btn) btn.disabled = !show;
        if (show) visible++;
      });
      return visible;
    }

    /* 总览头图那句「今天有 N 个停滞商机」是原型写死的，跟着真实待办数走，否则一处 7 项一处 4 个，自相矛盾 */
    let lastTodoCount = 0;
    function syncGreet(n) {
      lastTodoCount = n;
      const hl = document.querySelector("#ovGreet h2 .hl");
      const txt = n + " 项待办";
      if (hl && hl.textContent.trim() !== txt) hl.textContent = txt;
    }

    /* 计数口径 = 后端待办卡 + 非 SOP 日程卡（拜访等）。静态引擎卡在 replaced 后全部让位，不重复计。 */
    function finalize() {
      const dyn = [...document.querySelectorAll(".stall-card[data-todo]")];
      const stat = allCards().filter((c) => !c.dataset.todo && c.style.display !== "none");
      const total = dyn.length + stat.length;
      if (railTitle && railTitle.textContent.includes("今日待办")) {
        railTitle.firstChild.textContent = "🚨 今日待办 · " + total + " 项";
        const more = railTitle.querySelector(".more");
        if (more) more.textContent = "全部 " + total + " 项 ›";
      }
      showEmpty(total === 0);
      hideEmptyToday();
      window.SUNFLOW_ROLE_VISIBLE = total;
      syncGreet(total);
      syncQaSub();
      if (HUB) mountHub(total); else mountColdHome(total);
      return total;
    }

    /* 「📅 今天」分组里的日程卡按角色过滤后可能全被隐藏（不会给报价员/踏勘技术员派销售日程）。
     * 组里一张卡都没有时连标题一起收掉，免得留一个空标题在侧栏。 */
    function hideEmptyToday() {
      document.querySelectorAll(".rail-sec").forEach((sec) => {
        const t = sec.querySelector(".rail-title");
        if (!t || !t.textContent.includes("今天")) return;
        const shown = [...sec.querySelectorAll(".stall-card")].some((c) => c.style.display !== "none");
        sec.style.display = shown ? "" : "none";
      });
    }

    /* 快速开始「推进 SOP 任务」副标题：跟随待办第一条。
     * 原型自己的 syncSopQa 只在静态卡里找一个「按钮未禁用」的，静态卡让位后会写成「今日待办已全部完成 ✓」——
     * 切回总览时还可能把副标题重置掉，所以这里比对后再写（避免 MutationObserver 自触发死循环）。 */
    function syncQaSub() {
      const dyn = document.querySelectorAll(".stall-card[data-todo]");
      const sub = document.getElementById("sopQaSub");
      if (!sub || !dyn.length) return;
      const tt = dyn[0].querySelector(".stall-title").textContent.trim();
      const tag = (dyn[0].querySelector(".tag-node") || { textContent: "" }).textContent.trim();
      const txt = tag ? tt + " · " + tag : tt;
      if (sub.textContent.trim() !== txt) sub.textContent = txt;
    }

    /* 取引擎状态：始终以共享旅程 /api/current 为准。
     * 不能把会话 id 钉死在页面加载那一刻——旅程被重置/切换后，旧 sid 指向的是历史会话，
     * 那条流程可能早已走过本角色环节，于是待办会一直空着。同时把 bridge 的 sid 同步过去，
     * 保证后续确认办结打在当前这条旅程上。 */
    async function fetchState() {
      try {
        const cur = await jget("/api/current");
        const B = window.SUNFLOW_BRIDGE;
        if (B && cur && cur.session) B.sid = cur.session;
        return cur;
      } catch (e) {
        const B = window.SUNFLOW_BRIDGE;
        if (B && B.sid) { try { return await jget("/api/" + B.sid); } catch (e2) { return null; } }
        return null;
      }
    }

    async function jgetTodos() {
      try { return await jget("/api/todos?role=" + (ROLE || "ism")); } catch (e) { return null; }
    }

    async function refresh() {
      const [cur, todoData] = await Promise.all([fetchState(), jgetTodos()]);
      const engineKnown = !!(cur && Array.isArray(cur.waiting));
      if (engineKnown) engineReady = true;
      const waiting = engineKnown ? (cur.status === "done" ? [] : cur.waiting) : [];
      const replaced = !!(todoData && Array.isArray(todoData.todos));
      applyCards(waiting, engineKnown, replaced);
      if (replaced) renderTodos(todoData.todos);
      const total = finalize();
      if (total === 0 && cur && cur.node) {
        say("ℹ️ 引擎当前停在 <b>「" + cur.node.label + "」</b>（" + cur.node.owner +
            "）——这一步不由你办理，所以你的待办是空的；流程流转到你手上时会自动出现。");
      }
    }
    window.SUNFLOW_ROLE_REFRESH = refresh;

    /* 首次过滤 + 每 6 秒自愈（其他角色页面推进流程后，本页无需刷新即可更新） */
    refresh();
    let lastSig = "";
    setInterval(async () => {
      const cur = await fetchState();
      if (!cur) return;
      const sig = (cur.status || "") + "|" + JSON.stringify(cur.waiting || []);
      if (sig !== lastSig) { lastSig = sig; refresh(); }
    }, 6000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
    /* 切总览/切视图时 wsBody 会整体重建（OV_HOME 恢复 / 缓存片段回插），重建后重挂冷启动首页 */
    const wsHost = document.getElementById("wsBody");
    if (wsHost && window.MutationObserver) {
      new MutationObserver(() => {
        if (lastTodoCount) { syncGreet(lastTodoCount); syncQaSub(); }
        if (HUB) { mountHub(); return; }
        mountColdHome();
        mountWays();
      })
        .observe(wsHost, { childList: true, subtree: true });
    }
    /* 左栏「✦ AI 今日判断」：rail 是静态结构，插一次即可（内容由 mountColdHome 动态刷新） */
    if (coldHomeOn) {
      const secs = [...document.querySelectorAll(".rail-sec")];
      const todaySec = secs.find((s) => ((s.querySelector(".rail-title") || {}).textContent || "").includes("今天"));
      const noteSec = document.createElement("div");
      noteSec.className = "rail-sec";
      noteSec.innerHTML = '<div class="rail-title">✦ AI 今日判断</div><div class="sf-rail-note"></div>';
      if (todaySec) todaySec.before(noteSec);
      else if (secs[0]) secs[0].after(noteSec);
      mountColdHome();
      mountWays();
    }
    /* 角色标识：顶栏头像 / 顶栏角色徽标 / 工作区问候 / Agent 面板角色 */
    const avatar = document.querySelector(".tb-right .avatar") || document.querySelector(".avatar");
    if (avatar) avatar.textContent = info.person.charAt(0);
    const badge = document.querySelector(".role-badge");
    if (badge) badge.textContent = info.name + " · " + ROLE.toUpperCase();
    const wsTitle = document.getElementById("wsTitle");
    if (wsTitle) wsTitle.textContent = "你好，" + info.person;
    /* 冷启动首页（10 角色）：工作区副标题钉上角色版产品定位句（进入即知道这产品是干什么的）；
     * 原型回总览时会用 wsHead 写回默认文案——包一层，把定位句留住 */
    if (coldHomeOn) {
      const subEl = document.getElementById("wsSub");
      if (subEl) subEl.textContent = COLD_HOME.subHead;
      const _wsHead = window.wsHead;
      if (typeof _wsHead === "function") {
        window.wsHead = function (crumb, title, sub, tag, tagCls) {
          if (title === "早上好，陈经理") return _wsHead(crumb, "你好，" + info.person, COLD_HOME.subHead, tag, tagCls);
          return _wsHead(crumb, title, sub, tag, tagCls);
        };
      }
    }
    const chatSub = document.querySelector(".chat-sub");
    if (chatSub && chatSub.childNodes.length >= 2) {
      chatSub.childNodes[1].textContent = info.name + " · ";
    }
    /* 集团入口版（ism2）：顶栏/左栏/对话头的口径改写 + 跨域意图分流 + 首页首挂 */
    if (HUB) { setupHubChrome(); mountHub(); }

    /* ---------- 2. 角色欢迎语（职责说明取自后端 meta） ---------- */
    (async () => {
      let duty = "";
      try {
        const meta = await jget("/api/meta");
        const r = (meta.roles || []).find((x) => x.key === ROLE);
        if (r) duty = r.description;
      } catch (e) { /* 忽略 */ }
      say(
        HUB
          ? "👤 你在集团平台上有 <b>三个身份</b>：CRM 域【" + info.name + "】、供应链域【采购对接人】、项目推进域【交付责任人】。" +
            "<br>这一页把三边的待办合成 <b>一个队列</b>：领域标签告诉你这条该按哪套规矩办——" +
            "CRM 的活点开就是我们这套表单，另外两个域点开是它们自己的单据" +
            "<br>你随口说一句，我会先告诉你这句话落在<b>哪个域</b>，再决定做什么" +
            (duty ? "<br>CRM 域职责：" + duty : "")
          : "👤 你以 <b>【" + info.name + "】</b>（" + info.person + "）身份进入 · " +
            "左侧待办 = <b>所有项目里等你处理的节点</b>（引擎实时旅程 + 演示项目），每条都写清为什么轮到你" +
            " · 点一条直接进项目看这个节点的表单" +
            (duty ? "<br>职责：" + duty : "")
      );
    })();

    /* ---------- 3. 表单入口卡（data-sfopen）→ 中间工作区打开原型表单 ---------- */
    /* 与「快速开始」里的录入线索一致：走原型 send() 路径打开表单；表单分组确认办结后由 bridge.js 同步后端 */
    const SFOPEN_CMD = { lead: "录入一条新线索：华威科技，能源展名片" };
    document.querySelectorAll(".stall-card[data-sfopen]").forEach((c) => {
      c.onclick = async () => {
        const kind = c.dataset.sfopen;
        const B = window.SUNFLOW_BRIDGE;
        {
          try {
            const cur = await jget("/api/current");
            if (B && cur.session) B.sid = cur.session;
            const waiting = cur.node ? cur.node.node : null;
            if (cur.status === "done") { say("🏁 商机全流程已办结 · 归档成单，无需再录入"); return; }
            if (waiting !== kind) {
              say(
                "⏳ <b>「" + c.querySelector(".stall-title").textContent.trim() + "」当前无需办理</b>：" +
                "引擎等待 <b>「" + (cur.node ? cur.node.label : "-") + "」</b>（" + (cur.node ? cur.node.owner : "-") + "）。"
              );
              return;
            }
          } catch (e) { /* 引擎不可达时仍允许打开表单（前端演示不受影响） */ }
        }
        if (typeof send === "function" && SFOPEN_CMD[kind]) send(SFOPEN_CMD[kind]);
      };
    });

    /* ---------- 4. 子任务待办卡 → 后端引擎确认办结 ---------- */
    document.querySelectorAll(".stall-card[data-sftask]").forEach((c) => {
      c.onclick = async () => {
        const task = c.dataset.sftask;
        const B = window.SUNFLOW_BRIDGE;
        if (!B) { if (typeof toast === "function") toast("⚡", "后端引擎未连接，稍候再试"); return; }
        let cur;
        try { cur = await (await fetch("/api/current")).json(); }
        catch (e) { say("⚠️ 查询引擎状态失败：" + e.message); return; }
        if (cur.session) B.sid = cur.session;   /* 始终确认在当前这条共享旅程上 */
        if (cur.status === "done") { say("🏁 商机全流程已办结 · 归档成单，无待办任务"); return; }
        if (!cur.node || cur.node.node !== task) {
          say(
            "⏳ <b>「" + c.querySelector(".stall-title").textContent.trim() + "」还不能办理</b>：SOP 有先后顺序，" +
            "引擎当前等待 <b>「" + (cur.node ? cur.node.label : "-") + "」</b>（" + (cur.node ? cur.node.owner : "-") +
            "）——请先由对应角色办结。"
          );
          return;
        }
        /* 展示该任务的 AI 预填（确认前） */
        const fields = cur.node.fields || [];
        const fillsHtml = fields.length
          ? fields.map((f) => "· [" + MODE_TXT[f.mode] + "] <b>" + f.label + "</b>：" +
              (f.value == null || f.value === "" ? "（待录入）" : String(f.value)) +
              " ← " + (f.provenance ? f.provenance.title + " [" + f.provenance.ref_id + "]" : "无数据源")).join("<br>")
          : "（本任务无表单字段，确认即办结）";
        say("📋 <b>「" + cur.node.label + "」</b> · 负责 " + cur.node.owner + " · AI 预填如下，正在确认办结…<br>" + fillsHtml);
        try {
          const r = await jpost("/api/" + B.sid + "/confirm", { edits: {}, task: task });
          B.snap = r;
          refresh();   /* 办结后重取引擎状态：已办任务消失，若下一任务仍属本角色则出现 */
          if (r.status === "done") {
            markDone(c);
            const s = r.stats, v = s.verdicts;
            say(
              "🏁 <b>「" + cur.node.label + "」已办结 · 商机全流程完成</b> · 归档成单<br>字段共 " + s.total +
              " 项 · 静默 " + s.modes.silent + " / 建议 " + s.modes.suggest + " / 计算 " + s.modes.calc +
              " / 手动 " + s.modes.manual + " · 溯源：real " + v.real + " / infer " + v.infer + " / 无源 " + v.none
            );
          } else {
            markDone(c);
            say(
              "✅ <b>「" + cur.node.label + "」已办结</b>（Command(resume) 已推进后端流程图）<br>⇢ 引擎当前等待 <b>「" +
              r.node.label + "」</b> · 负责 " + r.node.owner + "——请切换到对应角色页面办理"
            );
          }
        } catch (e) { say("⚠️ 办结失败：" + e.message); }
      };
    });
  });
})();
