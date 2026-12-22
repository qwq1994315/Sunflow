/* SunFlow 应用首页桥：仅在 /role/{role}?entry=home 时由服务端注入。
 * 三件事：
 *   1) 深链：?todo=<pid>:<task> → 等后端待办卡渲染出来后，替用户「点」那张卡，
 *      打开与手工点击完全相同的 SOP 办理页（live 卡走引擎链路，演示卡开节点表单）。
 *   2) 任务页换骨架：进到待办后，原型自己的顶栏 / 左栏待办 / 右栏对话全部收起，
 *      换成 BOT 的顶栏 + 左栏（与 /home/{role} 同一套），内容区只留任务表单卡片。
 *   3) 回巢：任务页页头一个「← 应用首页」，其余页面顶栏一个「⌂ 应用首页」。
 * 不改 role.js 任何行为；没有这两个参数时脚本完全静默。
 */
(function () {
  "use strict";

  var params;
  try { params = new URLSearchParams(location.search); } catch (e) { return; }
  if (!params || params.get("entry") !== "home") return;

  var pageKey = window.SUNFLOW_ROLE || "ism";
  var role = String(pageKey).replace(/2$/, "");      /* ism2 → ism */
  var todoId = params.get("todo") || "";
  var view = params.get("view") || "";
  var projId = params.get("proj") || "";

  /* ---------- 0. 首帧遮罩 ----------
   * 见 prototype.html <head>：带深链参数时它已在首帧前给 <html> 打了 data-sf-boot，
   * 把 body 压住只留一个转圈。这里负责「目标页面真的渲染好了」再摘掉，淡入。
   * 不这么做的话，role.js 会先把整块工作台首页画出来，用户就看到闪一下首页。 */
  var revealed = false;
  var FORM_IN = ".v3-sec, .cf-card";      /* SOP 卡片 / 空白新单（classic 布局） */
  function reveal() {
    if (revealed) return;
    revealed = true;
    var el = document.documentElement;
    if (el && el.getAttribute("data-sf-boot") !== null) el.removeAttribute("data-sf-boot");
  }
  function revealWhenReady(probe, budget) {
    var t0 = Date.now();
    var t = setInterval(function () {
      if (revealed) { clearInterval(t); return; }
      var ok = false;
      try { ok = !!probe(); } catch (e) { ok = false; }
      if (ok || Date.now() - t0 > (budget || 1500)) { clearInterval(t); reveal(); }
    }, 50);
  }

  var ICON = {
    list: '<path d="M5.6 4.4h8M5.6 8h8M5.6 11.6h8"/><circle cx="2.9" cy="4.4" r=".8"/><circle cx="2.9" cy="8" r=".8"/><circle cx="2.9" cy="11.6" r=".8"/>',
    back: '<path d="M10 3L5 8l5 5"/>',
    search: '<circle cx="7" cy="7" r="4.4"/><path d="M10.2 10.2L14 14"/>',
    plus: '<path d="M8 3v10M3 8h10"/>',
    zap: '<path d="M8.8 1.6L3.4 8.8h3.4L7.2 14.4l5.4-7.2H9.2z"/>',
    chat: '<path d="M2.8 3.2a1.4 1.4 0 011.4-1.4h7.6a1.4 1.4 0 011.4 1.4v5.6a1.4 1.4 0 01-1.4 1.4H6.4L3.4 13V3.2z"/>',
    folder: '<path d="M2.2 4.2a1.2 1.2 0 011.2-1.2h3l1.6 1.8h4.6a1.2 1.2 0 011.2 1.2v5.6a1.2 1.2 0 01-1.2 1.2H3.4a1.2 1.2 0 01-1.2-1.2V4.2z"/>',
    slider: '<path d="M2.4 5h6.2M11.6 5h2M2.4 11h2M7.4 11h6.2"/><circle cx="9.8" cy="5" r="1.7"/><circle cx="5.6" cy="11" r="1.7"/>',
    chev: '<path d="M5 3l5 5-5 5"/>',
    collapse: '<path d="M10 3L5 8l5 5"/>',
    edit: '<path d="M3.2 12.8l.5-2.6 7-7a1.5 1.5 0 012.1 2.1l-7 7z"/><path d="M9.6 3.9l2.5 2.5"/>',
    grid4: '<rect x="2.4" y="2.4" width="4.4" height="4.4" rx="1"/><rect x="9.2" y="2.4" width="4.4" height="4.4" rx="1"/><rect x="2.4" y="9.2" width="4.4" height="4.4" rx="1"/><rect x="9.2" y="9.2" width="4.4" height="4.4" rx="1"/>',
    cal: '<rect x="2.4" y="3" width="11.2" height="10.4" rx="1.4"/><path d="M2.4 6.4h11.2M5.4 1.8V4M10.6 1.8V4"/>',
    mail: '<rect x="2" y="3.2" width="12" height="9.6" rx="1.4"/><path d="M2.4 4.2L8 8.6l5.6-4.4"/>',
    doc: '<path d="M4 1.8h5.2L12.8 5.4v8a1 1 0 01-1 1H4a1 1 0 01-1-1V2.8a1 1 0 011-1z"/><path d="M9 2v3.6h3.6"/>',
    briefcase: '<rect x="2.2" y="4.6" width="11.6" height="8" rx="1.4"/><path d="M5.6 4.6V3.4A1.2 1.2 0 016.8 2.2h2.4a1.2 1.2 0 011.2 1.2v1.2M2.2 8h11.6"/>',
    grid: '<rect x="2" y="2" width="5" height="5" rx="1.2"/><rect x="9" y="2" width="5" height="5" rx="1.2"/><rect x="2" y="9" width="5" height="5" rx="1.2"/><rect x="9" y="9" width="5" height="5" rx="1.2"/>',
    cog: '<circle cx="8" cy="8" r="2.2"/><path d="M8 1.8v1.7M8 12.5v1.7M1.8 8h1.7M12.5 8h1.7M3.6 3.6l1.2 1.2M11.2 11.2l1.2 1.2M12.4 3.6l-1.2 1.2M4.8 11.2l-1.2 1.2"/>',
    grid9: '<circle cx="4" cy="4" r="1"/><circle cx="8" cy="4" r="1"/><circle cx="12" cy="4" r="1"/><circle cx="4" cy="8" r="1"/><circle cx="8" cy="8" r="1"/><circle cx="12" cy="8" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="8" cy="12" r="1"/><circle cx="12" cy="12" r="1"/>'
  };
  function ic(name, style) {
    return '<svg viewBox="0 0 16 16"' + (style ? ' style="' + style + '"' : '') + '>' + ICON[name] + '</svg>';
  }

  /* ---------- 1. 任务页：换成 BOT 骨架 ---------- */
  function chromeHTML() {
    return '' +
      '<header class="bf-chrome">' +
        '<button class="bf-cbtn" title="标签页列表">' + ic("list") + '</button>' +
        '<button class="bf-cbtn" id="bfBack" title="返回 CRM 应用首页">' + ic("back") + '</button>' +
        '<button class="bf-cbtn dis" title="前进">' + ic("back", "transform:scaleX(-1)") + '</button>' +
        '<div class="bf-search">' + ic("search", "width:12px;height:12px") + '搜索全站…<span class="kbd">⌘K</span></div>' +
        '<div class="bf-tools">' +
          '<button class="bf-cbtn">' + ic("plus") + '</button>' +
          '<button class="bf-cbtn">' + ic("zap") + '</button>' +
          '<button class="bf-cbtn">' + ic("chat") + '</button>' +
          '<button class="bf-cbtn">' + ic("folder") + '</button>' +
          '<button class="bf-cbtn">' + ic("slider") + '</button>' +
        '</div>' +
        '<div class="bf-sep"></div>' +
        '<span class="bf-prev">Preview</span>' +
        '<button class="bf-lang">中文</button>' +
        '<button class="bf-me"><span class="av">CY</span>' + ic("chev") + '</button>' +
      '</header>';
  }

  function railHTML() {
    function nav(icon, label, extra, cls, id) {
      return '<div class="bf-nav' + (cls ? ' ' + cls : '') + '"' + (id ? ' id="' + id + '"' : '') + '>' +
        ic(icon) + label + (extra || '') + '</div>';
    }
    var car = '<span class="car">' + ic("chev") + '</span>';
    return '' +
      '<aside class="bf-rail">' +
        '<div class="bf-brand"><div class="mark">W</div><b>WiseGlow</b><span class="sp"></span>' + ic("collapse") + '</div>' +
        nav("edit", "新对话", '<span class="dot"></span>') +
        nav("grid4", "工作台", '<span class="num">3</span>') +
        nav("cal", "日程与会议", '<span class="num">55</span>') +
        nav("chat", "消息", '<span class="num hot">99+</span>') +
        nav("mail", "邮件") +
        nav("doc", "文档") +
        '<div class="bf-rsep"></div>' +
        nav("briefcase", "项目", car) +
        nav("grid", "项目总览") +
        nav("briefcase", "CRM", "", "on", "bfCrm") +
        nav("folder", "工作", car) +
        nav("doc", "我的内容", '<span class="num">5</span>') +
        nav("list", "任务", '<span class="num">6</span>') +
        '<div class="bf-rsep"></div>' +
        nav("grid9", "更多", car) +
        nav("cog", "设置") +
        '<div class="bf-grow"></div>' +
        '<div class="bf-user"><div class="av">CY</div><div class="nm">chengyanyun</div></div>' +
      '</aside>';
  }

  function mountHost() {
    if (document.querySelector(".bf-chrome")) return;
    document.body.classList.add("sf-focus");
    document.body.insertAdjacentHTML("afterbegin", chromeHTML());
    var shell = document.querySelector(".shell");
    if (shell) shell.insertAdjacentHTML("afterbegin", railHTML());

    var back = document.getElementById("bfBack");
    if (back) back.addEventListener("click", function () { location.href = "/home/" + role; });
    var crm = document.getElementById("bfCrm");
    if (crm) crm.addEventListener("click", function () { location.href = "/home/" + role; });
    fixCrumb();
    mountAsk();
  }

  /* 面包屑首段是原型的「工作台」：办理页挂在 BOT 的 CRM 应用下，改口径为 CRM。
     wsHead() 每次切视图都会重写这行，所以要监听。 */
  function fixCrumb() {
    var crumb = document.getElementById("wsCrumb");
    if (!crumb) return;
    var patch = function () {
      var t = crumb.textContent || "";
      if (t.indexOf("工作台") === 0) crumb.textContent = "CRM" + t.slice(3);
    };
    patch();
    if (window.MutationObserver) new MutationObserver(patch).observe(crumb, { childList: true, characterData: true, subtree: true });
  }

  /* ---------- 问 CRM AI：办理页保留对话入口 ----------
   * 首页的按钮在应用头（appbar），点进待办后那一条 header 不在页面上了，
   * 所以这里在任务页页头右侧补同一个按钮，点开 = 原型自己的右栏对话（.chat）。
   * 不新造对话，复用 role.js 已绑好的一切（发送、快捷指令、任务上下文）。 */
  var ASK_SVG =
    '<svg viewBox="0 0 16 16"><path d="M7.4 1.8l1.4 3.2 3.2 1.4-3.2 1.4-1.4 3.2-1.4-3.2L2.8 6.4l3.2-1.4z"/>' +
    '<path d="M12.6 10.4l.6 1.4 1.4.6-1.4.6-.6 1.4-.6-1.4-1.4-.6 1.4-.6z"/></svg>';

  function setChat(on) {
    var shell = document.querySelector(".shell");
    if (on && shell) shell.classList.remove("chat-off");
    document.body.classList.toggle("sf-chat-on", !!on);
    var btn = document.getElementById("sfAsk");
    if (btn) {
      btn.classList.toggle("on", !!on);
      btn.title = on ? "收起与 CRM Agent 的对话" : "和 CRM Agent 边办边聊";
      btn.setAttribute("aria-expanded", on ? "true" : "false");
    }
    var area = document.getElementById("chatArea");
    if (on && area) area.scrollTop = area.scrollHeight;
  }

  function mountAsk() {
    if (document.getElementById("sfAsk")) return;
    var head = document.querySelector(".ws-head");
    if (!head) return;
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "sf-ask";
    btn.id = "sfAsk";
    btn.title = "和 CRM Agent 边办边聊";
    btn.setAttribute("aria-controls", "chatArea");
    btn.setAttribute("aria-expanded", "false");
    btn.innerHTML = ASK_SVG + "问 CRM AI";
    var tag = document.getElementById("wsTag");
    if (tag && tag.parentNode === head) head.insertBefore(btn, tag);
    else head.appendChild(btn);

    btn.addEventListener("click", function (e) {
      e.preventDefault();
      setChat(!document.body.classList.contains("sf-chat-on"));
    });

    /* 原型自带的「⟨ 收起面板」：在办理页里就是收起对话栏。
       原型那句 toast 写的是「右下角随时唤回」，可这里的唤回入口是页头按钮，
       所以拦下原型这一次点击，用我们自己的收栏 + 文案。 */
    document.addEventListener("click", function (e) {
      var t = e.target;
      if (!t || t.id !== "chatFold") return;
      e.preventDefault();
      e.stopPropagation();
      setChat(false);
      if (typeof window.toast === "function") window.toast("✦", "对话已收起 · 点页头「问 CRM AI」随时唤回");
    }, true);
  }

  /* ---------- 2. 回巢入口 ---------- */  function backHomeLink() {
    var a = document.createElement("a");
    a.className = "bf-back-home";
    a.href = "/home/" + role;
    a.title = "返回 CRM 应用首页";
    a.innerHTML = ic("back") + "应用首页";
    return a;
  }

  function mountBack() {
    if (document.getElementById("sfHomeBack")) return;
    var focus = document.body.classList.contains("sf-focus");
    /* 任务页：顶栏左侧就是返回；这里在页头再放一个显式入口，避免用户找不到路 */
    var host = focus ? document.querySelector(".ws-head") : document.querySelector(".topbar");
    if (!host) return;
    var a = backHomeLink();
    a.id = "sfHomeBack";
    if (focus) {
      a.style.cssText += "align-self:flex-start;";
      host.insertBefore(a, host.firstChild);
    } else {
      a.className = "";
      a.style.cssText =
        "display:inline-flex;align-items:center;gap:4px;height:26px;padding:0 10px;" +
        "margin-left:2px;border:1px solid var(--border,#e8e8ed);border-radius:7px;" +
        "font-size:12px;color:var(--text-2,#515154);text-decoration:none;background:#fff;";
      var anchor = host.querySelector(".tb-search") || host.children[1];
      host.insertBefore(a, anchor || null);
    }
  }

  /* ---------- 3. 深链打开待办 ---------- */
  var opened = false;
  function tryOpen() {
    if (opened || !todoId) return true;
    var card = document.querySelector('.stall-card[data-todo="' + todoId.replace(/"/g, "") + '"]');
    if (card && card.style.display !== "none") {
      opened = true;
      card.scrollIntoView({ block: "nearest" });
      /* prototype.html 的 doSop() 里写死了 1 秒打字动画（给「从侧栏点 SOP」设计的过渡）。
         深链进来时用户已经点过那张待办了，这 1 秒就是纯等；临时换掉它直接渲染，
         click 走完立刻还原，其它入口的动画一点不受影响。 */
      var origDo = window.doSop, restored = false;
      function restoreDo() {
        if (restored) return;
        restored = true;
        if (typeof origDo === "function") window.doSop = origDo;
      }
      if (typeof origDo === "function" && typeof window.showFormView === "function") {
        window.doSop = function (k) {
          restoreDo();
          window.showFormView(k);
        };
        setTimeout(restoreDo, 1500);
      }
      card.click();          /* 与手工点击同一条链路：openTodo(t) */
      /* 注意：不能在这里 setTimeout(restoreDo, 0)。openTodoNode 要先 await 项目详情，
         网络回调一定晚于 0ms 定时器——还原会抢在 doSop 被调用之前，等于白换。 */
      /* 表单是同步渲染的，但可能还要拉项目详情：等它真的出现在 DOM 里再揭面 */
      revealWhenReady(function () { return !!document.querySelector(FORM_IN); }, 1500);
      return true;
    }
    return false;
  }

  /* ---------- 4. 直达「项目查看」 ---------- */
  var viewed = false;
  function tryView() {
    if (viewed || view !== "projects") return true;
    /* 两种首页形态各有一个「项目查看」入口：冷启动瓦片 / 集团入口能力卡 */
    var entry = document.querySelector('.qa[data-qa="projects"]') ||
      document.querySelector('.hub-tool[data-act="projects"]');
    if (entry && entry.offsetParent !== null) {
      viewed = true;
      entry.click();         /* 与手工点击同一条链路：openProjects() */
      setTimeout(reveal, 1100);   /* openProjects 是 async：等它把列表渲染出来再揭面 */
      return true;
    }
    return false;
  }

  /* ---------- 5. 直达「项目详情」 ----------
   * 应用首页项目列表点行 → ?entry=home&proj=<pid>，这里把详情页直接渲染出来，
   * 不再先落到「项目查看」列表让人再点一次。
   * openProject 由 role.js 暴露（window.SUNFLOW_OPEN_PROJECT）：详情/取数/节点回看
   * 全走它同一套实现，本脚本只负责「什么时候调」。
   * opts.detail=true：即使这个项目正卡在我手上，也先进档案页——列表的语义是「看项目」，
   * 办不办由档案页上的「去处理」决定。 */
  function tryProject() {
    if (!projId) return true;
    var open = window.SUNFLOW_OPEN_PROJECT;
    if (typeof open !== "function") return false;     /* role.js 还没执行完，继续等 */
    open(projId, null, { detail: true });
    setTimeout(reveal, 1100);      /* 详情要拉一次项目数据，别在空白时就揭面 */
    return true;
  }

  /* ---------- 6. 直达「新建」（空白单：线索 / 商机） ----------
   * 应用首页右上角「新建」下拉（ISM / SM 可见）：
   *   新建线索 → ?entry=home&new=1    → showFormView("lead")（原型按 new=1 清空重排）
   *   新建商机 → ?entry=home&newOpp=1 → showFormView("opp")（SOP_FORMS.opp 自带 classic 定义）
   * 两张单共用 classic 渲染，这里只负责「落地就把它打开」。
   * role.js 的 boot 是异步的（先拉 /api/todos 再渲染首页），抢在它前面调会被它盖掉，
   * 所以轮询：没表单就再渲染一次；渲染出来之后还要再观察 1.2 秒，
   * 确认没有被 role.js 的收尾渲染冲掉，才放手。 */
  var newSeenAt = 0;
  function tryNewLead() {
    var mode = params.get("new") === "1" ? "lead"
             : params.get("newOpp") === "1" ? "opp" : null;
    if (!mode) return true;
    if (typeof window.showFormView !== "function") return false;
    /* 空白新单走 classic 布局（.cf-card），不走 SOP 卡片管线（.v3-sec）——两种都得认 */
    var has = !!document.querySelector(".v3-sec, .cf-card");
    if (has) {
      reveal();
      if (!newSeenAt) { newSeenAt = Date.now(); return false; }
      return Date.now() - newSeenAt > 1200;
    }
    newSeenAt = 0;
    window.showFormView(mode);
    return false;
  }

  function boot() {
    /* 深链兜底：1.8 秒还没把目标页面渲染出来，也先把页面放出来——宁可闪一下，
       不能白屏等着。正常路径会在表单出现的那一刻就提前揭开。 */
    if (todoId || projId || view === "projects"
        || params.get("new") === "1" || params.get("newOpp") === "1") {
      setTimeout(reveal, 1800);
    }
    /* 从应用首页进来的一切页面都套 BOT 骨架：应用永远跑在宿主框里。
       裸 /role/{role}（没有 entry=home）保持原型原貌，便于单独看设计稿 */
    mountHost();
    mountBack();
    /* ?chat=1：给演示 / 深链用——落地即开对话栏，省一次点击 */
    if (params.get("chat") === "1" && document.body.classList.contains("sf-focus")) setChat(true);
    if (view === "projects") {
      var tv = Date.now();
      var vt = setInterval(function () {
        if (tryView() || Date.now() - tv > 15000) clearInterval(vt);
      }, 50);
    }
    if (projId) {
      /* role.js 与本脚本同在页尾，执行顺序不保证：直接调可能拿到 undefined，所以轮询 */
      var pv = Date.now();
      var pt = setInterval(function () {
        if (tryProject() || Date.now() - pv > 15000) {
          clearInterval(pt);
          if (Date.now() - pv > 15000 && typeof window.toast === "function") {
            window.toast("ℹ️", "项目详情没能打开：这条项目可能已归档或不在你的可见范围");
          }
        }
      }, 50);
      return;                       /* 直开详情时不再走待办深链 */
    }
    if (params.get("new") === "1" || params.get("newOpp") === "1") {
      var n0 = Date.now();
      var ntm = setInterval(function () {
        if (tryNewLead() || Date.now() - n0 > 15000) clearInterval(ntm);
      }, 60);
      return;
    }
    if (!todoId) return;
    /* 待办卡是 role.js 拉完 /api/todos 后异步渲染的：轮询最多 15 秒 */
    var t0 = Date.now();
    /* 50ms：接口本身 4ms 就回来了，卡在轮询间隔上纯属白等（原来 250ms 等于白扔 200ms） */
    var timer = setInterval(function () {
      if (tryOpen() || Date.now() - t0 > 15000) {
        clearInterval(timer);
        if (!opened && typeof window.toast === "function") {
          window.toast("ℹ️", "这条待办当前不在你的队列里（可能已被处理或转派）");
        }
      }
    }, 50);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
