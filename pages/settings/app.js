/**
 * 图片溯源 — WebUI 配置页脚本
 *
 * HTML 卡片              →  JS 对应章节
 * ─────────────────────────────────────────────
 * 交互设置                →  卡片1
 * 代理设置                →  卡片2
 * 启用的群                →  卡片3
 * 保存按钮                →  保存
 */

(function () {
  "use strict";

  const bridge = window.AstrBotPluginPage;

  // ═══════════════════════════════════════════════════════════════
  // 1. 工具函数
  // ═══════════════════════════════════════════════════════════════

  const $  = function (sel) { return document.querySelector(sel); };
  const $$ = function (sel) { return document.querySelectorAll(sel); };

  // ═══════════════════════════════════════════════════════════════
  // 2. 全局状态
  // ═══════════════════════════════════════════════════════════════

  const state = {
    config:    {},
    groups:    [],
    groupMode: "all",
  };

  // ═══════════════════════════════════════════════════════════════
  // 3. DOM 引用
  // ═══════════════════════════════════════════════════════════════

  const dom = {
    loading:  $("#loading"),
    error:    $("#error"),
    mainForm: $("#mainForm"),

    // 卡片1：交互设置
    enableCommandParse: $("#enableCommandParse"),
    enableReplyParse:   $("#enableReplyParse"),

    // 卡片2：代理设置
    proxyAddress: $("#proxyAddress"),

    // 卡片3：启用的群
    groupMode:          $("#groupMode"),
    groupList:          $("#groupList"),
    groupListContainer: $("#groupListContainer"),
    collapseBtn:        $("#collapseBtn"),
    refreshBtn:         $("#refreshBtn"),

    // 保存
    saveBtn:    $("#saveBtn"),
    saveStatus: $("#saveStatus"),
  };

  // ═══════════════════════════════════════════════════════════════
  // 4. 页面初始化 & 数据加载
  // ═══════════════════════════════════════════════════════════════

  async function init() {
    try {
      await bridge.ready();
      dom.loading.textContent = "正在加载配置...";
      await loadConfig();
      await loadGroups();
      applyGroupMode();
      dom.loading.style.display = "none";
      dom.mainForm.style.display = "block";
      renderAll();
      bindAllEvents();
    } catch (err) {
      console.error("[ImageTracer Page] 初始化失败:", err);
      dom.loading.style.display = "none";
      showError("页面初始化失败: " + (err.message || "未知错误"));
    }
  }

  function showError(msg) {
    dom.error.style.display = "block";
    dom.error.textContent = "⚠ " + msg;
  }

  function hideError() {
    dom.error.style.display = "none";
  }

  async function loadConfig() {
    try {
      const resp = await bridge.apiGet("config", {});
      if (!resp || !resp.ok) return;
      state.config = resp.config || {};

      // 卡片1：交互设置
      dom.enableCommandParse.checked = state.config.enable_command_parse !== false;
      dom.enableReplyParse.checked   = state.config.enable_reply_parse !== false;

      // 卡片2：代理设置
      dom.proxyAddress.value = state.config.proxy_address || "http://127.0.0.1:7897";

      // 卡片3：启用的群
      dom.groupMode.value = state.config.group_mode || "all";
      state.groupMode     = state.config.group_mode || "all";
    } catch (err) {
      console.error("[ImageTracer Page] 加载配置失败:", err);
    }
  }

  async function loadGroups() {
    try {
      const resp = await bridge.apiGet("groups", {});
      if (resp && resp.ok) {
        state.groups    = resp.groups || [];
        state.groupMode = resp.group_mode || state.groupMode;
        dom.groupMode.value = state.groupMode;
      } else {
        showError("获取群列表失败: " + ((resp && resp.error) || "未知错误"));
      }
    } catch (err) {
      console.error("[ImageTracer Page] 加载群列表失败:", err);
      showError("获取群列表失败，请确认 NapCat 已连接。");
    }
  }

  // ═══════════════════════════════════════════════════════════════
  // 5. 群列表渲染
  // ═══════════════════════════════════════════════════════════════

  function renderGroupList() {
    const body = dom.groupList;
    body.innerHTML = "";

    if (state.groups.length === 0) {
      body.innerHTML = '<div class="group-empty">暂无群数据，请点击"刷新列表"获取</div>';
      return;
    }

    state.groups.forEach(function (g, idx) {
      const row = document.createElement("div");
      row.className = "group-row";

      // 序号
      const idxSpan = document.createElement("span");
      idxSpan.className = "row-index";
      idxSpan.textContent = idx + 1;
      row.appendChild(idxSpan);

      // 群信息
      const info   = document.createElement("div");
      info.className = "row-info";
      const nameEl = document.createElement("div");
      nameEl.className = "group-name";
      nameEl.textContent = g.group_name || g.group_id;
      nameEl.title = g.group_name || g.group_id;
      info.appendChild(nameEl);

      const meta = document.createElement("div");
      meta.className = "group-meta";
      meta.innerHTML =
        "<span>ID: " + g.group_id + "</span>" +
        "<span>成员: " + (g.member_count || 0) + "/" + (g.max_member_count || 0) + "</span>";
      info.appendChild(meta);
      row.appendChild(info);

      // 启用勾选框
      const toggleWrap = document.createElement("span");
      toggleWrap.className = "row-toggle";
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.className = "checkbox-custom";
      cb.checked = g.enabled;
      cb.addEventListener("change", function () {
        onGroupToggle(g.group_id, cb.checked);
      });
      toggleWrap.appendChild(cb);
      row.appendChild(toggleWrap);

      body.appendChild(row);
    });
  }

  function onGroupToggle(groupId, checked) {
    const group = state.groups.find(function (g) { return g.group_id === groupId; });
    if (group) group.enabled = checked;

    if (state.groupMode === "all" || state.groupMode === "none") {
      state.groupMode = "partial";
      dom.groupMode.value = "partial";
    }
  }

  function applyGroupMode() {
    if (state.groupMode === "all") {
      state.groups.forEach(function (g) { g.enabled = true; });
    } else if (state.groupMode === "none") {
      state.groups.forEach(function (g) { g.enabled = false; });
    }
  }

  function onGroupModeChange() {
    const newMode = dom.groupMode.value;
    state.groupMode = newMode;
    applyGroupMode();
    renderGroupList();
  }

  // ═══════════════════════════════════════════════════════════════
  // 6. 保存
  // ═══════════════════════════════════════════════════════════════

  async function onSave() {
    dom.saveBtn.disabled = true;
    dom.saveBtn.textContent = "保存中...";
    dom.saveStatus.textContent = "";
    dom.saveStatus.className = "save-status";
    hideError();

    const payload = {
      // 卡片1：交互设置
      enable_command_parse: dom.enableCommandParse.checked,
      enable_reply_parse:   dom.enableReplyParse.checked,

      // 卡片2：代理设置
      proxy_address: dom.proxyAddress.value.trim() || "http://127.0.0.1:7897",

      // 卡片3：启用的群
      group_mode:    state.groupMode,
      group_configs: {},
    };

    state.groups.forEach(function (g, i) {
      payload.group_configs[g.group_id] = { enabled: g.enabled, index: i };
    });

    try {
      const resp = await bridge.apiPost("config", payload);
      if (resp && resp.ok) {
        dom.saveStatus.textContent = "✓ 配置已保存";
        dom.saveStatus.className = "save-status success";
        setTimeout(function () {
          dom.saveStatus.textContent = "";
          dom.saveStatus.className = "save-status";
        }, 3000);
      } else {
        throw new Error((resp && resp.error) || "保存失败");
      }
    } catch (err) {
      console.error("[ImageTracer Page] 保存失败:", err);
      dom.saveStatus.textContent = "✗ " + (err.message || "保存失败");
      dom.saveStatus.className = "save-status error";
    } finally {
      dom.saveBtn.disabled = false;
      dom.saveBtn.innerHTML =
        '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/></svg>保存配置';
    }
  }

  // ═══════════════════════════════════════════════════════════════
  // 7. 事件绑定
  // ═══════════════════════════════════════════════════════════════

  function bindAllEvents() {
    // 折叠/展开
    dom.collapseBtn.addEventListener("click", function () {
      dom.groupListContainer.classList.toggle("collapsed");
      dom.collapseBtn.classList.toggle("collapsed");
    });

    // 全局模式切换
    dom.groupMode.addEventListener("change", onGroupModeChange);

    // 刷新群列表
    dom.refreshBtn.addEventListener("click", async function () {
      dom.refreshBtn.disabled = true;
      dom.refreshBtn.textContent = "刷新中...";
      hideError();
      try {
        await loadGroups();
        renderGroupList();
      } catch (e) {
        showError("刷新失败: " + (e.message || ""));
      } finally {
        dom.refreshBtn.disabled = false;
        dom.refreshBtn.innerHTML =
          '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg>刷新列表';
      }
    });

    // 保存
    dom.saveBtn.addEventListener("click", onSave);
    document.addEventListener("keydown", function (e) {
      if ((e.ctrlKey || e.metaKey) && e.key === "s") {
        e.preventDefault();
        onSave();
      }
    });
  }

  // ═══════════════════════════════════════════════════════════════
  // 汇总
  // ═══════════════════════════════════════════════════════════════

  function renderAll() {
    renderGroupList();
  }

  // ═══════════════════════════════════════════════════════════════
  // 启动
  // ═══════════════════════════════════════════════════════════════

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }

})();
