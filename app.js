(() => {
  'use strict';

  const STORAGE_KEY = 'bioinfo_interactive_book_v1';
  const DEFAULT_CHAPTER_ID = 'chapter-01';

  const MODULES = [
    { id: 'ultra-fast', icon: '🚀', label: 'Ultra-Fast', desc: 'Tóm tắt 3–5 phút' },
    { id: 'fast-track', icon: '⚡', label: 'Fast Track', desc: 'Sơ đồ & Cây quyết định' },
    { id: 'bilingual', icon: '📄', label: 'Full & Bilingual', desc: 'Đọc đầy đủ Anh – Việt' },
    { id: 'flashcards', icon: '🃏', label: 'Flashcards', desc: '20 thẻ lật 3D' },
    { id: 'quiz', icon: '❓', label: 'Practice Quiz', desc: '20 câu tình huống' },
  ];

  // ---------------------------------------------------------------------------
  // State & LocalStorage Persistence
  // ---------------------------------------------------------------------------
  function defaultChapterProgress() {
    return {
      completedReads: {
        'ultra-fast': false,
        'fast-track': false,
        bilingual: false,
      },
      flashcards: {}, // { [cardId]: 'mastered' | 'review' }
      quiz: {
        answers: {}, // { [qId]: 'A' | 'B' | 'C' | 'D' }
        bestScore: null,
        lastScore: null,
        total: 0,
        completedAt: null,
      },
    };
  }

  function loadStore() {
    const prefersDark =
      window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    const defaults = {
      theme: prefersDark ? 'dark' : 'light',
      fontSize: 16,
      activeTab: 'ultra-fast',
      activeChapterId: DEFAULT_CHAPTER_ID,
      bilingualGlobal: false,
      chapters: {
        [DEFAULT_CHAPTER_ID]: defaultChapterProgress(),
      },
    };

    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return defaults;
      const parsed = JSON.parse(raw);
      const merged = { ...defaults, ...parsed };
      merged.chapters = merged.chapters || {};
      if (!merged.chapters[DEFAULT_CHAPTER_ID]) {
        merged.chapters[DEFAULT_CHAPTER_ID] = defaultChapterProgress();
      } else {
        merged.chapters[DEFAULT_CHAPTER_ID] = {
          ...defaultChapterProgress(),
          ...merged.chapters[DEFAULT_CHAPTER_ID],
          completedReads: {
            ...defaultChapterProgress().completedReads,
            ...(merged.chapters[DEFAULT_CHAPTER_ID].completedReads || {}),
          },
          quiz: {
            ...defaultChapterProgress().quiz,
            ...(merged.chapters[DEFAULT_CHAPTER_ID].quiz || {}),
          },
        };
      }
      return merged;
    } catch {
      return defaults;
    }
  }

  let store = loadStore();

  function saveStore() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(store));
    } catch {
      // Ignore storage quota errors
    }
  }

  function getChapterProgress(chapterId = store.activeChapterId) {
    if (!store.chapters[chapterId]) {
      store.chapters[chapterId] = defaultChapterProgress();
    }
    return store.chapters[chapterId];
  }

  // Runtime memory data
  const appData = {
    manifest: null,
    chapter: null,
    ultraFastMd: '',
    fastTrackMd: '',
    bilingual: [],
    flashcards: [],
    quizzes: [],
    // Transient UI state
    bilingualLocalOpen: new Set(),
    bilingualQuery: '',
    fcOrder: [],
    fcCategory: 'all',
    fcStatusFilter: 'all',
    fcIndex: 0,
    fcFlipped: false,
    quizIndex: 0,
    quizShowSummary: false,
    mermaidCounter: 0,
    fastTrackMermaidSources: [],
  };

  // ---------------------------------------------------------------------------
  // Utilities: Escaping, Markdown, KaTeX, Mermaid
  // ---------------------------------------------------------------------------
  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function configureMarked() {
    if (typeof window.marked !== 'undefined') {
      window.marked.setOptions({
        gfm: true,
        breaks: false,
      });
    }
  }

  function parseMarkdown(mdText) {
    if (typeof window.marked === 'undefined') {
      return `<pre>${escapeHtml(mdText)}</pre>`;
    }
    const html = window.marked.parse(mdText || '');
    // Wrap tables for clean horizontal scrolling
    return html.replace(/<table/g, '<div class="table-wrap"><table').replace(/<\/table>/g, '</table></div>');
  }

  function renderMath(container) {
    if (!container || typeof window.renderMathInElement !== 'function') return;
    try {
      window.renderMathInElement(container, {
        delimiters: [
          { left: '$$', right: '$$', display: true },
          { left: '$', right: '$', display: false },
          { left: '\\[', right: '\\]', display: true },
          { left: '\\(', right: '\\)', display: false },
        ],
        ignoredTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code'],
        ignoredClasses: ['mermaid-container'],
        throwOnError: false,
      });
    } catch {
      // Non-fatal math rendering fallback
    }
  }

  function initMermaidTheme() {
    if (typeof window.mermaid === 'undefined') return;
    const isDark = store.theme === 'dark';
    window.mermaid.initialize({
      startOnLoad: false,
      theme: isDark ? 'dark' : 'default',
      securityLevel: 'loose',
      flowchart: {
        useMaxWidth: true,
        htmlLabels: true,
        curve: 'basis',
      },
      fontFamily: '"Be Vietnam Pro", system-ui, sans-serif',
    });
  }

  async function renderMermaidBlocks(container) {
    if (!container || typeof window.mermaid === 'undefined') return;
    initMermaidTheme();

    // First pass: replace <pre><code class="language-mermaid"> with .mermaid-container
    const codeBlocks = container.querySelectorAll('pre > code.language-mermaid');
    codeBlocks.forEach((codeEl) => {
      const source = codeEl.textContent || '';
      const pre = codeEl.parentElement;
      const wrapper = document.createElement('div');
      wrapper.className = 'mermaid-container';
      wrapper.dataset.mermaidSource = source;
      pre.replaceWith(wrapper);
    });

    // Render all containers (works on initial render AND dark-mode re-render)
    const wrappers = container.querySelectorAll('.mermaid-container');
    for (const wrapper of wrappers) {
      const source = wrapper.dataset.mermaidSource || '';
      if (!source.trim()) continue;
      appData.mermaidCounter += 1;
      const svgId = `mermaid-diagram-${appData.mermaidCounter}`;
      try {
        const { svg } = await window.mermaid.render(svgId, source);
        wrapper.innerHTML = svg;
      } catch (err) {
        wrapper.innerHTML = `<pre class="text-xs text-rose-400">Mermaid render error:\n${escapeHtml(
          err && err.message ? err.message : String(err)
        )}\n\n${escapeHtml(source)}</pre>`;
      }
    }
  }

  // ---------------------------------------------------------------------------
  // Theme & Font Size
  // ---------------------------------------------------------------------------
  function applyTheme(reRenderDiagrams = false) {
    const isDark = store.theme === 'dark';
    document.documentElement.classList.toggle('dark', isDark);
    const iconEl = document.getElementById('theme-icon');
    const labelEl = document.getElementById('theme-label');
    if (iconEl) iconEl.textContent = isDark ? '☀️' : '🌙';
    if (labelEl) labelEl.textContent = isDark ? 'Light' : 'Dark';

    if (reRenderDiagrams) {
      const ftEl = document.getElementById('fast-track-content');
      if (ftEl && ftEl.querySelector('.mermaid-container')) {
        renderMermaidBlocks(ftEl);
      }
    }
  }

  function applyFontSize() {
    const size = Math.max(13, Math.min(22, Number(store.fontSize) || 16));
    store.fontSize = size;
    document.documentElement.style.setProperty('--reader-font-size', `${size}px`);
  }

  // ---------------------------------------------------------------------------
  // Progress & Sidebar Rendering
  // ---------------------------------------------------------------------------
  function computeProgressSummary(chapterId = store.activeChapterId) {
    const prog = getChapterProgress(chapterId);
    const isCurrent = chapterId === store.activeChapterId;
    const totalCards = isCurrent ? appData.flashcards.length || 20 : 20;
    const totalQuizzes = isCurrent ? appData.quizzes.length || 20 : prog.quiz.total || 20;

    const masteredCards = isCurrent
      ? appData.flashcards.filter((c) => prog.flashcards[c.id] === 'mastered').length
      : Object.values(prog.flashcards || {}).filter((v) => v === 'mastered').length;
    const answeredQuizzes = Object.keys(prog.quiz.answers || {}).length;
    const quizCompleted = prog.quiz.bestScore !== null || answeredQuizzes >= totalQuizzes;

    const moduleStatus = {
      'ultra-fast': {
        done: Boolean(prog.completedReads['ultra-fast']),
        ratio: prog.completedReads['ultra-fast'] ? 1 : 0,
        badge: prog.completedReads['ultra-fast'] ? '✓ Đã đọc' : '3–5p',
      },
      'fast-track': {
        done: Boolean(prog.completedReads['fast-track']),
        ratio: prog.completedReads['fast-track'] ? 1 : 0,
        badge: prog.completedReads['fast-track'] ? '✓ Đã đọc' : '15p',
      },
      bilingual: {
        done: Boolean(prog.completedReads.bilingual),
        ratio: prog.completedReads.bilingual ? 1 : 0,
        badge: prog.completedReads.bilingual ? '✓ Đã đọc' : `${appData.bilingual.length || 342} đoạn`,
      },
      flashcards: {
        done: totalCards > 0 && masteredCards >= totalCards,
        ratio: totalCards > 0 ? masteredCards / totalCards : 0,
        badge: `${masteredCards}/${totalCards}`,
      },
      quiz: {
        done: quizCompleted,
        ratio: quizCompleted ? 1 : totalQuizzes > 0 ? answeredQuizzes / totalQuizzes : 0,
        badge:
          prog.quiz.bestScore !== null
            ? `${prog.quiz.bestScore}/${totalQuizzes}`
            : `${answeredQuizzes}/${totalQuizzes}`,
      },
    };

    const ratios = Object.values(moduleStatus).map((m) => m.ratio);
    const percent = Math.round((ratios.reduce((a, b) => a + b, 0) / ratios.length) * 100);
    const doneCount = Object.values(moduleStatus).filter((m) => m.done).length;

    return { percent, doneCount, totalModules: MODULES.length, moduleStatus };
  }

  function renderSidebar() {
    const summary = computeProgressSummary();

    const pctEl = document.getElementById('overall-progress-pct');
    const barEl = document.getElementById('overall-progress-bar');
    const detailEl = document.getElementById('overall-progress-detail');
    if (pctEl) pctEl.textContent = `${summary.percent}%`;
    if (barEl) barEl.style.width = `${summary.percent}%`;
    if (detailEl) {
      detailEl.textContent = `${summary.doneCount} / ${summary.totalModules} học phần hoàn thành`;
    }

    // Header best quiz badge
    const prog = getChapterProgress();
    const headerQuizBadge = document.getElementById('header-quiz-badge');
    if (headerQuizBadge) {
      if (prog.quiz.bestScore !== null) {
        headerQuizBadge.textContent = `🏆 Quiz cao nhất: ${prog.quiz.bestScore}/${appData.quizzes.length || 20}`;
        headerQuizBadge.classList.remove('hidden');
      } else {
        headerQuizBadge.classList.add('hidden');
      }
    }

    // Sidebar Modules List
    const modulesEl = document.getElementById('sidebar-modules');
    if (modulesEl) {
      modulesEl.innerHTML = MODULES.map((m) => {
        const st = summary.moduleStatus[m.id];
        const isActive = store.activeTab === m.id;
        const activeClasses = isActive
          ? 'bg-brand-50 text-brand-800 ring-1 ring-brand-200 dark:bg-brand-900/35 dark:text-brand-200 dark:ring-brand-800'
          : 'text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800/70';
        const badgeClasses = st.done
          ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/70 dark:text-emerald-300'
          : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400';

        return `
          <li>
            <button
              type="button"
              data-sidebar-tab="${m.id}"
              class="flex w-full items-center justify-between gap-2 rounded-xl px-3 py-2.5 text-left transition ${activeClasses}"
            >
              <div class="flex min-w-0 items-center gap-2.5">
                <span class="text-base">${m.icon}</span>
                <div class="min-w-0">
                  <div class="truncate text-xs font-semibold">${escapeHtml(m.label)}</div>
                  <div class="truncate text-[11px] opacity-75">${escapeHtml(m.desc)}</div>
                </div>
              </div>
              <span class="shrink-0 rounded-md px-1.5 py-0.5 text-[10px] font-bold ${badgeClasses}">
                ${escapeHtml(st.badge)}
              </span>
            </button>
          </li>
        `;
      }).join('');
    }

    // Sidebar Chapters List
    const chaptersEl = document.getElementById('sidebar-chapters');
    if (chaptersEl && appData.manifest) {
      chaptersEl.innerHTML = appData.manifest.chapters
        .map((ch) => {
          const isCurrent = ch.id === store.activeChapterId;
          if (!ch.available) {
            return `
              <li class="flex items-center justify-between gap-2 rounded-xl px-3 py-2 text-xs text-slate-400 dark:text-slate-500">
                <span class="truncate">Ch. ${ch.number}: ${escapeHtml(ch.title)}</span>
                <span class="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] dark:bg-slate-800">Soon</span>
              </li>
            `;
          }
          const chSummary = computeProgressSummary(ch.id);
          return `
            <li>
              <button
                type="button"
                data-chapter-id="${ch.id}"
                class="flex w-full items-center justify-between gap-2 rounded-xl px-3 py-2 text-left text-xs font-semibold transition ${
                  isCurrent
                    ? 'bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900'
                    : 'text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
                }"
              >
                <span class="truncate">Ch. ${ch.number}: ${escapeHtml(ch.title)}</span>
                <span class="shrink-0 text-[10px] opacity-80">${chSummary.percent}%</span>
              </button>
            </li>
          `;
        })
        .join('');
    }

    // Sync "Mark Complete" toggle buttons in reading panels
    document.querySelectorAll('.complete-toggle-btn').forEach((btn) => {
      const mod = btn.dataset.completeModule;
      const done = Boolean(prog.completedReads[mod]);
      btn.textContent = done ? '✅ Đã hoàn thành' : '○ Đánh dấu đã đọc';
      btn.className = `complete-toggle-btn rounded-xl px-3.5 py-1.5 text-xs font-semibold transition ${
        done
          ? 'bg-emerald-600 text-white hover:bg-emerald-500 dark:bg-emerald-500 dark:text-slate-950'
          : 'border border-slate-200 bg-slate-50 text-slate-600 hover:border-brand-500 hover:text-brand-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:border-brand-400 dark:hover:text-brand-300'
      }`;
    });
  }

  // ---------------------------------------------------------------------------
  // Tab Switching
  // ---------------------------------------------------------------------------
  function setActiveTab(tabId, scrollTop = true) {
    if (!MODULES.some((m) => m.id === tabId)) tabId = 'ultra-fast';
    store.activeTab = tabId;
    saveStore();

    document.querySelectorAll('.tab-btn').forEach((btn) => {
      const active = btn.dataset.tab === tabId;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });

    document.querySelectorAll('.tab-panel').forEach((panel) => {
      panel.classList.toggle('hidden', panel.id !== `panel-${tabId}`);
    });

    renderSidebar();

    if (tabId === 'fast-track') {
      const ftEl = document.getElementById('fast-track-content');
      if (ftEl && ftEl.querySelector('.mermaid-container:empty')) {
        renderMermaidBlocks(ftEl);
      }
    }

    if (scrollTop) {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
    closeMobileSidebar();
  }

  // ---------------------------------------------------------------------------
  // Tab 1 & 2: Ultra-Fast & Fast Track Rendering
  // ---------------------------------------------------------------------------
  async function renderMarkdownTabs() {
    const ultraEl = document.getElementById('ultra-fast-content');
    if (ultraEl) {
      ultraEl.innerHTML = parseMarkdown(appData.ultraFastMd);
      renderMath(ultraEl);
    }

    const fastEl = document.getElementById('fast-track-content');
    if (fastEl) {
      fastEl.innerHTML = parseMarkdown(appData.fastTrackMd);
      await renderMermaidBlocks(fastEl);
      renderMath(fastEl);
    }
  }

  // ---------------------------------------------------------------------------
  // Tab 3: Full & Bilingual Rendering
  // ---------------------------------------------------------------------------
  function updateGlobalBilingualButton() {
    const btn = document.getElementById('toggle-all-bilingual-btn');
    const lbl = document.getElementById('toggle-all-bilingual-label');
    if (!btn || !lbl) return;
    const on = Boolean(store.bilingualGlobal);
    lbl.textContent = on
      ? 'Dịch song ngữ Anh – Việt: ĐANG BẬT'
      : 'Dịch song ngữ Anh – Việt: TẮT';
    btn.className = `inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold shadow-xs transition sm:text-sm ${
      on
        ? 'bg-brand-700 text-white hover:bg-brand-600 dark:bg-brand-400 dark:text-slate-950'
        : 'border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800'
    }`;
  }

  function populateSectionJump() {
    const select = document.getElementById('bilingual-section-jump');
    if (!select) return;
    const headings = appData.bilingual.filter((seg) => seg.en.trim().startsWith('## '));
    select.innerHTML =
      '<option value="">📑 Chuyển nhanh đến mục (' + headings.length + ' mục)...</option>' +
      headings
        .map((seg) => {
          const firstLine = seg.en.split('\n')[0].replace(/^##\s*/, '').trim();
          const shortTitle = firstLine.length > 65 ? firstLine.slice(0, 62) + '...' : firstLine;
          return `<option value="${seg.id}">#${seg.id} — ${escapeHtml(shortTitle)}</option>`;
        })
        .join('');
  }

  function isSegmentTranslated(segId) {
    return store.bilingualGlobal
      ? !appData.bilingualLocalOpen.has(`hide:${segId}`)
      : appData.bilingualLocalOpen.has(`show:${segId}`);
  }

  function renderBilingualList() {
    const listEl = document.getElementById('bilingual-list');
    const statsEl = document.getElementById('bilingual-stats');
    if (!listEl) return;

    const q = appData.bilingualQuery.trim().toLowerCase();
    const filtered = q
      ? appData.bilingual.filter(
          (seg) =>
            seg.en.toLowerCase().includes(q) ||
            seg.vi.toLowerCase().includes(q) ||
            (seg.key_terms || []).some((t) => t.toLowerCase().includes(q))
        )
      : appData.bilingual;

    if (statsEl) {
      statsEl.textContent = q
        ? `Tìm thấy ${filtered.length} / ${appData.bilingual.length} đoạn`
        : `${appData.bilingual.length} đoạn song ngữ (100% nội dung gốc)`;
    }

    if (filtered.length === 0) {
      listEl.innerHTML = `
        <div class="rounded-2xl border border-dashed border-slate-300 bg-white py-14 text-center text-sm text-slate-500 dark:border-slate-700 dark:bg-panel dark:text-slate-400">
          Không tìm thấy đoạn nào khớp với từ khóa "<strong>${escapeHtml(q)}</strong>".
        </div>
      `;
      return;
    }

    const htmlParts = filtered.map((seg) => {
      const showVi = isSegmentTranslated(seg.id);
      const termsHtml = (seg.key_terms || [])
        .map(
          (t) =>
            `<button type="button" data-term-filter="${escapeHtml(
              t
            )}" class="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600 transition hover:bg-brand-100 hover:text-brand-800 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-brand-900/50 dark:hover:text-brand-300">${escapeHtml(
              t
            )}</button>`
        )
        .join('');

      return `
        <article
          id="bilingual-seg-${seg.id}"
          data-seg-id="${seg.id}"
          class="rounded-2xl border border-slate-200/85 bg-white p-5 shadow-xs transition hover:border-slate-300 dark:border-slate-800 dark:bg-panel dark:hover:border-slate-700 sm:p-6"
        >
          <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="rounded-md bg-slate-900 px-2 py-0.5 font-mono text-[11px] font-semibold text-white dark:bg-slate-700">
                #${seg.id}
              </span>
              ${termsHtml}
            </div>
            <button
              type="button"
              data-toggle-seg="${seg.id}"
              class="seg-translate-btn shrink-0 rounded-lg border px-2.5 py-1 text-xs font-semibold transition ${
                showVi
                  ? 'border-brand-300 bg-brand-50 text-brand-800 dark:border-brand-700 dark:bg-brand-900/40 dark:text-brand-300'
                  : 'border-slate-200 bg-slate-50 text-slate-600 hover:border-brand-400 hover:text-brand-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300'
              }"
            >
              ${showVi ? '🇻🇳 Ẩn dịch' : '🇻🇳 Dịch đoạn này'}
            </button>
          </div>

          <div class="bilingual-prose text-slate-800 dark:text-slate-200">
            ${parseMarkdown(seg.en)}
          </div>

          <div
            class="seg-vi-box mt-4 rounded-xl border-l-4 border-brand-600 bg-brand-50/45 p-4 dark:border-brand-400 dark:bg-brand-900/15 ${
              showVi ? '' : 'hidden'
            }"
          >
            <div class="mb-1.5 text-[11px] font-bold uppercase tracking-wider text-brand-700 dark:text-brand-400">
              Bản dịch tiếng Việt
            </div>
            <div class="bilingual-prose text-slate-700 dark:text-slate-200">
              ${parseMarkdown(seg.vi)}
            </div>
          </div>
        </article>
      `;
    });

    listEl.innerHTML = htmlParts.join('');
    updateGlobalBilingualButton();
  }

  function toggleSingleSegment(segId) {
    const card = document.getElementById(`bilingual-seg-${segId}`);
    const currentlyShown = isSegmentTranslated(segId);
    const nextShown = !currentlyShown;

    if (store.bilingualGlobal) {
      if (nextShown) appData.bilingualLocalOpen.delete(`hide:${segId}`);
      else appData.bilingualLocalOpen.add(`hide:${segId}`);
    } else {
      if (nextShown) appData.bilingualLocalOpen.add(`show:${segId}`);
      else appData.bilingualLocalOpen.delete(`show:${segId}`);
    }

    if (card) {
      const viBox = card.querySelector('.seg-vi-box');
      const btn = card.querySelector('.seg-translate-btn');
      if (viBox) viBox.classList.toggle('hidden', !nextShown);
      if (btn) {
        btn.textContent = nextShown ? '🇻🇳 Ẩn dịch' : '🇻🇳 Dịch đoạn này';
        btn.className = `seg-translate-btn shrink-0 rounded-lg border px-2.5 py-1 text-xs font-semibold transition ${
          nextShown
            ? 'border-brand-300 bg-brand-50 text-brand-800 dark:border-brand-700 dark:bg-brand-900/40 dark:text-brand-300'
            : 'border-slate-200 bg-slate-50 text-slate-600 hover:border-brand-400 hover:text-brand-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300'
        }`;
      }
    }
  }

  // ---------------------------------------------------------------------------
  // Tab 4: 3D Flashcards
  // ---------------------------------------------------------------------------
  function getFilteredFlashcards() {
    const prog = getChapterProgress();
    return appData.fcOrder.filter((card) => {
      if (appData.fcCategory !== 'all' && card.category !== appData.fcCategory) {
        return false;
      }
      const st = prog.flashcards[card.id] || 'unseen';
      if (appData.fcStatusFilter !== 'all' && st !== appData.fcStatusFilter) {
        return false;
      }
      return true;
    });
  }

  function renderFlashcardFilters() {
    const categories = ['all', ...new Set(appData.flashcards.map((c) => c.category))];
    const catEl = document.getElementById('fc-category-filters');
    if (catEl) {
      catEl.innerHTML = categories
        .map((cat) => {
          const label = cat === 'all' ? 'Tất cả chủ đề' : cat;
          const active = appData.fcCategory === cat ? 'is-active' : '';
          return `<button type="button" data-fc-category="${escapeHtml(
            cat
          )}" class="fc-filter-pill ${active}">${escapeHtml(label)}</button>`;
        })
        .join('');
    }

    document.querySelectorAll('[data-fc-status]').forEach((btn) => {
      btn.classList.toggle('is-active', btn.dataset.fcStatus === appData.fcStatusFilter);
    });
  }

  function renderFlashcards() {
    const prog = getChapterProgress();
    const total = appData.flashcards.length;
    const mastered = appData.flashcards.filter((c) => prog.flashcards[c.id] === 'mastered').length;
    const review = appData.flashcards.filter((c) => prog.flashcards[c.id] === 'review').length;
    const unseen = total - mastered - review;

    document.getElementById('fc-mastered-count').textContent = `✅ Đã thuộc: ${mastered}`;
    document.getElementById('fc-review-count').textContent = `🔁 Cần ôn lại: ${review}`;
    document.getElementById('fc-unseen-count').textContent = `⬜ Chưa đánh dấu: ${unseen}`;

    renderFlashcardFilters();

    const deck = getFilteredFlashcards();
    const emptyEl = document.getElementById('fc-empty-state');
    const stageEl = document.getElementById('fc-stage');

    if (deck.length === 0) {
      emptyEl.classList.remove('hidden');
      stageEl.classList.add('hidden');
      return;
    }

    emptyEl.classList.add('hidden');
    stageEl.classList.remove('hidden');

    if (appData.fcIndex >= deck.length) appData.fcIndex = deck.length - 1;
    if (appData.fcIndex < 0) appData.fcIndex = 0;

    const card = deck[appData.fcIndex];
    const status = prog.flashcards[card.id] || 'unseen';

    document.getElementById('fc-counter').textContent = `Thẻ ${appData.fcIndex + 1} / ${deck.length} (ID #${card.id})`;
    document.getElementById('fc-category-badge').textContent = card.category;

    const statusBadge = document.getElementById('fc-current-status-badge');
    if (status === 'mastered') {
      statusBadge.innerHTML =
        '<span class="rounded-full bg-emerald-100 px-2.5 py-0.5 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300">✅ Đã thuộc</span>';
    } else if (status === 'review') {
      statusBadge.innerHTML =
        '<span class="rounded-full bg-amber-100 px-2.5 py-0.5 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300">🔁 Cần ôn lại</span>';
    } else {
      statusBadge.innerHTML =
        '<span class="rounded-full bg-slate-100 px-2.5 py-0.5 text-slate-500 dark:bg-slate-800 dark:text-slate-400">Chưa đánh dấu</span>';
    }

    const frontEl = document.getElementById('fc-front-text');
    const backEl = document.getElementById('fc-back-text');
    frontEl.textContent = card.front;
    backEl.textContent = card.back;
    renderMath(frontEl);
    renderMath(backEl);

    const cardInner = document.getElementById('flashcard-inner');
    cardInner.classList.toggle('is-flipped', appData.fcFlipped);

    document.getElementById('fc-prev-btn').disabled = appData.fcIndex <= 0;
    document.getElementById('fc-next-btn').disabled = appData.fcIndex >= deck.length - 1;

    renderSidebar();
  }

  function markCurrentFlashcard(status) {
    const deck = getFilteredFlashcards();
    if (!deck.length) return;
    const card = deck[appData.fcIndex];
    const prog = getChapterProgress();
    prog.flashcards[card.id] = status;
    saveStore();

    appData.fcFlipped = false;
    const nextDeck = getFilteredFlashcards();
    if (nextDeck.length > 0 && appData.fcIndex < nextDeck.length - 1 && deck.length === nextDeck.length) {
      appData.fcIndex += 1;
    }
    renderFlashcards();
  }

  // ---------------------------------------------------------------------------
  // Tab 5: Practice Quiz
  // ---------------------------------------------------------------------------
  function computeQuizScore() {
    const prog = getChapterProgress();
    let correct = 0;
    let answered = 0;
    for (const q of appData.quizzes) {
      const chosen = prog.quiz.answers[q.id];
      if (chosen) {
        answered += 1;
        if (chosen === q.correct_answer) correct += 1;
      }
    }
    return { correct, answered, total: appData.quizzes.length };
  }

  function persistFinalQuizScoreIfComplete() {
    const { correct, answered, total } = computeQuizScore();
    if (total === 0 || answered < total) return;
    const prog = getChapterProgress();
    prog.quiz.lastScore = correct;
    prog.quiz.total = total;
    if (prog.quiz.bestScore === null || correct > prog.quiz.bestScore) {
      prog.quiz.bestScore = correct;
    }
    prog.quiz.completedAt = new Date().toISOString();
    saveStore();
  }

  function renderQuiz() {
    const total = appData.quizzes.length;
    if (!total) return;

    const prog = getChapterProgress();
    const { correct, answered } = computeQuizScore();

    document.getElementById('quiz-progress-text').textContent = `Câu ${appData.quizIndex + 1} / ${total}`;
    document.getElementById('quiz-live-score').textContent = `Điểm hiện tại: ${correct} / ${answered}`;

    const bestEl = document.getElementById('quiz-best-score');
    if (prog.quiz.bestScore !== null) {
      bestEl.textContent = `🏆 Kỷ lục: ${prog.quiz.bestScore} / ${total}`;
      bestEl.classList.remove('hidden');
    } else {
      bestEl.classList.add('hidden');
    }

    // Navigator pills
    const navEl = document.getElementById('quiz-nav-pills');
    navEl.innerHTML = appData.quizzes
      .map((q, idx) => {
        const chosen = prog.quiz.answers[q.id];
        const isCurrent = !appData.quizShowSummary && idx === appData.quizIndex;
        let cls =
          'border-slate-200 bg-slate-50 text-slate-600 hover:border-brand-400 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300';
        if (chosen) {
          cls =
            chosen === q.correct_answer
              ? 'border-emerald-300 bg-emerald-100 text-emerald-800 dark:border-emerald-700 dark:bg-emerald-950/70 dark:text-emerald-300'
              : 'border-rose-300 bg-rose-100 text-rose-800 dark:border-rose-700 dark:bg-rose-950/70 dark:text-rose-300';
        }
        if (isCurrent) {
          cls += ' ring-2 ring-brand-600 dark:ring-brand-400';
        }
        return `<button type="button" data-quiz-jump="${idx}" class="h-7 w-7 rounded-lg border text-xs font-bold transition ${cls}">${idx + 1}</button>`;
      })
      .join('');

    const qCard = document.getElementById('quiz-question-card');
    const summaryCard = document.getElementById('quiz-summary-card');

    if (appData.quizShowSummary) {
      qCard.classList.add('hidden');
      summaryCard.classList.remove('hidden');
      renderQuizSummary();
      renderSidebar();
      return;
    }

    qCard.classList.remove('hidden');
    summaryCard.classList.add('hidden');

    const q = appData.quizzes[appData.quizIndex];
    const chosen = prog.quiz.answers[q.id] || null;

    const scenEl = document.getElementById('quiz-scenario');
    const qTextEl = document.getElementById('quiz-question-text');
    scenEl.textContent = q.scenario;
    qTextEl.textContent = `Câu ${q.id}: ${q.question}`;
    renderMath(scenEl);
    renderMath(qTextEl);

    // Options
    const optionsEl = document.getElementById('quiz-options');
    optionsEl.innerHTML = ['A', 'B', 'C', 'D']
      .map((key) => {
        const text = q.options[key];
        let btnStyle =
          'border-slate-200 bg-white hover:border-brand-500 hover:bg-brand-50/40 dark:border-slate-700 dark:bg-slate-900/50 dark:hover:border-brand-400 dark:hover:bg-brand-900/20';
        let badgeStyle = 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300';
        let statusTag = '';

        if (chosen) {
          if (key === q.correct_answer) {
            btnStyle =
              'border-emerald-500 bg-emerald-50/80 dark:border-emerald-500 dark:bg-emerald-950/40';
            badgeStyle = 'bg-emerald-600 text-white';
            statusTag =
              '<span class="ml-auto shrink-0 text-xs font-bold text-emerald-700 dark:text-emerald-300">✓ Đáp án đúng</span>';
          } else if (key === chosen) {
            btnStyle =
              'border-rose-500 bg-rose-50/80 dark:border-rose-500 dark:bg-rose-950/40';
            badgeStyle = 'bg-rose-600 text-white';
            statusTag =
              '<span class="ml-auto shrink-0 text-xs font-bold text-rose-700 dark:text-rose-300">✕ Bạn đã chọn</span>';
          } else {
            btnStyle =
              'border-slate-200 bg-slate-50/50 opacity-70 dark:border-slate-800 dark:bg-slate-900/30';
          }
        }

        return `
          <button
            type="button"
            data-quiz-option="${key}"
            ${chosen ? 'disabled' : ''}
            class="flex w-full items-start gap-3 rounded-xl border p-3.5 text-left text-sm transition ${btnStyle}"
          >
            <span class="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-xs font-bold ${badgeStyle}">
              ${key}
            </span>
            <span class="flex-1 leading-relaxed text-slate-800 dark:text-slate-100">${escapeHtml(
              text
            )}</span>
            ${statusTag}
          </button>
        `;
      })
      .join('');
    renderMath(optionsEl);

    // Feedback & Per-Option Explanations
    const feedbackEl = document.getElementById('quiz-feedback');
    const feedbackHeader = document.getElementById('quiz-feedback-header');
    const explanationsEl = document.getElementById('quiz-explanations-list');

    if (chosen) {
      const isRight = chosen === q.correct_answer;
      feedbackEl.classList.remove('hidden');
      feedbackEl.className = `mt-6 rounded-2xl border p-5 ${
        isRight
          ? 'border-emerald-300 bg-emerald-50/60 dark:border-emerald-800 dark:bg-emerald-950/30'
          : 'border-rose-300 bg-rose-50/60 dark:border-rose-800 dark:bg-rose-950/30'
      }`;
      feedbackHeader.innerHTML = isRight
        ? '<span class="text-emerald-700 dark:text-emerald-300">🎉 Chính xác! Phân tích chi tiết từng phương án:</span>'
        : `<span class="text-rose-700 dark:text-rose-300">💡 Chưa chính xác (Đáp án đúng là ${q.correct_answer}). Phân tích chi tiết từng phương án:</span>`;

      explanationsEl.innerHTML = ['A', 'B', 'C', 'D']
        .map((key) => {
          const isKeyCorrect = key === q.correct_answer;
          return `
            <div class="rounded-xl p-2.5 ${
              isKeyCorrect
                ? 'bg-emerald-100/70 text-emerald-950 dark:bg-emerald-900/35 dark:text-emerald-100'
                : 'bg-white/75 text-slate-700 dark:bg-slate-900/60 dark:text-slate-300'
            }">
              <span class="font-bold">${key}.</span> ${escapeHtml(q.explanations[key])}
            </div>
          `;
        })
        .join('');
      renderMath(explanationsEl);
    } else {
      feedbackEl.classList.add('hidden');
    }

    document.getElementById('quiz-prev-btn').disabled = appData.quizIndex <= 0;
    const nextBtn = document.getElementById('quiz-next-btn');
    if (appData.quizIndex === total - 1) {
      nextBtn.textContent =
        answered === total ? '🏆 Xem tổng kết điểm số →' : 'Hoàn thành & Xem tổng kết →';
    } else {
      nextBtn.textContent = 'Câu tiếp theo →';
    }

    renderSidebar();
  }

  function renderQuizSummary() {
    const prog = getChapterProgress();
    const { correct, answered, total } = computeQuizScore();
    const pct = total ? Math.round((correct / total) * 100) : 0;

    let emoji = '💪';
    let msg = 'Bạn nên ôn lại tab Fast Track và Flashcards để nắm chắc các cơ chế sinh học và thuật toán nhé!';
    if (pct >= 90) {
      emoji = '🏆';
      msg = 'Xuất sắc! Bạn đã làm chủ gần như trọn vẹn Chương 1 từ sinh học phân tử đến tối ưu thuật toán.';
    } else if (pct >= 75) {
      emoji = '🎉';
      msg = 'Rất tốt! Kiến thức nền tảng rất vững — chỉ cần xem lại vài tình huống nhỏ bên dưới.';
    } else if (pct >= 50) {
      emoji = '👍';
      msg = 'Khá ổn! Hãy ôn lại các câu sai bên dưới kết hợp với Flashcards để đạt trên 90%.';
    }

    document.getElementById('quiz-summary-emoji').textContent = emoji;
    document.getElementById('quiz-summary-score').textContent = `${correct} / ${total} (${pct}%)`;
    document.getElementById('quiz-summary-msg').textContent = msg;
    document.getElementById('quiz-summary-saved').textContent =
      `Đã lưu vào localStorage • Đã trả lời: ${answered}/${total}` +
      (prog.quiz.bestScore !== null ? ` • Điểm cao nhất: ${prog.quiz.bestScore}/${total}` : '');

    // Wrong / unanswered review list
    const wrongList = appData.quizzes.filter((q) => prog.quiz.answers[q.id] !== q.correct_answer);
    const reviewEl = document.getElementById('quiz-wrong-review');
    if (wrongList.length === 0) {
      reviewEl.innerHTML =
        '<div class="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-center text-sm font-semibold text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">Tuyệt đối 20/20 — Không có câu nào sai!</div>';
    } else {
      reviewEl.innerHTML = `
        <h4 class="mb-3 text-sm font-bold text-slate-700 dark:text-slate-200">
          Các câu cần xem lại (${wrongList.length} câu):
        </h4>
        <div class="space-y-2.5">
          ${wrongList
            .map((q) => {
              const chosen = prog.quiz.answers[q.id];
              return `
                <div class="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs dark:border-slate-800 dark:bg-slate-900/60">
                  <div class="flex items-center justify-between gap-2">
                    <span class="font-bold text-slate-800 dark:text-slate-100">Câu ${q.id}: ${escapeHtml(
                      q.question
                    )}</span>
                    <button type="button" data-quiz-jump="${q.id - 1}" class="shrink-0 font-semibold text-brand-700 hover:underline dark:text-brand-400">
                      Xem lại →
                    </button>
                  </div>
                  <p class="mt-1.5 text-slate-500 dark:text-slate-400">
                    Bạn chọn: <strong class="text-rose-600 dark:text-rose-400">${chosen || 'Chưa trả lời'}</strong>
                    • Đáp án đúng: <strong class="text-emerald-700 dark:text-emerald-400">${q.correct_answer}</strong>
                  </p>
                </div>
              `;
            })
            .join('')}
        </div>
      `;
    }
  }

  // ---------------------------------------------------------------------------
  // Mobile Sidebar Helpers
  // ---------------------------------------------------------------------------
  function openMobileSidebar() {
    document.getElementById('sidebar').classList.remove('-translate-x-full');
    document.getElementById('sidebar-backdrop').classList.remove('hidden');
  }

  function closeMobileSidebar() {
    document.getElementById('sidebar').classList.add('-translate-x-full');
    document.getElementById('sidebar-backdrop').classList.add('hidden');
  }

  // ---------------------------------------------------------------------------
  // Data Loading
  // ---------------------------------------------------------------------------
  async function fetchTextOrThrow(url) {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP ${res.status} khi tải ${url}`);
    return res.text();
  }

  async function fetchJsonOrThrow(url) {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP ${res.status} khi tải ${url}`);
    return res.json();
  }

  async function loadChapterData(chapterId = DEFAULT_CHAPTER_ID) {
    const loadingEl = document.getElementById('loading-state');
    const errorEl = document.getElementById('error-banner');
    const errorMsgEl = document.getElementById('error-banner-msg');

    loadingEl.classList.remove('hidden');
    errorEl.classList.add('hidden');

    try {
      // Load chapter manifest (fallback gracefully if absent)
      try {
        appData.manifest = await fetchJsonOrThrow('./data/chapters.json');
      } catch {
        appData.manifest = {
          bookTitle: 'Bioinformatics Algorithms',
          chapters: [
            {
              id: 'chapter-01',
              number: 1,
              title: 'Where in the Genome Does DNA Replication Begin?',
              path: 'data/chapter-01',
              available: true,
            },
          ],
        };
      }

      const chapter =
        appData.manifest.chapters.find((c) => c.id === chapterId && c.available) ||
        appData.manifest.chapters[0];
      appData.chapter = chapter;
      store.activeChapterId = chapter.id;
      saveStore();

      // Reset transient per-chapter view state when switching chapters
      appData.bilingualLocalOpen.clear();
      appData.bilingualQuery = '';
      appData.fcCategory = 'all';
      appData.fcStatusFilter = 'all';
      appData.fcIndex = 0;
      appData.fcFlipped = false;
      appData.quizIndex = 0;
      appData.quizShowSummary = false;
      const searchBox = document.getElementById('bilingual-search');
      if (searchBox) searchBox.value = '';

      const modHeading = document.getElementById('sidebar-modules-heading');
      if (modHeading) modHeading.textContent = `Các Module — Chương ${chapter.number}`;
      document.getElementById('chapter-badge').textContent = `Chapter ${String(chapter.number).padStart(2, '0')}`;
      document.getElementById('chapter-title').textContent = chapter.title;
      if (chapter.titleVi) {
        document.getElementById('chapter-subtitle').textContent = chapter.titleVi;
      }

      const base = `./${chapter.path}`;
      const [ultraMd, fastMd, bilingual, quizAndCards] = await Promise.all([
        fetchTextOrThrow(`${base}/ultra-fast.md`),
        fetchTextOrThrow(`${base}/fast-track.md`),
        fetchJsonOrThrow(`${base}/bilingual.json`),
        fetchJsonOrThrow(`${base}/quiz-and-cards.json`),
      ]);

      appData.ultraFastMd = ultraMd;
      appData.fastTrackMd = fastMd;
      appData.bilingual = Array.isArray(bilingual) ? bilingual : [];
      appData.flashcards = Array.isArray(quizAndCards.flashcards) ? quizAndCards.flashcards : [];
      appData.quizzes = Array.isArray(quizAndCards.quizzes) ? quizAndCards.quizzes : [];
      appData.fcOrder = [...appData.flashcards];

      await renderMarkdownTabs();
      populateSectionJump();
      renderBilingualList();
      renderFlashcards();
      renderQuiz();

      loadingEl.classList.add('hidden');
      setActiveTab(store.activeTab, false);
    } catch (err) {
      loadingEl.classList.add('hidden');
      errorEl.classList.remove('hidden');
      const isFileProtocol = window.location.protocol === 'file:';
      errorMsgEl.textContent = isFileProtocol
        ? 'Trình duyệt chặn lệnh fetch() khi mở trực tiếp qua giao thức file://. Hãy chạy một HTTP server cục bộ tại thư mục dự án:'
        : `Chi tiết lỗi: ${err && err.message ? err.message : String(err)}. Hãy chạy một HTTP server cục bộ tại thư mục dự án:`;
    }
  }

  // ---------------------------------------------------------------------------
  // Event Wiring
  // ---------------------------------------------------------------------------
  function bindEvents() {
    // Sidebar mobile open/close
    document.getElementById('open-sidebar-btn').addEventListener('click', openMobileSidebar);
    document.getElementById('close-sidebar-btn').addEventListener('click', closeMobileSidebar);
    document.getElementById('sidebar-backdrop').addEventListener('click', closeMobileSidebar);

    // Top tab bar
    document.getElementById('tab-bar').addEventListener('click', (e) => {
      const btn = e.target.closest('[data-tab]');
      if (btn) setActiveTab(btn.dataset.tab);
    });

    // Sidebar module navigation & chapter switching
    document.getElementById('sidebar').addEventListener('click', (e) => {
      const modBtn = e.target.closest('[data-sidebar-tab]');
      if (modBtn) {
        setActiveTab(modBtn.dataset.sidebarTab);
        return;
      }
      const chBtn = e.target.closest('[data-chapter-id]');
      if (chBtn && chBtn.dataset.chapterId !== store.activeChapterId) {
        loadChapterData(chBtn.dataset.chapterId);
      }
    });

    // Cross-tab navigation buttons
    document.getElementById('main-stage').addEventListener('click', (e) => {
      const gotoBtn = e.target.closest('[data-goto-tab]');
      if (gotoBtn) {
        setActiveTab(gotoBtn.dataset.gotoTab);
        return;
      }

      // Reading module completion toggle
      const compBtn = e.target.closest('[data-complete-module]');
      if (compBtn) {
        const mod = compBtn.dataset.completeModule;
        const prog = getChapterProgress();
        prog.completedReads[mod] = !prog.completedReads[mod];
        saveStore();
        renderSidebar();
        return;
      }

      // Bilingual per-paragraph translate toggle
      const segBtn = e.target.closest('[data-toggle-seg]');
      if (segBtn) {
        toggleSingleSegment(Number(segBtn.dataset.toggleSeg));
        return;
      }

      // Bilingual key_terms quick filter
      const termBtn = e.target.closest('[data-term-filter]');
      if (termBtn) {
        const term = termBtn.dataset.termFilter;
        const searchInput = document.getElementById('bilingual-search');
        searchInput.value = term;
        appData.bilingualQuery = term;
        renderBilingualList();
        return;
      }

      // Flashcard category filter
      const fcCatBtn = e.target.closest('[data-fc-category]');
      if (fcCatBtn) {
        appData.fcCategory = fcCatBtn.dataset.fcCategory;
        appData.fcIndex = 0;
        appData.fcFlipped = false;
        renderFlashcards();
        return;
      }

      // Flashcard status filter
      const fcStBtn = e.target.closest('[data-fc-status]');
      if (fcStBtn) {
        appData.fcStatusFilter = fcStBtn.dataset.fcStatus;
        appData.fcIndex = 0;
        appData.fcFlipped = false;
        renderFlashcards();
        return;
      }

      // Quiz option selection
      const optBtn = e.target.closest('[data-quiz-option]');
      if (optBtn && !optBtn.disabled) {
        const q = appData.quizzes[appData.quizIndex];
        const prog = getChapterProgress();
        if (!prog.quiz.answers[q.id]) {
          prog.quiz.answers[q.id] = optBtn.dataset.quizOption;
          saveStore();
          persistFinalQuizScoreIfComplete();
          renderQuiz();
        }
        return;
      }

      // Quiz navigator jump
      const jumpBtn = e.target.closest('[data-quiz-jump]');
      if (jumpBtn) {
        appData.quizIndex = Number(jumpBtn.dataset.quizJump);
        appData.quizShowSummary = false;
        renderQuiz();
      }
    });

    // Global bilingual toggle
    document.getElementById('toggle-all-bilingual-btn').addEventListener('click', () => {
      store.bilingualGlobal = !store.bilingualGlobal;
      appData.bilingualLocalOpen.clear();
      saveStore();
      renderBilingualList();
    });

    // Bilingual search (debounced)
    let searchTimer = null;
    document.getElementById('bilingual-search').addEventListener('input', (e) => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        appData.bilingualQuery = e.target.value || '';
        renderBilingualList();
      }, 160);
    });

    // Bilingual jump-to-section
    document.getElementById('bilingual-section-jump').addEventListener('change', (e) => {
      const segId = e.target.value;
      if (!segId) return;
      if (appData.bilingualQuery) {
        appData.bilingualQuery = '';
        document.getElementById('bilingual-search').value = '';
        renderBilingualList();
      }
      const target = document.getElementById(`bilingual-seg-${segId}`);
      if (target) {
        target.scrollIntoView({ behavior: 'smooth', block: 'center' });
        target.classList.add('ring-2', 'ring-brand-500');
        setTimeout(() => target.classList.remove('ring-2', 'ring-brand-500'), 1400);
      }
      e.target.value = '';
    });

    // Flashcards flip & controls
    const flipScene = document.getElementById('flashcard-scene');
    const toggleFlip = () => {
      appData.fcFlipped = !appData.fcFlipped;
      document.getElementById('flashcard-inner').classList.toggle('is-flipped', appData.fcFlipped);
    };
    flipScene.addEventListener('click', toggleFlip);
    flipScene.addEventListener('keydown', (e) => {
      if (e.code === 'Space' || e.code === 'Enter') {
        e.preventDefault();
        toggleFlip();
      }
    });

    document.getElementById('fc-prev-btn').addEventListener('click', () => {
      if (appData.fcIndex > 0) {
        appData.fcIndex -= 1;
        appData.fcFlipped = false;
        renderFlashcards();
      }
    });

    document.getElementById('fc-next-btn').addEventListener('click', () => {
      const deck = getFilteredFlashcards();
      if (appData.fcIndex < deck.length - 1) {
        appData.fcIndex += 1;
        appData.fcFlipped = false;
        renderFlashcards();
      }
    });

    document.getElementById('fc-mark-mastered-btn').addEventListener('click', () => {
      markCurrentFlashcard('mastered');
    });
    document.getElementById('fc-mark-review-btn').addEventListener('click', () => {
      markCurrentFlashcard('review');
    });

    document.getElementById('fc-shuffle-btn').addEventListener('click', () => {
      const arr = [...appData.fcOrder];
      for (let i = arr.length - 1; i > 0; i -= 1) {
        const j = Math.floor(Math.random() * (i + 1));
        [arr[i], arr[j]] = [arr[j], arr[i]];
      }
      appData.fcOrder = arr;
      appData.fcIndex = 0;
      appData.fcFlipped = false;
      renderFlashcards();
    });

    document.getElementById('fc-reset-btn').addEventListener('click', () => {
      if (!window.confirm('Đặt lại trạng thái Đã thuộc / Cần ôn lại cho toàn bộ 20 thẻ Flashcards?')) {
        return;
      }
      const prog = getChapterProgress();
      prog.flashcards = {};
      saveStore();
      appData.fcOrder = [...appData.flashcards];
      appData.fcIndex = 0;
      appData.fcFlipped = false;
      renderFlashcards();
    });

    document.getElementById('fc-clear-filter-btn').addEventListener('click', () => {
      appData.fcCategory = 'all';
      appData.fcStatusFilter = 'all';
      appData.fcIndex = 0;
      appData.fcFlipped = false;
      renderFlashcards();
    });

    // Global keyboard shortcuts when Flashcards tab is active
    document.addEventListener('keydown', (e) => {
      if (store.activeTab !== 'flashcards') return;
      const tag = (e.target && e.target.tagName) || '';
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.code === 'Space' && e.target !== flipScene) {
        e.preventDefault();
        toggleFlip();
      } else if (e.code === 'ArrowRight') {
        document.getElementById('fc-next-btn').click();
      } else if (e.code === 'ArrowLeft') {
        document.getElementById('fc-prev-btn').click();
      }
    });

    // Quiz navigation & restart
    document.getElementById('quiz-prev-btn').addEventListener('click', () => {
      if (appData.quizIndex > 0) {
        appData.quizIndex -= 1;
        renderQuiz();
      }
    });

    document.getElementById('quiz-next-btn').addEventListener('click', () => {
      if (appData.quizIndex < appData.quizzes.length - 1) {
        appData.quizIndex += 1;
        renderQuiz();
      } else {
        persistFinalQuizScoreIfComplete();
        appData.quizShowSummary = true;
        renderQuiz();
      }
    });

    const restartQuiz = () => {
      const prog = getChapterProgress();
      prog.quiz.answers = {};
      saveStore();
      appData.quizIndex = 0;
      appData.quizShowSummary = false;
      renderQuiz();
    };
    document.getElementById('quiz-restart-btn').addEventListener('click', restartQuiz);
    document.getElementById('quiz-summary-retry-btn').addEventListener('click', restartQuiz);

    // Theme toggle
    document.getElementById('theme-toggle-btn').addEventListener('click', () => {
      store.theme = store.theme === 'dark' ? 'light' : 'dark';
      saveStore();
      applyTheme(true);
    });

    // Font size controls
    document.getElementById('font-dec-btn').addEventListener('click', () => {
      store.fontSize = Math.max(13, store.fontSize - 1);
      saveStore();
      applyFontSize();
    });
    document.getElementById('font-reset-btn').addEventListener('click', () => {
      store.fontSize = 16;
      saveStore();
      applyFontSize();
    });
    document.getElementById('font-inc-btn').addEventListener('click', () => {
      store.fontSize = Math.min(22, store.fontSize + 1);
      saveStore();
      applyFontSize();
    });

    // Reset all chapter progress
    document.getElementById('reset-progress-btn').addEventListener('click', () => {
      if (!window.confirm('Bạn có chắc muốn xóa toàn bộ tiến độ đọc, Flashcards và điểm Quiz của Chương 1?')) {
        return;
      }
      store.chapters[store.activeChapterId] = defaultChapterProgress();
      saveStore();
      appData.fcIndex = 0;
      appData.fcFlipped = false;
      appData.quizIndex = 0;
      appData.quizShowSummary = false;
      renderFlashcards();
      renderQuiz();
      renderSidebar();
    });
  }

  // ---------------------------------------------------------------------------
  // Bootstrap
  // ---------------------------------------------------------------------------
  document.addEventListener('DOMContentLoaded', () => {
    configureMarked();
    applyTheme(false);
    applyFontSize();
    bindEvents();
    loadChapterData(store.activeChapterId);
  });
})();
