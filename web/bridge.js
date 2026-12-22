/* SunFlow 原型 ↔ LangGraph 后端桥接层
 *
 * 原则：不改原型任何视觉与交互，只做三件事——
 * 1. 页面加载时创建后端 LangGraph 会话（MemorySaver + thread），并在 Agent 面板播报连接状态
 * 2. 包装 v3Confirm：某表单节点全部分区办结后，把该节点「确认办结」真实提交给后端
 *    （POST /api/{sid}/confirm → Command(resume) 恢复图执行），结果以 Agent 消息播报
 * 3. 后端等待节点与本表单不一致时（原型剧本跨 4 家演示客户、后端旅程是华威科技一条线），
 *    只播报、不推进，保证图状态不被打乱
 */
(function () {
  "use strict";

  const S = { sid: null, snap: null, done: false };
  window.SUNFLOW_BRIDGE = S;
  S._sync = (kind) => syncBackend(kind);   /* 调试/探针用：强制同步某节点 */

  /* 原型表单 kind → 后端子任务 key（表单对应阶段的「本角色任务」） */
  const KIND2NODE = {
    lead: "lead",           /* 录入线索（市场人员/ISM） */
    convert: "convert",     /* 线索转商机（ISM · 锁定 SOP） */
    intake: "ic.submit",    /* 初步沟通 · 完成初步沟通（ISM）；销管审核在销管页面办理 */
    quote: "quote.generate",/* 测算与报价 · 生成报价单（IQ）；签署在报价员页面办理 */
    survey: "survey.result",/* 踏勘和尽调 · 维护踏勘结果（SST）；尽调收资在 ISM 页面办理 */
    assess: "assess.solution", /* 综合评估 · 解决方案输出（SOL）；后续任务由各角色页面接力 */
  };

  async function jget(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error("HTTP " + r.status);
    return r.json();
  }
  async function jpost(url, body) {
    const r = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    if (!r.ok) throw new Error("HTTP " + r.status);
    return r.json();
  }

  function say(html) {
    if (typeof addAgent === "function") {
      addAgent("sop", '<p class="agent-msg">' + html + "</p>");
    }
  }
  function sayRaw(html) {  /* 不依赖 addAgent 时的兜底（不应触发） */
    if (typeof addAgent === "function") addAgent("sop", html);
  }

  /* ---------- 连接后端 ---------- */
  async function connect() {
    try {
      S.snap = await jget("/api/current");   /* 共享旅程：所有角色页面操作同一条商机流 */
      S.sid = S.snap.session;
      const n = S.snap.node;
      say(
        "⚡ <b>LangGraph 实时引擎已连接</b>（会话 <code>" + S.sid + "</code>）<br>" +
        "后端图当前停在 <b>「" + (n ? n.label : "-") + "」</b>（负责：" + (n ? n.owner : "-") +
        "），interrupt() 等待人工确认。<br>工作区里每办结一个 SOP 表单，都会真实调用 " +
        "<code>Command(resume)</code> 推进后端流程图。"
      );
    } catch (e) {
      console.warn("[bridge] 后端未连接:", e);
      say("⚠️ 后端引擎未连接（" + e.message + "）——当前为纯前端演示模式。运行 <code>sunflow serve</code> 后刷新即可连接实时引擎。");
    }
  }

  /* ---------- 节点办结 → 推进后端 ---------- */
  async function syncBackend(kind) {
    if (!S.sid || S.done) return;
    const nodeKey = KIND2NODE[kind];
    if (!nodeKey) return;
    if (typeof SOP_FORMS === "undefined" || typeof sopUI !== "function") return;

    const conf = SOP_FORMS[kind];
    const ui = sopUI(kind);
    if (ui._synced) return;
    const nSec = conf.sections ? conf.sections.length : 1;
    const allDone = Array.from({ length: nSec }, (_, i) => i).every((i) => ui.done[i]);
    if (!allDone) return;   /* 分区未全部办结，不动后端 */
    ui._synced = 1;

    try {
      const cur = await jget("/api/" + S.sid);
      const waiting = cur.node && cur.node.node;
      if (cur.status === "done") {
        S.done = true;
        return;
      }
      if (waiting !== nodeKey) {
        say(
          "⚡ 本表单「" + conf.cardTitle + "」已在前端办结；后端引擎当前等待 <b>「" +
          (cur.node ? cur.node.label : "-") + "」</b>（" + (cur.node ? cur.node.owner : "-") +
          "），与本表单对应的子任务不一致——<b>未推进后端</b>，请到该角色页面办理。"
        );
        return;
      }
      const r = await jpost("/api/" + S.sid + "/confirm", { edits: {}, task: nodeKey });
      S.snap = r;
      if (typeof window.SUNFLOW_ROLE_REFRESH === "function") window.SUNFLOW_ROLE_REFRESH();
      if (r.status === "done") {
        S.done = true;
        const s = r.stats, v = s.verdicts;
        say(
          "🏁 <b>后端 LangGraph 流程已办结</b> · 商机「" + r.opportunity.name + "」归档成单<br>" +
          "字段共 " + s.total + " 项 · 静默 " + s.modes.silent + " / 建议 " + s.modes.suggest +
          " / 计算 " + s.modes.calc + " / 手动 " + s.modes.manual +
          " · 溯源：real " + v.real + " / infer " + v.infer + " / 无源 " + v.none +
          "<br>正式合同编号 " + (r.opportunity.contract_no || "-")
        );
      } else {
        say(
          "⚡ <b>后端图已推进</b>：「" + (cur.node ? cur.node.label : "") + "」的确认已写入流程状态（Command(resume)）<br>" +
          "⇢ 引擎当前等待 <b>「" + r.node.label + "」</b> · 负责 " + r.node.owner + "——请切换到对应角色页面办理"
        );
      }
    } catch (e) {
      console.warn("[bridge] 推进后端失败:", e);
      say("⚠️ 后端推进失败：" + e.message);
    }
  }

  /* ---------- 包装确认入口 ---------- */
  function wrap() {
    if (typeof v3Confirm !== "function") return false;
    const orig = v3Confirm;
    window.v3Confirm = function (kind, si, btn) {
      orig(kind, si, btn);
      setTimeout(() => syncBackend(kind), 60);
    };
    return true;
  }

  document.addEventListener("DOMContentLoaded", () => {
    let tries = 0;
    const t = setInterval(() => {
      if (wrap() || ++tries > 40) clearInterval(t);   /* 等原型脚本就绪，最多 4s */
    }, 100);
    connect();
  });
})();
