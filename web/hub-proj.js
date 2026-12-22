/* ============================================================
 * SunFlow 试验页（/role/{role}2）· 工作台队列「处理队列 / 项目列表」双页签
 * ------------------------------------------------------------
 * 只做两件事，全部在 DOM 上叠加，不改 role.js 一行：
 *   1) 收起「今日」右栏卡片（日历 + 今日日程），队列拿满整行宽度
 *   2) 卡头换成两枚页签：处理队列（原有内容原样保留）/ 项目列表（本文件渲染）
 *
 * 项目列表的口径与 /home/{role} 一致：按阶段 7 张流程卡 + 十列表格 + 搜索 / 等我。
 * 数据只读 /api/projects?role=…，点行直达项目详情（复用 role.js 的 openProject）。
 *
 * 为什么要 MutationObserver：mountHub() 在切领域页签、认领、发起后会整块重写
 * .hub-host 的 innerHTML，叠加的节点会被冲掉。这里监听 body，发现「没有打过标
 * 的 .hub-grid」就重新叠加一次，页签状态存在模块变量里，所以视觉上不闪。
 * ============================================================ */
(function () {
  "use strict";

  var PAGE = window.SUNFLOW_ROLE || "";
  if (!/2$/.test(PAGE)) return;                 /* 只认试验页 */
  var ROLE = PAGE.slice(0, -1);
  try {
    if (new URLSearchParams(location.search).get("entry") === "home") return;  /* 深链表单页归 home-bridge */
  } catch (e) {}

  var STAGES = ["前置", "初步沟通", "测算与报价", "踏勘和尽调", "综合评估", "意向合同签署", "签约完成"];

  var TAB = "queue";                    /* queue | proj，跨重挂保持 */
  /* 深链：?sfp=proj 直接落在项目列表页签（截图/评审时省一次点击） */
  try {
    var sp = new URLSearchParams(location.search).get("sfp");
    if (sp === "proj" || sp === "queue") TAB = sp;
  } catch (e) {}
  var F = { stage: null, me: false, q: "" };
  var DATA = null, LOADING = false, FAILED = false;

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function stageOf(p) {
    if (p.live || String(p.stage || "").indexOf("前置") >= 0) return "前置";
    for (var i = 0; i < STAGES.length; i++) {
      if (String(p.stage || "").indexOf(STAGES[i]) >= 0) return STAGES[i];
    }
    return "初步沟通";
  }
  function setText(el, v) {
    if (!el) return;
    if (el.textContent !== v) el.textContent = v;
  }
  function projectURL(pid) { return "/role/" + PAGE + "?entry=home&proj=" + encodeURIComponent(pid); }

  /* ---------------- 载入项目数据（只读接口，失败就如实说） ---------------- */
  function load() {
    if (LOADING || DATA) return;
    LOADING = true;
    fetch("/api/projects?role=" + encodeURIComponent(ROLE))
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) { DATA = (d && d.projects) || []; })
      .catch(function () { FAILED = true; })
      .then(function () { LOADING = false; repaint(); });
  }

  /* ---------------- 页签 ---------------- */
  function segHTML() {
    /* 计数只算 CRM 域：队列已收窄到 CRM（供应链演示行不再进入队列），
       若继续用 items.length，页签数字会多出队列里并不存在的行 */
    var n = (window.SUNFLOW_HUB_ITEMS || []).filter(function (i) { return i.terr === "crm"; }).length;
    var m = DATA ? DATA.length : "…";
    return '<div class="sfp-seg" role="tablist">' +
      '<button role="tab" data-sfp="queue" class="' + (TAB === "queue" ? "on" : "") + '">处理队列 <em>' + n + '</em></button>' +
      '<button role="tab" data-sfp="proj" class="' + (TAB === "proj" ? "on" : "") + '">项目列表 <em>' + m + '</em></button>' +
      '</div>';
  }
  function noteText() {
    return TAB === "proj"
      ? "与首页「项目查看」同一口径 · 十列同源 · 点任一行直达项目详情"
      : "CRM 域待办 · 徽标区分条目类型：待办 / 公共池 / SOP 起点";
  }

  /* ---------------- 按阶段的 7 张流程卡 ---------------- */
  function stagesHTML() {
    var list = DATA || [];
    return STAGES.map(function (s, i) {
      var sub = list.filter(function (p) { return stageOf(p) === s; });
      var mine = sub.filter(function (p) { return p.waiting_me; }).length;
      var done = sub.filter(function (p) { return p.done; }).length;
      var pct = sub.length ? Math.round(done / sub.length * 100) : 0;
      return '<div class="sfp-stage' + (F.stage === s ? " on" : "") + '" data-stage="' + esc(s) + '" title="只看「' + esc(s) + '」阶段">' +
        '<div class="sfp-stage-no">' + String(i).padStart(2, "0") + '</div>' +
        '<div class="sfp-stage-name">' + esc(s) + '</div>' +
        '<div class="sfp-stage-meta">' + sub.length + ' 个' + (mine ? ' · <b>' + mine + ' 等我</b>' : '') + '</div>' +
        '<div class="sfp-stage-bar"><i style="width:' + Math.max(sub.length ? 4 : 0, pct) + '%"></i></div>' +
        '</div>';
    }).join("");
  }

  /* ---------------- 行 ---------------- */
  function rowHTML(p) {
    var idx = STAGES.indexOf(stageOf(p));
    var pct = Math.max(8, Math.round(((p.stage_idx != null ? p.stage_idx : idx - 1) + 1) / 6 * 100));
    var cap = p.capacity && p.capacity !== "-" ? p.capacity : "";
    var amt = p.amount && p.amount !== "-" ? p.amount : "";
    var sub = [cap, amt].filter(Boolean).join(" · ") || "—";
    var st = p.status || (p.done ? "已完成" : "进行中");
    var stCls = st === "已完成" ? "done" : (st === "停滞" ? "idle" : "");
    var visit = (p.visit_at || "").trim();
    return '<div class="sfp-row' + (p.live ? " live" : "") + '" data-pid="' + esc(p.id) + '"' +
        ' data-stage="' + esc(stageOf(p)) + '" data-me="' + (p.waiting_me ? 1 : 0) + '"' +
        ' data-k="' + esc([p.name, p.customer, p.code, p.current_task, p.address].join(" ").toLowerCase()) + '">' +
      '<div class="sfp-c name"><div class="nm"><span class="t" title="' + esc(p.name) + '">' + esc(p.name) + '</span>' +
        (p.live ? '<i class="lv">LIVE</i>' : '') + (p.waiting_me ? '<i class="wm">等我</i>' : '') + '</div>' +
        '<div class="sub">' + esc(sub) + '</div></div>' +
      '<div class="sfp-c code" title="' + esc(p.code || "") + '">' + esc(p.code || "—") + '</div>' +
      '<div class="sfp-c stage" title="' + esc(p.stage) + '"><div class="st">' + esc(p.stage) + '</div>' +
        '<div class="bar"><i style="width:' + pct + '%"></i></div></div>' +
      '<div class="sfp-c task"><div class="tk" title="' + esc(p.current_task || "") + '">' + esc(p.current_task || "—") + '</div>' +
        '<div class="tk-sub" title="' + esc(p.summary || "") + '">' + esc(p.summary || "") + '</div></div>' +
      '<div class="sfp-c owner" title="销售经理 ' + esc(p.sales_owner || "—") + ' · 当前负责人 ' + esc(p.current_owner || "—") + '">' +
        esc(p.sales_owner || "—") + '</div>' +
      '<div class="sfp-c fu" title="' + (p.followups || 0) + ' 条跟进记录">📄 ' + (p.followups || 0) + '</div>' +
      (visit
        ? '<div class="sfp-c visit" title="约访 / 现场：' + esc(visit) + '">📅 ' + esc(visit) + '</div>'
        : '<div class="sfp-c visit empty" title="未约访">—</div>') +
      '<div class="sfp-c addr" title="' + esc(p.address || "") + '">' + esc(p.address || "—") + '</div>' +
      '<div class="sfp-c stt"><span class="dot ' + stCls + '"></span>' + esc(st) + '</div>' +
      '<div class="sfp-c upd" title="更新于 ' + esc(p.updated || "—") + ' · 创建于 ' + esc(p.created_at || "—") + '">' +
        '<div>' + esc(p.updated || "—") + '</div><div class="u2">' + esc(p.created_at || "—") + '</div></div>' +
      '</div>';
  }

  function filtered() {
    var list = (DATA || []).slice();
    if (F.stage) list = list.filter(function (p) { return stageOf(p) === F.stage; });
    if (F.me) list = list.filter(function (p) { return p.waiting_me; });
    if (F.q) list = list.filter(function (p) {
      return [p.name, p.customer, p.code, p.current_task, p.address].join(" ").toLowerCase().indexOf(F.q) >= 0;
    });
    return list;
  }

  /* ---------------- 面板 ---------------- */
  function paneHTML() {
    var list = filtered();
    var meN = (DATA || []).filter(function (p) { return p.waiting_me; }).length;
    var body;
    if (FAILED) {
      body = '<div class="sfp-empty">项目列表没取到（/api/projects?role=' + esc(ROLE) + '）· 刷新重试，或看 <a href="/home/' + esc(ROLE) + '">应用首页</a></div>';
      return '<div class="sfp-pane-b">' + body + '</div>';
    }
    if (!DATA) body = '<div class="sfp-empty">载入项目…</div>';
    else if (!list.length) body = '<div class="sfp-empty">没有符合条件的项目（清一下搜索 / 阶段 / 等我）</div>';
    else body = list.map(rowHTML).join("");

    return '' +
      '<div class="sfp-stages">' + stagesHTML() + '</div>' +
      '<div class="sfp-bar">' +
        '<div class="sfp-search"><span>🔍</span><input id="sfpQ" placeholder="搜索项目 / 客户 / 编号" value="' + esc(F.q) + '"></div>' +
        '<button class="sfp-chip' + (F.me ? " on" : "") + '" id="sfpMe">等待我处理 <b>' + meN + '</b></button>' +
        (F.stage || F.me || F.q ? '<button class="sfp-clear" id="sfpClear">清空筛选</button>' : '') +
        '<span class="sfp-sp"></span>' +
        '<span class="sfp-meta">共 <b>' + list.length + '</b> 个' + (F.stage ? ' · ' + esc(F.stage) : '') + '</span>' +
      '</div>' +
      '<div class="sfp-table"><div class="sfp-inner">' +
        '<div class="sfp-head">' +
          '<div>项目名称</div><div>项目编号</div><div>阶段</div><div>当前任务</div><div>销售经理</div>' +
          '<div>跟进</div><div>约访</div><div>地址</div><div>状态</div><div style="text-align:right">更新 / 创建</div>' +
        '</div>' +
        '<div class="sfp-rows">' + body + '</div>' +
      '</div></div>' +
      '<div class="sfp-pager">' +
        '<span>共 ' + list.length + ' 条 · 点任一行进项目详情（SOP 全流程可逐节点回看）</span>' +
        '<span class="sfp-sp"></span>' +
        '<a href="/home/' + esc(ROLE) + '">在应用首页打开完整列表 →</a>' +
      '</div>';
  }

  function paintPane(pane) {
    pane.innerHTML = paneHTML();
    var q = pane.querySelector("#sfpQ");
    if (q) {
      q.addEventListener("input", function () { F.q = this.value.trim().toLowerCase(); softRepaint(pane); });
      q.addEventListener("click", function (e) { e.stopPropagation(); });
    }
    var me = pane.querySelector("#sfpMe");
    if (me) me.addEventListener("click", function (e) { e.stopPropagation(); F.me = !F.me; paintPane(pane); });
    var cl = pane.querySelector("#sfpClear");
    if (cl) cl.addEventListener("click", function (e) { e.stopPropagation(); F.stage = null; F.me = false; F.q = ""; paintPane(pane); });
    pane.querySelectorAll(".sfp-stage").forEach(function (c) {
      c.addEventListener("click", function () {
        F.stage = F.stage === c.dataset.stage ? null : c.dataset.stage;
        paintPane(pane);
      });
    });
    pane.querySelectorAll(".sfp-row").forEach(function (r) {
      r.addEventListener("click", function () {
        var pid = r.dataset.pid;
        if (typeof window.SUNFLOW_OPEN_PROJECT === "function") {
          window.SUNFLOW_OPEN_PROJECT(pid, null, { detail: true });   /* 复用项目详情：五个页签都在 */
        } else {
          location.href = projectURL(pid);
        }
      });
    });
  }

  /* 搜索时只重画表格，别把输入框自己换掉（会丢焦点与光标） */
  function softRepaint(pane) {
    var list = filtered();
    var rows = pane.querySelector(".sfp-rows");
    if (!rows) return paintPane(pane);
    rows.innerHTML = list.length ? list.map(rowHTML).join("") : '<div class="sfp-empty">没有符合条件的项目</div>';
    rows.querySelectorAll(".sfp-row").forEach(function (r) {
      r.addEventListener("click", function () {
        var pid = r.dataset.pid;
        if (typeof window.SUNFLOW_OPEN_PROJECT === "function") window.SUNFLOW_OPEN_PROJECT(pid, null, { detail: true });
        else location.href = projectURL(pid);
      });
    });
    var meta = pane.querySelector(".sfp-meta");
    if (meta) meta.innerHTML = '共 <b>' + list.length + '</b> 个' + (F.stage ? ' · ' + esc(F.stage) : '');
    var pg = pane.querySelector(".sfp-pager span");
    if (pg) pg.textContent = "共 " + list.length + " 条 · 点任一行进项目详情（SOP 全流程可逐节点回看）";
  }

  /* ---------------- 叠加到 hub 上 ---------------- */
  function applyTab(grid) {
    var card = grid.querySelector(".hub-queue");
    if (!card) return;
    card.classList.toggle("sfp-proj", TAB === "proj");
    var seg = card.querySelector(".sfp-seg");
    if (seg) {
      seg.querySelectorAll("button").forEach(function (b) { b.classList.toggle("on", b.dataset.sfp === TAB); });
      if (!DATA) load();
      /* 赋值前先比一次：textContent 会替换文本节点，MutationObserver 会当变更，
         不加判断就会 40ms 一轮自激（看起来没坏，CPU 一直在跑） */
      setText(seg.querySelector('[data-sfp="proj"] em'), DATA ? String(DATA.length) : "…");
    }
    setText(card.querySelector(".sfp-note"), noteText());
    var pane = card.querySelector(".sfp-pane");
    if (pane && TAB === "proj" && !pane.dataset.painted) {
      pane.dataset.painted = "1";
      paintPane(pane);
    }
  }

  function transform(grid) {
    var card = grid.querySelector(".hub-queue");
    if (!card) return false;
    /* 只接管「销售岗」这类带「今日」右栏的 hub：收掉日历后队列吃满一行，
       项目列表才有足够宽度放十列。案头岗的右栏面板是它自己的分工信息，不动。 */
    if (!grid.querySelector(".hub-today")) return false;
    grid.dataset.sfp = "1";
    grid.classList.add("sfp-on", "sfp-1col");

    var head = card.querySelector(".hub-card-h");
    if (head && !head.querySelector(".sfp-seg")) {
      head.innerHTML = segHTML() + '<div class="hub-card-n sfp-note">' + noteText() + '</div>';
      head.querySelectorAll(".sfp-seg button").forEach(function (b) {
        b.addEventListener("click", function (e) {
          e.stopPropagation();
          TAB = b.dataset.sfp;
          applyTab(grid);
        });
      });
    }
    if (!card.querySelector(".sfp-pane")) {
      var pane = document.createElement("div");
      pane.className = "sfp-pane";
      card.appendChild(pane);
    }
    applyTab(grid);
    return true;
  }

  function ensure() {
    var grid = document.querySelector("#wsBody .hub-grid");
    if (!grid) return;
    if (grid.dataset.sfp === "1") { applyTab(grid); return; }
    transform(grid);
  }

  /* 外部（左栏「待办 / 项目」）也能切页签；不在工作台时返回 false，调用方自己兜底 */
  window.SF_HUB_TAB = function (t) {
    if (t !== "queue" && t !== "proj") return false;
    if (!document.querySelector("#wsBody .hub-grid")) return false;
    TAB = t;
    ensure();
    return true;
  };

  function repaint() {
    var grid = document.querySelector("#wsBody .hub-grid");
    if (!grid) return;
    if (grid.dataset.sfp !== "1") { transform(grid); return; }
    var card = grid.querySelector(".hub-queue");
    var pane = card && card.querySelector(".sfp-pane");
    if (pane && pane.dataset.painted) { pane.dataset.painted = ""; if (TAB === "proj") paintPane(pane); }
    applyTab(grid);
    var seg = card && card.querySelector(".sfp-seg");
    if (seg && DATA) setText(seg.querySelector('[data-sfp="proj"] em'), String(DATA.length));
  }

  /* role.js 会整块重写 hub：监听 body，缺标就补一次（自己插的节点会立刻返回，不会自激） */
  var tick = null;
  function schedule() {
    if (tick) return;
    tick = setTimeout(function () { tick = null; ensure(); }, 40);
  }
  function boot() {
    ensure();
    if (window.MutationObserver) {
      new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true });
    }
    /* 兜底：某些视图切换走的是 wsCache 还原，不产生 childList 变更 */
    setInterval(ensure, 1200);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
