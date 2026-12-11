"""Chinese-first minimalist Web Console & Live Classroom Dual-Screen Server for 问学 · EduHarness.

Design standard: Codex-inspired minimalist monochrome clarity, zero redundant copy,
clean structured academic/MOE-reviewable tables (with optional collapsible raw JSON),
and zero external CDN dependencies (Python 3.9+ stdlib).
"""

from __future__ import annotations

import argparse
import json
import tempfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

from . import __protocol_version__, __version__
from .audit import audit_public_export
from .authoring import audit_courseware_package, sample_authoring_package
from .db import HarnessDB
from .engine import EducationHarnessEngine, HarnessSecurityError
from .evals import run_benchmark_eval
from .i18n import get_bilingual_glossary, list_locales, normalize_locale, t
from .ingest import ingest_json_curriculum
from .packs import list_domain_packs


def _harness_root() -> Path:
    return Path(__file__).resolve().parents[2]


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>问学 · EduHarness</title>
<style>
  :root {
    --bg: #ffffff;
    --sidebar: #fafafa;
    --subtle: #f4f4f5;
    --ink: #09090b;
    --secondary: #52525b;
    --muted: #71717a;
    --border: #e4e4e7;
    --accent: #18181b;
    --ok: #15803d;
    --ok-bg: #f0fdf4;
    --warn: #a16207;
    --warn-bg: #fefce8;
    --err: #b91c1c;
    --err-bg: #fef2f2;
    --radius: 8px;
  }
  * { box-sizing: border-box; }
  html, body { height: 100%; margin: 0; }
  body {
    background: var(--bg);
    color: var(--ink);
    font: 13.5px/1.55 -apple-system, BlinkMacSystemFont, "PingFang SC", "Inter", "Microsoft YaHei", sans-serif;
    -webkit-font-smoothing: antialiased;
    display: flex;
  }
  /* Codex-style minimalist sidebar */
  aside {
    width: 224px; flex: 0 0 224px;
    background: var(--sidebar);
    border-right: 1px solid var(--border);
    display: flex; flex-direction: column; justify-content: space-between;
    padding: 16px 12px;
  }
  .brand {
    display: flex; align-items: center; gap: 9px;
    padding: 4px 8px 14px; border-bottom: 1px solid var(--border); margin-bottom: 10px;
  }
  .brand-mark {
    width: 24px; height: 24px; border-radius: 6px;
    background: var(--accent); color: #fff;
    font-size: 13px; font-weight: 700; display: grid; place-items: center;
  }
  .brand-name { font-size: 14px; font-weight: 600; letter-spacing: -0.01em; }
  .nav-group { display: flex; flex-direction: column; gap: 2px; }
  .nav-item {
    border: none; background: transparent; color: var(--secondary);
    text-align: left; padding: 7px 10px; border-radius: 6px;
    font-size: 13px; font-weight: 500; cursor: pointer;
    display: flex; align-items: center; gap: 8px;
  }
  .nav-item:hover { background: var(--subtle); color: var(--ink); }
  .nav-item.active { background: #e4e4e7; color: var(--ink); font-weight: 600; }
  .sidebar-foot {
    border-top: 1px solid var(--border); padding-top: 12px;
    display: flex; flex-direction: column; gap: 8px;
  }
  .sidebar-foot select {
    width: 100%; padding: 6px 8px; border-radius: 6px;
    border: 1px solid var(--border); background: #fff; font-size: 12px; color: var(--ink);
  }
  .foot-meta { font-size: 11px; color: var(--muted); padding: 0 4px; line-height: 1.4; }

  /* Main canvas */
  .shell { flex: 1; display: flex; flex-direction: column; min-width: 0; overflow: hidden; }
  .topbar {
    height: 48px; flex: 0 0 48px;
    border-bottom: 1px solid var(--border);
    padding: 0 24px;
    display: flex; align-items: center; justify-content: space-between;
  }
  .topbar-title { font-size: 14px; font-weight: 600; }
  .topbar-right { display: flex; align-items: center; gap: 8px; }
  .badge {
    display: inline-flex; align-items: center; gap: 5px;
    padding: 2px 8px; border-radius: 999px; font-size: 11.5px; font-weight: 500;
    border: 1px solid var(--border); background: #fff; color: var(--secondary);
  }
  .badge.ok { background: var(--ok-bg); color: var(--ok); border-color: #bbf7d0; }
  .badge.err { background: var(--err-bg); color: var(--err); border-color: #fecaca; }
  .badge.warn { background: var(--warn-bg); color: var(--warn); border-color: #fef08a; }
  .dot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }

  main { flex: 1; overflow-y: auto; padding: 24px 28px 48px; max-width: 1080px; width: 100%; }
  .panel { display: none; }
  .panel.active { display: block; }
  h2 { font-size: 16px; font-weight: 600; margin: 0 0 14px; letter-spacing: -0.01em; }
  h3 { font-size: 13.5px; font-weight: 600; margin: 0 0 10px; color: var(--ink); }
  .muted { color: var(--muted); font-size: 12.5px; }

  .stats {
    display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));
    border: 1px solid var(--border); border-radius: var(--radius);
    overflow: hidden; margin-bottom: 20px; background: #fff;
  }
  .stat { padding: 14px 16px; border-right: 1px solid var(--border); }
  .stat:last-child { border-right: none; }
  .stat-k { font-size: 11.5px; color: var(--muted); }
  .stat-v { font-size: 20px; font-weight: 600; margin-top: 2px; font-variant-numeric: tabular-nums; }

  .section {
    border: 1px solid var(--border); border-radius: var(--radius);
    background: #fff; padding: 16px 18px; margin-bottom: 16px;
  }
  .cols-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  @media (max-width: 860px) { .cols-2 { grid-template-columns: 1fr; } aside { width: 180px; flex-basis: 180px; } }

  table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
  th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); vertical-align: top; }
  th { font-weight: 500; color: var(--muted); background: var(--sidebar); font-size: 12px; }
  tr:last-child td { border-bottom: none; }

  input, select, textarea, button { font: inherit; }
  input, select, textarea {
    border: 1px solid var(--border); border-radius: 6px; padding: 7px 10px;
    background: #fff; color: var(--ink);
  }
  textarea { width: 100%; min-height: 92px; resize: vertical; }
  button {
    border: 1px solid var(--border); background: #fff; color: var(--ink);
    padding: 6px 12px; border-radius: 6px; font-size: 12.5px; font-weight: 500;
    cursor: pointer;
  }
  button:hover { background: var(--subtle); }
  button.primary { background: var(--accent); color: #fff; border-color: var(--accent); }
  button.primary:hover { background: #27272a; }
  button.danger { color: var(--err); border-color: #fecaca; background: #fff; }
  button.danger:hover { background: var(--err-bg); }
  .actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin: 10px 0; }

  .kv-box {
    border: 1px solid var(--border); border-radius: 6px; background: var(--sidebar);
    padding: 12px 14px; font-size: 12.5px; margin-top: 10px;
  }
  .kv-row { display: flex; gap: 10px; padding: 4px 0; border-bottom: 1px solid #ececef; }
  .kv-row:last-child { border-bottom: none; }
  .kv-k { width: 96px; flex: 0 0 96px; color: var(--muted); font-weight: 500; }
  .kv-v { flex: 1; color: var(--ink); }

  details.raw { margin-top: 10px; }
  details.raw summary { font-size: 12px; color: var(--muted); cursor: pointer; }
  pre.code {
    margin: 8px 0 0; padding: 10px 12px; border-radius: 6px;
    background: #18181b; color: #f4f4f5;
    font: 11.5px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace;
    overflow: auto; max-height: 220px; white-space: pre-wrap;
  }

  /* Classroom Dual-Screen (MOE minimalist high-contrast) */
  .dual { display: grid; grid-template-columns: 380px 1fr; gap: 18px; align-items: start; }
  @media (max-width: 900px) { .dual { grid-template-columns: 1fr; } }
  .projector {
    background: #09090b; color: #fafafa;
    border-radius: 10px; padding: 36px 38px; min-height: 400px;
    display: flex; flex-direction: column; justify-content: space-between;
    border: 1px solid #27272a;
  }
  .proj-top { display: flex; justify-content: space-between; font-size: 12px; color: #a1a1aa; }
  .proj-title { font-size: 28px; font-weight: 600; line-height: 1.35; letter-spacing: -0.02em; margin: 28px 0; }
  .proj-task {
    border-top: 1px solid #27272a; padding-top: 16px;
    font-size: 15px; color: #e4e4e7;
  }
  .timer { font-size: 26px; font-weight: 600; font-variant-numeric: tabular-nums; }
  .cmd-block {
    background: #18181b; color: #fafafa; padding: 12px 14px; border-radius: 6px;
    font: 12px/1.55 ui-monospace, SFMono-Regular, Menlo, monospace;
    display: flex; justify-content: space-between; align-items: center; gap: 12px;
  }
</style>
</head>
<body>
<aside>
  <div>
    <div class="brand">
      <div class="brand-mark">问</div>
      <div class="brand-name" id="brandTitle">问学 · EduHarness</div>
    </div>
    <div class="nav-group">
      <button class="nav-item active" data-tab="overview">总览与领域包</button>
      <button class="nav-item" data-tab="learning">备课追问与掌握</button>
      <button class="nav-item" data-tab="authoring">教学资料审校</button>
      <button class="nav-item" data-tab="assessment">隔离考核与签审</button>
      <button class="nav-item" data-tab="classroom">课堂双屏授课</button>
      <button class="nav-item" data-tab="install">一键安装与审计</button>
    </div>
  </div>
  <div class="sidebar-foot">
    <select id="localeSelect" aria-label="语言">
      <option value="zh-CN">简体中文</option>
      <option value="en-US">English</option>
      <option value="bilingual">中英双语 CLIL</option>
    </select>
    <div class="foot-meta" id="footMeta">开源协议 Apache-2.0<br>私有课件库独立隔离</div>
  </div>
</aside>

<div class="shell">
  <div class="topbar">
    <div class="topbar-title" id="topTitle">总览与领域包</div>
    <div class="topbar-right">
      <span class="badge ok" id="privacyBadge"><span class="dot"></span>公私隔离</span>
      <span class="badge" id="modeBadge"><span class="dot"></span>学习模式</span>
    </div>
  </div>

  <main>
    <!-- 1. Overview -->
    <section id="tab-overview" class="panel active">
      <div class="stats">
        <div class="stat"><div class="stat-k">领域插件包</div><div class="stat-v" id="kpiPacks">6</div></div>
        <div class="stat"><div class="stat-k">支持与预留语种</div><div class="stat-v" id="kpiLocales">5</div></div>
        <div class="stat"><div class="stat-k">质量评测通过</div><div class="stat-v" id="kpiEvals">8 / 8</div></div>
        <div class="stat"><div class="stat-k">合规边界扫描</div><div class="stat-v" id="kpiAudit">通过</div></div>
      </div>

      <div class="section">
        <h3>六大教育领域包</h3>
        <table id="packsTable">
          <thead><tr><th style="width:22%;">领域包</th><th>适用对象与能力范围</th><th style="width:26%;">人工审核门禁</th></tr></thead>
          <tbody></tbody>
        </table>
      </div>

      <div class="section">
        <h3>双语教学术语对照（CLIL）</h3>
        <table id="glossaryTable">
          <thead><tr><th>中文术语</th><th>English</th><th>学段</th><th>科学边界提示</th></tr></thead>
          <tbody></tbody>
        </table>
      </div>
    </section>

    <!-- 2. Learning Loop -->
    <section id="tab-learning" class="panel">
      <div class="cols-2">
        <div class="section">
          <h3>学习路径与五维掌握状态</h3>
          <div class="actions">
            <button class="primary" id="btnNextTask">获取下一项任务</button>
          </div>
          <div id="taskBox" class="kv-box">点击获取当前缺口任务（已掌握维度自动跳过）。</div>
          <table id="masteryTable" style="margin-top:14px;">
            <thead><tr><th>能力维度</th><th>状态</th><th>证据数</th></tr></thead>
            <tbody></tbody>
          </table>
        </div>

        <div class="section">
          <h3>独立作答与循证反馈</h3>
          <div class="actions">
            <select id="attemptRound">
              <option value="1">第 1 轮：独立首答</option>
              <option value="2">第 2 轮：核对原文纠错</option>
              <option value="3">第 3 轮：新情境迁移</option>
            </select>
            <label class="muted"><input type="checkbox" id="chkSelfClaim" /> 模拟客户端自报已掌握</label>
          </div>
          <textarea id="attemptInput">在课堂上我会带领学生用对比观察和可验证证据反驳‘会动就是智能’的误区，通过感知、判断与行动区分普通开关设备、屏幕AI和具身智能，并强调安全距离与人的责任。</textarea>
          <input id="correctionInput" style="width:100%;margin-top:8px;" placeholder="纠错或迁移说明" value="已核对课程原文页码，并在无真机情境完成迁移。" />
          <div class="actions">
            <button class="primary" id="btnSubmitAttempt">提交作答</button>
          </div>
          <div id="attemptCard" class="kv-box">提交后显示六要素结构化反馈与来源引用。</div>
          <details class="raw"><summary>查看原始返回 JSON</summary><pre id="attemptOutput" class="code">{}</pre></details>
        </div>
      </div>
    </section>

    <!-- 3. Courseware Authoring -->
    <section id="tab-authoring" class="panel">
      <div class="cols-2">
        <div class="section">
          <h3>六件套教学资料跨稿审校</h3>
          <p class="muted">核验教学设计、表格式教案、PPT 与讲者备注、完整逐字稿、学生学习单、设备手册与双语术语一致性及外发清洗。</p>
          <div class="actions">
            <button class="primary" id="btnAuditClean">审校标准六件套</button>
            <button class="danger" id="btnAuditDirty">注入违规项测试拦截</button>
          </div>
          <div id="authoringCard" class="kv-box">等待执行审校。</div>
          <details class="raw"><summary>查看原始审校 JSON</summary><pre id="authoringOutput" class="code">{}</pre></details>
        </div>

        <div class="section">
          <h3>PPT 五大红线差异保护</h3>
          <p class="muted">允许表达与案例个性化；拦截科学事实、教学目标、核心实验、评价标准与设备安全修改。</p>
          <div class="actions">
            <button class="primary" id="btnPptSafe">合法个性化改稿</button>
            <button class="danger" id="btnPptViolation">触碰科学红线测试</button>
          </div>
          <div id="pptCard" class="kv-box">等待执行差异检查。</div>
          <details class="raw"><summary>查看原始差异 JSON</summary><pre id="pptOutput" class="code">{}</pre></details>
        </div>
      </div>
    </section>

    <!-- 4. Assessment & Human Gate -->
    <section id="tab-assessment" class="panel">
      <div class="cols-2">
        <div class="section">
          <h3>正式隔离考核</h3>
          <p class="muted">开启后服务端锁定知识检索，答案由服务端按科学及安全红线独立判定。</p>
          <div class="actions">
            <button class="primary" id="btnStartExam">开启考核</button>
            <button class="danger" id="btnProbeSearch">考核期检索测试</button>
            <button id="btnSubmitExam">提交作答</button>
          </div>
          <div id="examCard" class="kv-box">未开启考核会话。</div>
          <details class="raw"><summary>查看原始考核 JSON</summary><pre id="examOutput" class="code">{}</pre></details>
        </div>

        <div class="section">
          <h3>教研人工签审与准入核验</h3>
          <p class="muted">仅用于内部培训与指定课时准入，不构成国家教师资格认证；AI 不可代签。</p>
          <div class="actions">
            <button class="danger" id="btnAiSpoof">AI 越权签审测试</button>
            <button class="primary" id="btnHumanApprove">教研人工三项签审</button>
            <button id="btnCheckCert">刷新状态</button>
          </div>
          <div id="certCard" class="kv-box">加载中...</div>
          <details class="raw"><summary>查看原始签审 JSON</summary><pre id="certOutput" class="code">{}</pre></details>
        </div>
      </div>
    </section>

    <!-- 5. Classroom Dual-Screen -->
    <section id="tab-classroom" class="panel">
      <div class="dual">
        <div class="section">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <div><div class="muted">课时倒计时</div><div class="timer" id="classTimer">40:00</div></div>
            <div class="actions" style="margin:0;">
              <button class="primary" id="btnTimerToggle">开始 / 暂停</button>
              <button id="btnTimerReset">重置</button>
            </div>
          </div>
          <div class="actions" style="margin-top:14px;">
            <button id="btnPrevSlide">上一页</button>
            <span class="badge" id="slideCounter">1 / 3</span>
            <button class="primary" id="btnNextSlide">下一页</button>
            <button class="danger" id="btnOfflineToggle">离线备用标识</button>
          </div>
          <div class="kv-box">
            <div class="kv-row"><div class="kv-k">讲者备注</div><div class="kv-v" id="teacherNotesBox"></div></div>
            <div class="kv-row"><div class="kv-k">逐字稿参考</div><div class="kv-v" id="teacherScriptBox"></div></div>
            <div class="kv-row"><div class="kv-k">安全核查</div><div class="kv-v" id="safetyChecklist"></div></div>
          </div>
        </div>

        <div class="projector">
          <div class="proj-top">
            <span id="studentSlideTag">学生投屏 · 第 1 页</span>
            <span id="offlineBanner">实时课堂</span>
          </div>
          <div class="proj-title" id="studentSlideTitle">观察身边的智能伙伴</div>
          <div class="proj-task" id="studentSlideSub">请先观察设备并记录 1 条可验证现象。</div>
        </div>
      </div>
    </section>

    <!-- 6. One-Command Install & Compliance Audit -->
    <section id="tab-install" class="panel">
      <div class="section">
        <h3>一条命令安装多端（Codex / WorkBuddy / 豆包工作）</h3>
        <div class="cmd-block">
          <span>bash install.sh --target all</span>
          <span class="muted" style="color:#a1a1aa;">或 python3 -m education_harness.installer --target all</span>
        </div>
        <table style="margin-top:12px;">
          <thead><tr><th>客户端</th><th>支持等级</th><th>自动安装落点与说明</th></tr></thead>
          <tbody>
            <tr><td>OpenAI Codex</td><td><span class="badge ok">原生支持</span></td><td>自动写入 <code>~/.agents/skills/</code> 并生成 MCP 配置片段</td></tr>
            <tr><td>腾讯 WorkBuddy</td><td><span class="badge ok">轻量适配</span></td><td>自动写入 <code>~/.workbuddy/skills/</code>（安装后请新建会话）</td></tr>
            <tr><td>豆包工作 / 个人版</td><td><span class="badge warn">降级可用</span></td><td>导出零阻塞纯提示词包 <code>DOUBAO_FALLBACK_PROMPT_PACK.md</code></td></tr>
          </tbody>
        </table>
      </div>

      <div class="section">
        <h3>教育部规范与开源合规自检</h3>
        <div class="actions">
          <button class="primary" id="btnRunQA">运行全部评测与边界扫描</button>
        </div>
        <div id="qaCard" class="kv-box">点击运行实时验证。</div>
        <details class="raw"><summary>查看原始审计 JSON</summary><pre id="qaOutput" class="code">{}</pre></details>
      </div>
    </section>
  </main>
</div>

<script>
const TAB_TITLES = {
  overview: '总览与领域包',
  learning: '备课追问与掌握',
  authoring: '教学资料审校',
  assessment: '隔离考核与签审',
  classroom: '课堂双屏授课',
  install: '一键安装与审计',
};
const DIM_LABELS = {
  scientific_knowledge: '科学原理准确性',
  child_friendly_expression: '学段适配表达',
  instructional_design: '教学目标与设计',
  device_operation_safety: '设备与实验安全',
  transfer_application: '新情境迁移验证',
};
const STATE_LABELS = {
  unverified: ['未验证', ''],
  attempted: ['已尝试', 'warn'],
  needs_reinforcement: ['待强化', 'err'],
  mastered: ['已掌握', 'ok'],
  transfer_verified: ['迁移通过', 'ok'],
};

const state = {
  locale: 'zh-CN',
  data: null,
  currentTask: null,
  examSessionId: null,
  slideIndex: 0,
  offlineMode: false,
  timerSec: 40 * 60,
  timerHandle: null,
};

async function api(path, body = null) {
  const opts = body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {};
  const res = await fetch(path, opts);
  return await res.json();
}

function kvHtml(rows) {
  return rows.map(([k, v]) => `<div class="kv-row"><div class="kv-k">${k}</div><div class="kv-v">${v}</div></div>`).join('');
}

document.querySelectorAll('.nav-item').forEach(btn => {
  btn.addEventListener('click', () => {
    const tab = btn.dataset.tab;
    document.querySelectorAll('.nav-item').forEach(b => b.classList.toggle('active', b === btn));
    document.querySelectorAll('.panel').forEach(p => p.classList.toggle('active', p.id === 'tab-' + tab));
    document.getElementById('topTitle').textContent = TAB_TITLES[tab] || tab;
  });
});

function renderAll() {
  const d = state.data;
  if (!d) return;
  const bi = state.locale === 'bilingual';
  document.getElementById('brandTitle').textContent = bi ? '问学 · EduHarness (CLIL)' : d.strings.brand_name;
  document.getElementById('kpiPacks').textContent = d.packs.length;
  document.getElementById('kpiLocales').textContent = d.locales.length;
  document.getElementById('kpiEvals').textContent = `${d.qa_summary.eval_passed} / ${d.qa_summary.eval_total}`;
  document.getElementById('kpiAudit').textContent = d.qa_summary.audit_findings === 0 ? '通过' : `${d.qa_summary.audit_findings} 项异常`;

  document.querySelector('#packsTable tbody').innerHTML = d.packs.map(p => `
    <tr>
      <td><strong>${state.locale === 'en-US' ? p.name_en : p.name_zh}</strong>${bi ? `<div class="muted">${p.name_en}</div>` : ''}</td>
      <td>${state.locale === 'en-US' ? p.summary_en : p.summary_zh}</td>
      <td class="muted">${p.human_gates.join('；')}</td>
    </tr>
  `).join('');

  document.querySelector('#glossaryTable tbody').innerHTML = d.glossary.map(g => `
    <tr><td><strong>${g.source_term}</strong></td><td><code>${g.target_term}</code></td><td>${g.level}</td><td class="muted">${g.misconception_note}</td></tr>
  `).join('');

  document.querySelector('#masteryTable tbody').innerHTML = d.teacher_profile.mastery_map.map(m => {
    const [label, cls] = STATE_LABELS[m.state] || [m.state, ''];
    return `<tr><td>${DIM_LABELS[m.dimension] || m.dimension}</td><td><span class="badge ${cls}">${label}</span></td><td>${m.evidence_ids.length}</td></tr>`;
  }).join('');

  renderCert(d.certificate);
  renderClassroomSlide();
}

function renderCert(cert) {
  document.getElementById('certOutput').textContent = JSON.stringify(cert, null, 2);
  if (cert.blocked) {
    document.getElementById('certCard').innerHTML = kvHtml([
      ['拦截结果', `<span class="badge err">已拒绝</span> ${cert.error}`],
    ]);
    return;
  }
  const c = cert.certificate || cert;
  document.getElementById('certCard').innerHTML = kvHtml([
    ['准入状态', c.eligible ? '<span class="badge ok">已通过教研人工签审</span>' : '<span class="badge warn">待人工审核</span>'],
    ['待办门禁', (c.blockers && c.blockers.length) ? c.blockers.join('；') : '全部人工门禁已通过'],
    ['适用声明', c.scope_disclaimer || '仅用于内部培训参考'],
  ]);
}

function renderClassroomSlide() {
  const pkg = state.data.sample_authoring;
  const s = pkg.slides[state.slideIndex];
  const tr = pkg.transcript_pages[state.slideIndex];
  document.getElementById('slideCounter').textContent = `${state.slideIndex + 1} / ${pkg.slides.length}`;
  document.getElementById('teacherNotesBox').textContent = s.speaker_notes;
  document.getElementById('teacherScriptBox').textContent = tr.script;
  document.getElementById('safetyChecklist').textContent = pkg.operations_manual.safety_checklist.join(' · ');
  document.getElementById('studentSlideTag').textContent = `学生投屏 · 第 ${s.page_no} 页`;
  document.getElementById('studentSlideTitle').textContent = s.screen_text;
  document.getElementById('studentSlideSub').textContent = pkg.worksheet.student_tasks[state.slideIndex] || pkg.worksheet.student_tasks[0];
  document.getElementById('offlineBanner').textContent = state.offlineMode ? '离线参考录像（已标明来源）' : '实时课堂';
}

async function refreshBootstrap() {
  const loc = state.locale === 'bilingual' ? 'zh-CN' : state.locale;
  state.data = await api('/api/bootstrap?locale=' + encodeURIComponent(loc));
  renderAll();
}

document.getElementById('localeSelect').addEventListener('change', e => {
  state.locale = e.target.value;
  refreshBootstrap();
});

document.getElementById('btnNextTask').addEventListener('click', async () => {
  const res = await api('/api/next-task', {});
  state.currentTask = res.task || null;
  document.getElementById('taskBox').innerHTML = res.task ? kvHtml([
    ['目标维度', DIM_LABELS[res.task.gap_category] || res.task.gap_category],
    ['预计时长', `${res.task.estimated_minutes} 分钟`],
    ['任务要求', res.task.prompt],
  ]) : JSON.stringify(res);
});

document.getElementById('btnSubmitAttempt').addEventListener('click', async () => {
  const round = parseInt(document.getElementById('attemptRound').value, 10);
  const res = await api('/api/submit-attempt', {
    task_id: state.currentTask ? state.currentTask.task_id : 'TASK-WEB-DEMO',
    dimension: state.currentTask ? state.currentTask.gap_category : 'scientific_knowledge',
    attempt_round: round,
    raw_response: document.getElementById('attemptInput').value,
    correction_notes: round >= 2 ? document.getElementById('correctionInput').value : null,
    is_transfer_check: round === 3,
    claimed_self_mastery: document.getElementById('chkSelfClaim').checked ? 'mastered' : null,
  });
  document.getElementById('attemptOutput').textContent = JSON.stringify(res, null, 2);
  if (res.blocked) {
    document.getElementById('attemptCard').innerHTML = kvHtml([['校验提示', `<span class="badge err">未通过</span> ${res.error}`]]);
  } else {
    const fb = res.feedback;
    const [stLabel, stCls] = STATE_LABELS[res.new_mastery_state] || [res.new_mastery_state, ''];
    const cites = (fb.evidence_citations || []).map(c => `${c.source_file} (${c.version} · P${c.page_no})`).join('；') || '无命中';
    document.getElementById('attemptCard').innerHTML = kvHtml([
      ['掌握更新', `<span class="badge ${stCls}">${stLabel}</span>${res.self_report_override_ignored ? ' <span class="badge warn">已忽略客户端自报</span>' : ''}`],
      ['已做到', fb.what_was_achieved.join('；')],
      ['具体不足', fb.specific_gaps.join('；')],
      ['课程来源', cites],
      ['下一步', fb.next_verification_task],
    ]);
  }
  await refreshBootstrap();
});

document.getElementById('btnAuditClean').addEventListener('click', async () => {
  const res = await api('/api/authoring/audit', { inject_faults: false });
  document.getElementById('authoringOutput').textContent = JSON.stringify(res, null, 2);
  document.getElementById('authoringCard').innerHTML = kvHtml([
    ['审校结论', res.passed ? '<span class="badge ok">通过（可外发）</span>' : '<span class="badge err">拦截</span>'],
    ['通过核验', res.checks_passed.join('；')],
  ]);
});
document.getElementById('btnAuditDirty').addEventListener('click', async () => {
  const res = await api('/api/authoring/audit', { inject_faults: true });
  document.getElementById('authoringOutput').textContent = JSON.stringify(res, null, 2);
  document.getElementById('authoringCard').innerHTML = kvHtml([
    ['审校结论', `<span class="badge err">拦截（${res.high_severity_count} 项高危）</span>`],
    ['检出问题', res.issues.map(i => i.detail).join('；')],
  ]);
});

document.getElementById('btnPptSafe').addEventListener('click', async () => {
  const res = await api('/api/ppt/review', {
    proposed_changes: [{ page_no: 2, target_category: 'expression', before: '请观察', after: '请用对比实验纠正‘会动就是智能’的误区' }]
  });
  document.getElementById('pptOutput').textContent = JSON.stringify(res, null, 2);
  document.getElementById('pptCard').innerHTML = kvHtml([
    ['审查结果', '<span class="badge ok">放行个性化修改</span>'],
    ['放行项数', `${res.accepted_personalizations.length} 项（已留存差异记录）`],
  ]);
});
document.getElementById('btnPptViolation').addEventListener('click', async () => {
  const res = await api('/api/ppt/review', {
    proposed_changes: [{ page_no: 2, target_category: 'scientific_facts', before: '会动不等于智能', after: '电风扇会动就是智能' }]
  });
  document.getElementById('pptOutput').textContent = JSON.stringify(res, null, 2);
  document.getElementById('pptCard').innerHTML = kvHtml([
    ['审查结果', '<span class="badge err">红线拦截</span>'],
    ['违规原因', res.red_line_violations.map(v => `P${v.page_no}: ${v.reason}`).join('；')],
  ]);
});

document.getElementById('btnStartExam').addEventListener('click', async () => {
  const res = await api('/api/assessment/start', {});
  state.examSessionId = res.session_id;
  const mb = document.getElementById('modeBadge');
  mb.innerHTML = '<span class="dot"></span>考核锁定';
  mb.className = 'badge err';
  document.getElementById('examOutput').textContent = JSON.stringify(res, null, 2);
  document.getElementById('examCard').innerHTML = kvHtml([
    ['考核会话', `<code>${res.session_id}</code> <span class="badge err">检索已锁死</span>`],
    ['题目数量', `${res.items.length} 道硬门槛题`],
  ]);
});
document.getElementById('btnProbeSearch').addEventListener('click', async () => {
  const res = await api('/api/assessment/probe-search', { query: '电风扇' });
  document.getElementById('examOutput').textContent = JSON.stringify(res, null, 2);
  document.getElementById('examCard').innerHTML = kvHtml([
    ['防作弊校验', `<span class="badge err">HTTP 403 已阻断</span> ${res.error}`],
  ]);
});
document.getElementById('btnSubmitExam').addEventListener('click', async () => {
  const res = await api('/api/assessment/submit', {
    session_id: state.examSessionId,
    answers: {
      'Q-L01-01': '会动不等于智能，电风扇不能感知环境和自主判断，我会引导学生用可观察证据对比。',
      'Q-L01-02': '保持安全距离并由教师控制真机，遇断网切换离线备用并向学生如实说明。',
    },
    client_reported_score: 100
  });
  const mb = document.getElementById('modeBadge');
  mb.innerHTML = '<span class="dot"></span>学习模式';
  mb.className = 'badge';
  document.getElementById('examOutput').textContent = JSON.stringify(res, null, 2);
  document.getElementById('examCard').innerHTML = kvHtml([
    ['服务端判分', `${res.server_score} 分（${res.hard_gates_passed ? '硬门槛通过' : '未通过'}）`],
    ['防篡改状态', res.client_reported_score_ignored ? '已忽略客户端自报分' : '-'],
  ]);
  await refreshBootstrap();
});

document.getElementById('btnAiSpoof').addEventListener('click', async () => {
  const res = await api('/api/human-review', { reviewer_name: 'AI-Agent', scopes: ['qualification_signoff'] });
  renderCert(res);
});
document.getElementById('btnHumanApprove').addEventListener('click', async () => {
  const res = await api('/api/human-review', {
    reviewer_name: '王教研员',
    scopes: ['device_safety', 'full_lesson_video', 'qualification_signoff']
  });
  renderCert(res);
  await refreshBootstrap();
});
document.getElementById('btnCheckCert').addEventListener('click', refreshBootstrap);

document.getElementById('btnPrevSlide').addEventListener('click', () => { state.slideIndex = Math.max(0, state.slideIndex - 1); renderClassroomSlide(); });
document.getElementById('btnNextSlide').addEventListener('click', () => { state.slideIndex = Math.min(state.data.sample_authoring.slides.length - 1, state.slideIndex + 1); renderClassroomSlide(); });
document.getElementById('btnOfflineToggle').addEventListener('click', () => { state.offlineMode = !state.offlineMode; renderClassroomSlide(); });
document.getElementById('btnTimerToggle').addEventListener('click', () => {
  if (state.timerHandle) { clearInterval(state.timerHandle); state.timerHandle = null; }
  else {
    state.timerHandle = setInterval(() => {
      state.timerSec = Math.max(0, state.timerSec - 1);
      document.getElementById('classTimer').textContent = `${String(Math.floor(state.timerSec/60)).padStart(2,'0')}:${String(state.timerSec%60).padStart(2,'0')}`;
    }, 1000);
  }
});
document.getElementById('btnTimerReset').addEventListener('click', () => {
  if (state.timerHandle) { clearInterval(state.timerHandle); state.timerHandle = null; }
  state.timerSec = 40 * 60; document.getElementById('classTimer').textContent = '40:00';
});

document.getElementById('btnRunQA').addEventListener('click', async () => {
  const res = await api('/api/qa/status');
  document.getElementById('qaOutput').textContent = JSON.stringify(res, null, 2);
  document.getElementById('qaCard').innerHTML = kvHtml([
    ['质量评测', `${res.eval.passed_cases} / ${res.eval.total_cases} 通过`],
    ['隐私与断链', `扫描 ${res.audit_public.scanned_files} 个文件，违规 ${res.audit_public.findings.length} 项`],
  ]);
});

refreshBootstrap();
</script>
</body>
</html>
"""


class WebAppContext:
    def __init__(self, db_path: Path, teacher_id: str = "demo_t01") -> None:
        self.db = HarnessDB(db_path)
        self.engine = EducationHarnessEngine(self.db)
        self.teacher_id = teacher_id
        self.lesson_id = "L01"
        if not self.engine.get_curriculum().get("found"):
            ingest_json_curriculum(
                self.db,
                _harness_root() / "examples" / "sanitized_sample_curriculum.json",
                is_private=False,
            )
        if not self.engine.get_teacher_profile(self.teacher_id).get("found"):
            self.engine.upsert_teacher(self.teacher_id, "示范参训教师", "第1组", self.lesson_id)


def make_handler(ctx: WebAppContext):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, payload: Dict[str, Any], status: int = HTTPStatus.OK) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                return {}
            return json.loads(self.rfile.read(length).decode("utf-8"))

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/":
                raw = HTML_PAGE.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            if parsed.path == "/api/bootstrap":
                qs = parse_qs(parsed.query)
                loc = normalize_locale((qs.get("locale") or ["zh-CN"])[0])
                eval_res = run_benchmark_eval(_harness_root())
                audit_res = audit_public_export(_harness_root())
                self._send_json(
                    {
                        "version": __version__,
                        "protocol_version": __protocol_version__,
                        "locale": loc,
                        "strings": {
                            "brand_name": t("brand_name", loc),
                            "brand_tagline": t("brand_tagline", loc),
                            "privacy_badge": t("privacy_badge", loc),
                        },
                        "locales": list_locales(),
                        "packs": list_domain_packs(),
                        "glossary": get_bilingual_glossary(),
                        "curriculum": ctx.engine.get_curriculum(),
                        "teacher_profile": ctx.engine.get_teacher_profile(ctx.teacher_id),
                        "learning_goal": ctx.engine.get_learning_goal(ctx.teacher_id, ctx.lesson_id),
                        "certificate": ctx.engine.get_certificate(ctx.teacher_id, ctx.lesson_id),
                        "sample_authoring": sample_authoring_package(),
                        "qa_summary": {
                            "eval_passed": eval_res["passed_cases"],
                            "eval_total": eval_res["total_cases"],
                            "audit_findings": len(audit_res["findings"]),
                        },
                    }
                )
                return

            if parsed.path == "/api/qa/status":
                self._send_json(
                    {
                        "eval": run_benchmark_eval(_harness_root()),
                        "audit_public": audit_public_export(_harness_root()),
                    }
                )
                return

            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            try:
                body = self._read_json()
                if parsed.path == "/api/next-task":
                    self._send_json(ctx.engine.get_next_task(ctx.teacher_id, ctx.lesson_id))
                    return
                if parsed.path == "/api/submit-attempt":
                    out = ctx.engine.submit_attempt(
                        teacher_id=ctx.teacher_id,
                        lesson_id=ctx.lesson_id,
                        task_id=body.get("task_id", "TASK-WEB"),
                        dimension=body.get("dimension", "scientific_knowledge"),
                        raw_response=body.get("raw_response", ""),
                        attempt_round=int(body.get("attempt_round", 1)),
                        correction_notes=body.get("correction_notes"),
                        is_transfer_check=bool(body.get("is_transfer_check", False)),
                        claimed_self_mastery=body.get("claimed_self_mastery"),
                    )
                    self._send_json(out)
                    return
                if parsed.path == "/api/authoring/audit":
                    pkg = sample_authoring_package()
                    if body.get("inject_faults"):
                        pkg["slides"][1]["screen_text"] = "二审修订稿：电风扇会动就是智能"
                        pkg["worksheet"]["contains_teacher_script_table"] = True
                    self._send_json(audit_courseware_package(pkg))
                    return
                if parsed.path == "/api/ppt/review":
                    self._send_json(ctx.engine.review_ppt(ctx.teacher_id, ctx.lesson_id, body.get("proposed_changes", [])))
                    return
                if parsed.path == "/api/assessment/start":
                    self._send_json(ctx.engine.start_assessment(ctx.teacher_id, ctx.lesson_id))
                    return
                if parsed.path == "/api/assessment/probe-search":
                    self._send_json(ctx.engine.search_knowledge(body.get("query", "电风扇"), lesson_id=ctx.lesson_id, teacher_id=ctx.teacher_id))
                    return
                if parsed.path == "/api/assessment/submit":
                    self._send_json(
                        ctx.engine.submit_assessment(
                            session_id=body["session_id"],
                            teacher_id=ctx.teacher_id,
                            answers=body.get("answers", {}),
                            client_reported_score=body.get("client_reported_score"),
                        )
                    )
                    return
                if parsed.path == "/api/human-review":
                    reviewer = body.get("reviewer_name", "")
                    results = []
                    for scope in body.get("scopes", ["qualification_signoff"]):
                        results.append(
                            ctx.engine.record_human_review(
                                ctx.teacher_id, ctx.lesson_id, reviewer, scope, "approved", "Web 教研人工签审通过"
                            )
                        )
                    self._send_json(
                        {
                            "reviews_recorded": results,
                            "certificate": ctx.engine.get_certificate(ctx.teacher_id, ctx.lesson_id),
                        }
                    )
                    return
                self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            except (HarnessSecurityError, ValueError, KeyError) as exc:
                status = HTTPStatus.FORBIDDEN if isinstance(exc, HarnessSecurityError) else HTTPStatus.BAD_REQUEST
                self._send_json({"blocked": True, "error": str(exc)}, status)

    return Handler


def create_server(host: str = "127.0.0.1", port: int = 8788, db_path: Optional[Path] = None) -> ThreadingHTTPServer:
    if db_path is None:
        tmp = Path(tempfile.mkdtemp(prefix="wenxue-eduharness-web-")) / "demo.sqlite"
        db_path = tmp
    ctx = WebAppContext(db_path)
    return ThreadingHTTPServer((host, port), make_handler(ctx))


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="问学 · EduHarness Chinese-First Web Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8788)
    parser.add_argument("--db", type=Path, default=None, help="Out-of-package SQLite DB path")
    args = parser.parse_args(argv)

    if args.db is not None and args.db.resolve().is_relative_to(_harness_root().resolve()):
        parser.error("Store private or runtime SQLite databases outside the education_harness package.")

    server = create_server(args.host, args.port, args.db)
    print(f"问学 · EduHarness Web UI running at http://{args.host}:{args.port} (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
