/* ============================================================
 * SunFlow 试验页（/role/{role}2）· BOT 宿主外壳
 * ------------------------------------------------------------
 * 只换外壳，不碰业务：
 *   1) 原型顶栏（.topbar）收起，换成 BOT 顶栏（.bf-chrome）：
 *      面板开合 / 前进后退 / 全宽搜索 / 右侧工具簇 / 区域 / 语言 / 账号
 *   2) 76px 图标轨（.rail）收起，换成 BOT 左栏（.bf-rail）：
 *      品牌 + 新对话 + 平台导航（带角标/分组/折叠箭头）+ 底部账号
 *   3) 导航点击一律「转点」role.js 里那颗隐藏的原型 nav-item，
 *      所以 navActive / openDash / 视图缓存 / SOP 跳转全部照旧，本文件不复制任何业务逻辑。
 *
 * 样式：task-shell.css 里的 .bf-* 就是首页任务页那一套 BOT 骨架（视觉一致），
 *      本页独有的网格适配写在 skin-ism2.css 里。
 * 回退：服务端不注入本文件，页面立刻回到 76px 图标轨 + 原型顶栏。
 * ============================================================ */
(function () {
  "use strict";

  var PAGE = window.SUNFLOW_ROLE || "";
  if (!/2$/.test(PAGE)) return;                 /* 只认试验页（ism2 / iq2 / fl2 …） */
  var ROLE = PAGE.slice(0, -1);

  /* ?entry=home 是「应用首页 → 待办深链」，那套骨架归 home-bridge.js 管
     （它带 sf-focus：只留一张任务表单）。这里让路，避免两套顶栏抢同一页。 */
  try {
    if (new URLSearchParams(location.search).get("entry") === "home") return;
  } catch (e) {}

  /* ---------------- 图标（16×16 线性，与 task-shell.css 的 .bf-* 口径一致） ---------------- */
  var ICON = {
    panel: '<rect x="2" y="2.6" width="12" height="10.8" rx="1.6"/><path d="M6.4 2.6v10.8"/>',
    left: '<path d="M10 3.4L5.4 8l4.6 4.6"/>',
    edit: '<path d="M3.2 12.8l.5-2.6 7-7a1.5 1.5 0 012.1 2.1l-7 7z"/><path d="M9.6 3.9l2.5 2.5"/>',
    grid4: '<rect x="2.4" y="2.4" width="4.4" height="4.4" rx="1"/><rect x="9.2" y="2.4" width="4.4" height="4.4" rx="1"/><rect x="2.4" y="9.2" width="4.4" height="4.4" rx="1"/><rect x="9.2" y="9.2" width="4.4" height="4.4" rx="1"/>',
    chart: '<path d="M2.6 13.2h10.8"/><path d="M4.6 10.8V6.6M8 10.8V3.6M11.4 10.8V8.2"/>',
    chat: '<path d="M2.8 3.2a1.4 1.4 0 011.4-1.4h7.6a1.4 1.4 0 011.4 1.4v5.6a1.4 1.4 0 01-1.4 1.4H6.4L3.4 13V3.2z"/>',
    doc: '<path d="M4 1.8h5.2L12.8 5.4v8a1 1 0 01-1 1H4a1 1 0 01-1-1V2.8a1 1 0 011-1z"/><path d="M9 2v3.6h3.6"/>',
    list: '<path d="M5.6 4.4h8M5.6 8h8M5.6 11.6h8"/><circle cx="2.9" cy="4.4" r=".8"/><circle cx="2.9" cy="8" r=".8"/><circle cx="2.9" cy="11.6" r=".8"/>',
    brief: '<rect x="2.2" y="4.6" width="11.6" height="8" rx="1.4"/><path d="M5.6 4.6V3.4A1.2 1.2 0 016.8 2.2h2.4a1.2 1.2 0 011.2 1.2v1.2M2.2 8h11.6"/>',
    target: '<circle cx="8" cy="8" r="5.6"/><circle cx="8" cy="8" r="2.2"/>',
    grid: '<rect x="2" y="2" width="5" height="5" rx="1.2"/><rect x="9" y="2" width="5" height="5" rx="1.2"/><rect x="2" y="9" width="5" height="5" rx="1.2"/><rect x="9" y="9" width="5" height="5" rx="1.2"/>',
    more: '<circle cx="4" cy="4" r="1"/><circle cx="8" cy="4" r="1"/><circle cx="12" cy="4" r="1"/><circle cx="4" cy="8" r="1"/><circle cx="8" cy="8" r="1"/><circle cx="12" cy="8" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="8" cy="12" r="1"/><circle cx="12" cy="12" r="1"/>',
    cog: '<circle cx="8" cy="8" r="2.2"/><path d="M8 1.8v1.7M8 12.5v1.7M1.8 8h1.7M12.5 8h1.7M3.6 3.6l1.2 1.2M11.2 11.2l1.2 1.2M12.4 3.6l-1.2 1.2M4.8 11.2l-1.2 1.2"/>',
    search: '<circle cx="7" cy="7" r="4.4"/><path d="M10.2 10.2L14 14"/>',
    collapse: '<path d="M10 3L5 8l5 5"/>',
    chev: '<path d="M5 3l5 5-5 5"/>',
    bell: '<path d="M4.2 6.4a3.8 3.8 0 017.6 0c0 3 1 4.2 1 4.2H3.2s1-1.2 1-4.2z"/><path d="M6.6 12.4a1.5 1.5 0 002.8 0"/>',
    folder: '<path d="M2.2 4.2a1.2 1.2 0 011.2-1.2h3l1.6 1.8h4.6a1.2 1.2 0 011.2 1.2v5.6a1.2 1.2 0 01-1.2 1.2H3.4a1.2 1.2 0 01-1.2-1.2V4.2z"/>',
    img: '<rect x="2.2" y="3" width="11.6" height="10" rx="1.4"/><circle cx="5.8" cy="6.4" r="1.1"/><path d="M3 11.4l3.2-3 2.4 2.2 2-1.8 2.4 2.2"/>'
  };
  function ic(name, style) {
    return '<svg viewBox="0 0 16 16"' + (style ? ' style="' + style + '"' : '') + '>' + ICON[name] + '</svg>';
  }
  function toast(ico, msg) { if (typeof window.toast === "function") window.toast(ico, msg); }

  /* ---------------- BOT 顶栏 ---------------- */
  function chromeHTML() {
    return '' +
      '<header class="bf-chrome">' +
        '<button class="bf-cbtn" id="bfPanel" title="收起 / 展开左栏">' + ic("panel") + '</button>' +
        '<button class="bf-cbtn" id="bfBack" title="返回上一页">' + ic("left") + '</button>' +
        '<button class="bf-cbtn dis" id="bfFwd" title="前进">' + ic("left", "transform:scaleX(-1)") + '</button>' +
        '<div class="bf-search" id="bfSearch">' + ic("search", "width:12px;height:12px") +
          '<input id="bfSearchInput" type="text" placeholder="搜索全站：客户 / 合同 / 采购单 / 项目…" autocomplete="off">' +
          '<span class="bf-search-go">搜索</span><span class="kbd">⌘K</span>' +
        '</div>' +
        '<div class="bf-tools">' +
          '<button class="bf-cbtn" id="bfBell" title="待办提醒">' + ic("bell") + '<i class="bf-dot"></i></button>' +
          '<button class="bf-cbtn" data-plat="消息" title="消息">' + ic("chat") + '</button>' +
          '<button class="bf-cbtn" data-plat="素材" title="素材">' + ic("img") + '</button>' +
          '<button class="bf-cbtn" data-plat="文件" title="文件">' + ic("folder") + '</button>' +
        '</div>' +
        '<span class="bf-region" title="当前经营区域">意大利区 · 屋顶/车棚光伏</span>' +
        '<div class="bf-sep"></div>' +
        '<button class="bf-lang" id="bfLang">中文' + ic("chev", "width:9px;height:9px;margin-left:3px;stroke:#b4b4c2") + '</button>' +
        '<button class="bf-me" id="bfMe"><span class="av">陈</span><span class="bf-me-n">陈彦云</span>' + ic("chev", "width:10px;height:10px") + '</button>' +
      '</header>';
  }

  /* ---------------- BOT 左栏 ---------------- */
  function railHTML() {
    function nav(o) {
      var badge = o.num != null
        ? '<span class="num' + (o.hot ? ' hot' : '') + '">' + o.num + '</span>'
        : (o.car ? '<span class="car">' + ic("chev") + '</span>' : '');
      return '<div class="bf-nav' + (o.on ? ' on' : '') + '" data-bf="' + o.key + '" title="' + (o.tip || o.label) + '">' +
        ic(o.ico) + '<span class="bf-lb">' + o.label + '</span>' + badge + '</div>';
    }
    var sep = '<div class="bf-rsep"></div>';
    return '' +
      '<aside class="bf-rail">' +
        '<div class="bf-brand" title="集团工作台 · CRM 域 · 内部销售经理（意大利区 · 屋顶/车棚光伏）">' +
          '<div class="mark">☀</div>' +
          '<div class="bf-brand-t"><b>SunFlow</b><i>集团工作台 · CRM 域</i></div>' +
          '<button class="bf-brand-x" id="bfPanel2" title="收起左栏">' + ic("collapse") + '</button>' +
        '</div>' +
        nav({ key: "new", ico: "edit", label: "新对话", tip: "新对话 · 把事交给 Agent" }) +
        nav({ key: "overview", ico: "grid4", label: "工作台", on: true, tip: "工作台 · 跨领域今日要点" }) +
        nav({ key: "dash", ico: "chart", label: "数据看板", tip: "数据看板" }) +
        nav({ key: "msg", ico: "chat", label: "消息", tip: "消息 · 由集团平台提供" }) +
        nav({ key: "doc", ico: "doc", label: "文档", tip: "文档 · 由集团平台提供" }) +
        sep +
        nav({ key: "todo", ico: "list", label: "待办", num: 0, hot: true, tip: "待办 · 跨领域统一队列" }) +
        nav({ key: "crm", ico: "target", label: "CRM 域", car: true, tip: "CRM 域 · 商机 / 合同 / 报价" }) +
        nav({ key: "prj", ico: "brief", label: "项目", car: true, tip: "项目 · 打开应用首页的项目列表" }) +
        nav({ key: "sc", ico: "grid", label: "供应链", car: true, tip: "供应链 · 由集团平台提供" }) +
        sep +
        nav({ key: "more", ico: "more", label: "更多", car: true, tip: "更多应用" }) +
        nav({ key: "set", ico: "cog", label: "设置", car: true, tip: "设置" }) +
        '<div class="bf-grow"></div>' +
        '<div class="bf-user" id="bfUser"><div class="av">陈</div><div class="nm">陈彦云</div></div>' +
      '</aside>';
  }

  /* ---------------- 挂载 ---------------- */
  function mount() {
    if (document.querySelector(".bf-chrome")) return true;
    var shell = document.querySelector(".shell");
    if (!shell || !document.querySelector(".rail .nav")) return false;

    document.body.classList.add("sf-bot");
    if (localStorage.getItem("sf.bot.rail") === "mini") document.body.classList.add("sf-bot-mini");

    document.body.insertAdjacentHTML("afterbegin", chromeHTML());
    shell.insertAdjacentHTML("afterbegin", railHTML());

    wireChrome(shell);
    wireRail(shell);
    syncBadge();
    setInterval(syncBadge, 1500);
    if (/\bprobe\b/.test(location.search)) setTimeout(probe, 900);
    return true;
  }

  /* 量一把骨架宽度（?probe 才跑）：排查挤压/横溢时看 title 就够，不用开控制台 */
  function probe() {
    function w(sel) { var el = document.querySelector(sel); return el ? el.offsetWidth : -1; }
    var parts = [
      "rail:" + w(".bf-rail"), "ws:" + w(".ws"), "chat:" + w(".chat"),
      "hub:" + w(".hub-grid"), "queue:" + w(".hub-queue"),
      "sw:" + document.documentElement.scrollWidth,
      "cw:" + document.documentElement.clientWidth
    ];
    document.title = parts.join(" ");
  }

  /* ---------------- 顶栏交互 ---------------- */
  function wireChrome(shell) {
    var panel = document.getElementById("bfPanel");
    var back = document.getElementById("bfBack");
    var input = document.getElementById("bfSearchInput");

    if (panel) panel.addEventListener("click", toggleRail);
    var p2 = document.getElementById("bfPanel2");
    if (p2) p2.addEventListener("click", toggleRail);

    if (back) back.addEventListener("click", function () {
      if (history.length > 1) history.back();
      else toast("🧭", "已经是第一页了");
    });

    document.querySelectorAll(".bf-tools [data-plat]").forEach(function (b) {
      b.addEventListener("click", function () { toast("🧩", b.dataset.plat + " · 由集团平台提供（演示）"); });
    });
    var bell = document.getElementById("bfBell");
    if (bell) bell.addEventListener("click", function () {
      var n = (window.SUNFLOW_HUB_ITEMS || []).length;
      toast("🔔", n ? "还有 " + n + " 项待办等你处理" : "没有待办，今天清空了");
    });
    var lang = document.getElementById("bfLang");
    if (lang) lang.addEventListener("click", function () { toast("🌐", "界面语言 · 由集团平台提供（演示）"); });
    var me = document.getElementById("bfMe");
    if (me) me.addEventListener("click", function () { toast("👤", "陈彦云 · 内部销售经理（意大利区）"); });

    if (input) {
      input.addEventListener("keydown", function (e) {
        if (e.key !== "Enter") return;
        var q = input.value.trim();
        toast("🔍", q ? "「" + q + "」· 全站搜索由集团平台提供（演示）" : "输入关键词再搜");
      });
    }
    /* ⌘K / Ctrl+K 聚焦全站搜索 */
    document.addEventListener("keydown", function (e) {
      if ((e.metaKey || e.ctrlKey) && (e.key === "k" || e.key === "K")) {
        e.preventDefault();
        if (input) { input.focus(); input.select(); }
      }
    });
  }

  function toggleRail() {
    var mini = document.body.classList.toggle("sf-bot-mini");
    try { localStorage.setItem("sf.bot.rail", mini ? "mini" : "full"); } catch (e) {}
  }

  /* ---------------- 左栏交互：全部转点原型那颗隐藏的 nav-item ---------------- */
  function wireRail(shell) {
    var role = ROLE;
    var acts = {
      /* 新对话 = 打开右栏对话并把光标放进去（不新造会话） */
      "new": function () {
        shell.classList.remove("chat-off");
        var inp = document.getElementById("cmdInput");
        if (inp) { inp.focus(); inp.select && inp.select(); }
      },
      "todo": function () {
        if (typeof window.SF_HUB_TAB === "function" && window.SF_HUB_TAB("queue")) {
          var q = document.querySelector(".hub-queue");
          if (q) q.scrollIntoView({ block: "nearest", behavior: "smooth" });
          return;
        }
        var q2 = document.querySelector(".hub-queue");
        if (q2) q2.scrollIntoView({ block: "nearest", behavior: "smooth" });
        else toast("🧩", "当前不在工作台首页，回工作台后看待办队列");
      },
      "crm": function () { toast("🧭", "CRM 域 · 商机 / 合同 / 报价就在下面这条队里，点待办直接办"); },
      /* 项目：优先切到工作台里的「项目列表」页签；不在工作台时才回应用首页 */
      "prj": function () {
        if (typeof window.SF_HUB_TAB === "function" && window.SF_HUB_TAB("proj")) return;
        location.href = "/home/" + role;
      },
      "msg": function () { toast("🧩", "消息 · 由集团平台提供（演示）"); },
      "doc": function () { toast("🧩", "文档 · 由集团平台提供（演示）"); },
      "sc": function () { toast("🧩", "供应链 · 由集团平台提供（演示）"); },
      "more": function () { toast("🧩", "更多应用 · 由集团平台提供（演示）"); },
      "set": function () { toast("🧩", "设置 · 由集团平台提供（演示）"); }
    };

    document.querySelectorAll(".bf-rail .bf-nav").forEach(function (el) {
      el.addEventListener("click", function () {
        var k = el.dataset.bf;
        /* 工作台 / 数据看板：转点原型导航，视图与缓存完全一致 */
        var orig = document.querySelector('.rail .nav-item[data-nav="' + k + '"]');
        if (orig) { orig.click(); markOn(k); return; }
        if (acts[k]) acts[k]();
      });
    });
    var u = document.getElementById("bfUser");
    if (u) u.addEventListener("click", function () { toast("👤", "陈彦云 · 内部销售经理（意大利区）· 账号由集团平台提供（演示）"); });

    /* 原型 nav-item 的 active 变了 → 同步到 BOT 左栏（首屏/切视图都跟得上） */
    var watch = document.querySelectorAll('.rail .nav-item[data-nav]');
    if (window.MutationObserver && watch.length) {
      var mo = new MutationObserver(function () {
        watch.forEach(function (o) { if (o.classList.contains("active")) markOn(o.dataset.nav); });
      });
      watch.forEach(function (o) { mo.observe(o, { attributes: true, attributeFilter: ["class"] }); });
    }
  }

  function markOn(k) {
    document.querySelectorAll(".bf-rail .bf-nav").forEach(function (n) {
      n.classList.toggle("on", n.dataset.bf === k);
    });
  }

  function syncBadge() {
    var b = document.querySelector('.bf-rail .bf-nav[data-bf="todo"] .num');
    if (!b) return;
    var n = (window.SUNFLOW_HUB_ITEMS || []).length;
    b.textContent = n ? String(n) : "0";
    b.style.display = n ? "" : "none";
  }

  /* ---------------- 等 role.js 把 hub 建好再挂 ---------------- */
  function boot() {
    var tries = 0;
    (function tick() {
      if (mount()) return;
      if (++tries > 80) return;             /* 4s 还没好就放弃，页面保持原型形态 */
      setTimeout(tick, 50);
    })();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
