/**
 * Resync Showcase Interactive Logic
 * Single-Page Web App Controller
 */

document.addEventListener('DOMContentLoaded', () => {
  initMobileNav();
  initHoloSpotlight();
  initTerminalTabs();
  initCopyButtons();
  initPlatformTabs();
  initMcpPlayground();
  initDashboardActions();
  initBenchmarkAnimations();
});

/* --------------------------------------------------------------------------
   0. Mobile Navigation Drawer & Hamburger Toggle
   -------------------------------------------------------------------------- */
function initMobileNav() {
  const toggleBtn = document.getElementById('mobile-toggle-btn');
  const drawer = document.getElementById('mobile-nav-drawer');
  if (!toggleBtn || !drawer) return;

  const toggle = (force) => {
    const shouldOpen = typeof force === 'boolean' ? force : !drawer.classList.contains('open');
    if (shouldOpen) {
      toggleBtn.classList.add('active');
      drawer.classList.add('open');
      toggleBtn.setAttribute('aria-expanded', 'true');
    } else {
      toggleBtn.classList.remove('active');
      drawer.classList.remove('open');
      toggleBtn.setAttribute('aria-expanded', 'false');
    }
  };

  toggleBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    toggle();
  });

  const links = drawer.querySelectorAll('.mobile-nav-link, .mobile-drawer-cta a');
  links.forEach((link) => {
    link.addEventListener('click', () => {
      toggle(false);
    });
  });

  document.addEventListener('click', (e) => {
    if (drawer.classList.contains('open') && !drawer.contains(e.target) && !toggleBtn.contains(e.target)) {
      toggle(false);
    }
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && drawer.classList.contains('open')) {
      toggle(false);
    }
  });

  window.addEventListener('resize', () => {
    if (window.innerWidth > 860 && drawer.classList.contains('open')) {
      toggle(false);
    }
  });
}

/* --------------------------------------------------------------------------
   0.1 Holographic Spotlight Interactive Tracking
   -------------------------------------------------------------------------- */
function initHoloSpotlight() {
  const holoCards = document.querySelectorAll('.holo-card');
  if (!holoCards.length) return;

  holoCards.forEach((card) => {
    const handleMove = (e) => {
      const rect = card.getBoundingClientRect();
      const clientX = e.touches ? e.touches[0].clientX : e.clientX;
      const clientY = e.touches ? e.touches[0].clientY : e.clientY;
      const x = ((clientX - rect.left) / rect.width) * 100;
      const y = ((clientY - rect.top) / rect.height) * 100;
      card.style.setProperty('--spotlight-x', `${x.toFixed(2)}%`);
      card.style.setProperty('--spotlight-y', `${y.toFixed(2)}%`);
    };

    card.addEventListener('mousemove', handleMove, { passive: true });
    card.addEventListener('touchmove', handleMove, { passive: true });

    card.addEventListener('mouseleave', () => {
      card.style.setProperty('--spotlight-x', '50%');
      card.style.setProperty('--spotlight-y', '50%');
    });
  });
}

/* --------------------------------------------------------------------------
   0.2 Interactive Hero Terminal Simulator Tabs
   -------------------------------------------------------------------------- */
function initTerminalTabs() {
  const tabBtns = document.querySelectorAll('.terminal-tab-btn');
  const panels = document.querySelectorAll('.terminal-panel');
  if (!tabBtns.length) return;

  tabBtns.forEach((btn) => {
    btn.addEventListener('click', () => {
      const tabId = btn.getAttribute('data-tab');
      if (!tabId) return;

      tabBtns.forEach((b) => b.classList.remove('active'));
      panels.forEach((p) => p.classList.remove('active'));

      btn.classList.add('active');
      const targetPanel = document.getElementById(`terminal-panel-${tabId}`);
      if (targetPanel) {
        targetPanel.classList.add('active');
      }
    });
  });
}

/* --------------------------------------------------------------------------
   1. Copy-to-Clipboard Functionality
   -------------------------------------------------------------------------- */
async function copyToClipboard(text) {
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (e) {
      // Fallback below
    }
  }

  const textarea = document.createElement('textarea');
  textarea.value = text;
  textarea.style.position = 'fixed';
  textarea.style.left = '-9999px';
  textarea.style.top = '0';
  document.body.appendChild(textarea);
  textarea.focus();
  textarea.select();
  let successful = false;
  try {
    successful = document.execCommand('copy');
  } catch (err) {
    successful = false;
  }
  document.body.removeChild(textarea);
  return successful;
}

function initCopyButtons() {
  const copyButtons = document.querySelectorAll('.copy-btn');

  copyButtons.forEach((btn) => {
    btn.addEventListener('click', async () => {
      const targetText = btn.getAttribute('data-clipboard-text') ||
        btn.closest('.copy-box, .code-window')?.querySelector('code, pre')?.innerText;

      if (!targetText) return;

      const success = await copyToClipboard(targetText.trim());
      if (!success) return;

      const originalHtml = btn.innerHTML;
      btn.classList.add('copied');
      btn.innerHTML = `
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
          <polyline points="20 6 9 17 4 12"></polyline>
        </svg>
        Copied!
      `;

      setTimeout(() => {
        btn.classList.remove('copied');
        btn.innerHTML = originalHtml;
      }, 2200);
    });
  });
}

/* --------------------------------------------------------------------------
   2. Platform Installation Tabs
   -------------------------------------------------------------------------- */
function initPlatformTabs() {
  const tabButtons = document.querySelectorAll('.tab-btn');
  const panes = document.querySelectorAll('.platform-pane');

  tabButtons.forEach((btn) => {
    btn.addEventListener('click', () => {
      const targetPlatform = btn.getAttribute('data-platform');

      tabButtons.forEach((b) => b.classList.remove('active'));
      panes.forEach((p) => p.classList.remove('active'));

      btn.classList.add('active');
      const activePane = document.getElementById(`pane-${targetPlatform}`);
      if (activePane) {
        activePane.classList.add('active');
      }
    });
  });
}

/* --------------------------------------------------------------------------
   3. MCP Tools Interactive Playground Data & Switcher
   -------------------------------------------------------------------------- */
const MCP_TOOLS = {
  verify_package: {
    name: 'verify_package',
    latency: '~0.7ms cached / ~1.4s live HTTP',
    tag: 'Real-Time Gate',
    desc: 'Checks package existence natively on PyPI, npm, and crates.io plus version-scoped OSV.dev advisories (supporting optional locked version & repo_root), honoring resync.toml pins first.',
    scenario: 'AI agent hallucinated `transformers-quant-v2` during refactoring. Resync intercepts and halts execution before code is committed.',
    request: `{\n  "method": "tools/call",\n  "params": {\n    "name": "verify_package",\n    "arguments": {\n      "package": "transformers-quant-v2",\n      "ecosystem": "pypi",\n      "version": null,\n      "repo_root": "."\n    }\n  }\n}`,
    response: `{\n  "outcome": "package_not_found",\n  "detail": "transformers-quant-v2 was not found on PyPI.",\n  "explanation": "Package 'transformers-quant-v2' was not found in the pypi registry...",\n  "trust_breakdown": {"overall": 0.0, "verdict": "Blocked / Advisory Flagged"}\n}`
  },
  check_symbol_exists: {
    name: 'check_symbol_exists',
    latency: '~16.3ms warm LanceDB',
    tag: 'LanceDB Lookup',
    desc: 'Validates dotted (pkg.Class.fn) or double-colon (crate::mod::fn) symbols against breaking changes and PEP 440 version specifiers in .resync/knowledge.lancedb.',
    scenario: 'AI agent calls `transformers.PreTrainedModel.from_pretrained(..., use_auth_token=...)` against 4.35.0. Resync flags the deprecated parameter.',
    request: `{\n  "method": "tools/call",\n  "params": {\n    "name": "check_symbol_exists",\n    "arguments": {\n      "fully_qualified_symbol": "transformers.PreTrainedModel.from_pretrained",\n      "pinned_version": "4.35.0",\n      "repo_root": "."\n    }\n  }\n}`,
    response: `{\n  "outcome": "symbol_deprecated",\n  "detail": "transformers.PreTrainedModel.from_pretrained at version 4.35.0: parameter \`use_auth_token\` -> \`token\`",\n  "suggested_replacement_raw": "token",\n  "verification_tier": "compile_check"\n}`
  },
  verify_patch_equivalence: {
    name: 'verify_patch_equivalence',
    latency: '< 50ms static AST',
    tag: 'AST Validation',
    desc: 'Performs execution-free static Python AST checks (calls, keywords, ast.alias imports, partial fixes) on agent-drafted code rewrites before saving.',
    scenario: 'Agent proposes an AST rename of `use_auth_token` to `token`. Resync confirms the known rename is cleanly applied.',
    request: `{\n  "method": "tools/call",\n  "params": {\n    "name": "verify_patch_equivalence",\n    "arguments": {\n      "fully_qualified_symbol": "transformers.PreTrainedModel.from_pretrained",\n      "old_source": "AutoModel.from_pretrained('bert-base', use_auth_token=key)",\n      "new_source": "AutoModel.from_pretrained('bert-base', token=key)",\n      "pinned_version": "4.35.0",\n      "repo_root": "."\n    }\n  }\n}`,
    response: `{\n  "outcome": "likely_correct",\n  "detail": "new_source structurally reflects the known change's expected identifiers.",\n  "trust_breakdown": {"overall": 0.95, "rule_match": 1.0, "differential_equivalence": 0.9, "verdict": "Likely Correct"}\n}`
  },
  explain_change: {
    name: 'explain_change',
    latency: '~16ms symbol / ~1.4s cold hybrid',
    tag: 'Hybrid GraphRAG',
    desc: 'Provides root-cause analysis, inferred manifest/lockfile versions, decomposed trust signals, and FastEmbed+BM25 RRF search for natural-language queries.',
    scenario: 'Developer or agent asks why `use_auth_token` broke or inspects a specific symbol or package.',
    request: `{\n  "method": "tools/call",\n  "params": {\n    "name": "explain_change",\n    "arguments": {\n      "target": "transformers.PreTrainedModel.from_pretrained",\n      "repo_root": "."\n    }\n  }\n}`,
    response: `{\n  "kind": "symbol",\n  "outcome": "symbol_deprecated",\n  "resolved_version": "4.35.0",\n  "options": [\n    {"action": "Sync", "command": "resync sync --apply"},\n    {"action": "Pin", "command": "resync pin transformers"}\n  ]\n}`
  },
  get_compatibility_report: {
    name: 'get_compatibility_report',
    latency: 'Batch MCP sweep',
    tag: 'Repository Audit',
    desc: 'Evaluates mixed dependencies and symbols in one call using the repo manifest, lockfiles, and LanceDB store.',
    scenario: 'Agent or CI audits key dependencies and API symbols before finalizing an upgrade.',
    request: `{\n  "method": "tools/call",\n  "params": {\n    "name": "get_compatibility_report",\n    "arguments": {\n      "items": ["requests", "transformers.AutoModelForVision2Seq"],\n      "repo_root": "."\n    }\n  }\n}`,
    response: `{\n  "summary": {\n    "total": 2,\n    "verified": 1,\n    "flagged": 1,\n    "pinned": 0,\n    "unavailable": 0\n  }\n}`
  }
};

function initMcpPlayground() {
  const toolButtons = document.querySelectorAll('.tool-btn');
  const codeReqEl = document.getElementById('playground-req');
  const codeResEl = document.getElementById('playground-res');
  const toolNameEl = document.getElementById('playground-tool-name');
  const toolDescEl = document.getElementById('playground-tool-desc');
  const toolLatencyEl = document.getElementById('playground-tool-latency');

  if (!codeReqEl || !codeResEl) return;

  toolButtons.forEach((btn) => {
    btn.addEventListener('click', () => {
      const toolKey = btn.getAttribute('data-tool');
      const data = MCP_TOOLS[toolKey];
      if (!data) return;

      toolButtons.forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');

      if (toolNameEl) toolNameEl.innerText = data.name;
      if (toolDescEl) toolDescEl.innerText = `${data.desc} ${data.scenario}`;
      if (toolLatencyEl) toolLatencyEl.innerText = data.latency;

      codeReqEl.textContent = data.request;
      codeResEl.textContent = data.response;
    });
  });
}

/* --------------------------------------------------------------------------
   4. AST Diff Review Dashboard Interactive Triggers
   -------------------------------------------------------------------------- */
function initDashboardActions() {
  const actionButtons = document.querySelectorAll('.btn-action');
  const statusBadge = document.getElementById('dash-status-badge');

  actionButtons.forEach((btn) => {
    btn.addEventListener('click', () => {
      const actionName = btn.innerText.trim();
      const originalBadgeText = statusBadge ? statusBadge.innerText : '';

      if (statusBadge) {
        statusBadge.innerText = `Executed: ${actionName}`;
        statusBadge.style.background = 'var(--accent-green-bg)';
        statusBadge.style.color = 'var(--accent-green)';

        setTimeout(() => {
          statusBadge.innerText = originalBadgeText || 'Pending Review (1 Actionable Change)';
          statusBadge.style.background = 'var(--accent-ice)';
          statusBadge.style.color = 'var(--accent-blue-deep)';
        }, 3000);
      }
    });
  });
}

/* --------------------------------------------------------------------------
   5. Benchmark Bar Animations on Scroll
   -------------------------------------------------------------------------- */
function initBenchmarkAnimations() {
  const bars = document.querySelectorAll('.bar-fill');
  if (!bars.length) return;

  const originalWidths = [];
  bars.forEach((bar, idx) => {
    originalWidths[idx] = bar.style.width || '100%';
    bar.style.width = '0%';
    bar.style.transition = 'width 1.2s cubic-bezier(0.16, 1, 0.3, 1)';
  });

  const observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          bars.forEach((bar, idx) => {
            setTimeout(() => {
              bar.style.width = originalWidths[idx];
            }, idx * 120);
          });
          observer.disconnect();
        }
      });
    },
    { threshold: 0.2 }
  );

  const benchmarkCard = document.querySelector('.benchmark-card');
  if (benchmarkCard) {
    observer.observe(benchmarkCard);
  }
}
