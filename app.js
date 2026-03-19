// === 德语病毒记忆 - 核心逻辑 ===

// 艾宾浩斯间隔（毫秒）
const INTERVALS = [
  0,                    // Lv0: 新词，立即复习
  20 * 60 * 1000,       // Lv1: 20分钟
  60 * 60 * 1000,       // Lv2: 1小时
  9 * 60 * 60 * 1000,   // Lv3: 9小时
  24 * 60 * 60 * 1000,  // Lv4: 1天
  2 * 24 * 60 * 60 * 1000,  // Lv5: 2天
  6 * 24 * 60 * 60 * 1000,  // Lv6: 6天
  31 * 24 * 60 * 60 * 1000, // Lv7: 31天（已掌握）
];

const INTERVAL_LABELS = ["新词","20分钟","1小时","9小时","1天","2天","6天","已掌握"];
const EXAMPLE_REPEAT = 3;
const SELECTED_LEVEL_KEY = "deutsch_memory_selected_level";
const ARTICLE_PREFIX_RE = /^(?:der\/die|die\/der|der\/das|das\/der|die\/das|das\/die|der|die|das)\s+/i;

const LEVEL_META = {
  A2: { label: "A2", storageKey: "deutsch_memory_v1", title: "Deutsch A2" },
  B1: { label: "B1", storageKey: "deutsch_memory_b1_v1", title: "Deutsch B1" },
  B2: { label: "B2", storageKey: "deutsch_memory_b2_v1", title: "Deutsch B2" },
  C1: { label: "C1", storageKey: "deutsch_memory_c1_v1", title: "Deutsch C1" }
};

let CURRENT_LEVEL = getSelectedLevel();
let STORAGE_KEY = LEVEL_META[CURRENT_LEVEL].storageKey;

// 合并词库（去重）
const LEVEL_DECKS = {
  A2: [...W1, ...W2, ...W3, ...W4, ...W5, ...W6, ...W7, ...W8, ...W9, ...W10],
  B1: typeof WB1 !== 'undefined' ? WB1 : [],
  B2: typeof WB2 !== 'undefined' ? WB2 : [],
  C1: typeof WC1 !== 'undefined' ? WC1 : []
};

const ALL_WORDS = dedupeWords(LEVEL_DECKS[CURRENT_LEVEL] || []);

// 状态
let state = {
  progress: {},   // { wordIndex: { level, nextReview, lastReview } }
  todayCount: 0,
  todayDate: "",
  settings: { deRepeat: 10, pairRepeat: 5, newPerSession: 20, autoPlay: true, speed: 1 }
};

let currentWordIdx = null;
let isPlaying = false;
let playGeneration = 0; // 每次播放递增，旧的自动失效
let currentUtterance = null;
let sessionHistory = [];
let historyCursor = -1;

function getSelectedLevel() {
  const queryLevel = new URLSearchParams(window.location.search).get("level");
  const savedLevel = localStorage.getItem(SELECTED_LEVEL_KEY);
  const level = queryLevel || savedLevel || "A2";
  if (!LEVEL_META[level]) return "A2";
  localStorage.setItem(SELECTED_LEVEL_KEY, level);
  return level;
}

function dedupeWords(words) {
  const seen = new Set();
  return words.filter((word) => {
    const key = word.de.toLowerCase();
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

function openLevels() {
  window.location.href = "./levels.html";
}

function switchLevel(level) {
  if (!LEVEL_META[level]) return;
  localStorage.setItem(SELECTED_LEVEL_KEY, level);
  window.location.href = `./index.html?level=${level}`;
}

function isBrowsingHistory() {
  return historyCursor > -1 && historyCursor < sessionHistory.length - 1;
}

// === 存储 ===
function saveState() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
}

function loadState() {
  const raw = localStorage.getItem(STORAGE_KEY);
  if (raw) {
    const saved = JSON.parse(raw);
    state = { ...state, ...saved, settings: { ...state.settings, ...(saved.settings || {}) } };
  }
  state.settings.deRepeat = clampInt(state.settings.deRepeat, 3, 20, 10);
  state.settings.pairRepeat = clampInt(state.settings.pairRepeat, 1, 10, 5);
  state.settings.newPerSession = clampInt(state.settings.newPerSession, 5, 50, 20);
  state.settings.speed = typeof state.settings.speed === 'number' ? state.settings.speed : 1;

  // 检查日期重置今日计数
  const today = new Date().toISOString().slice(0, 10);
  if (state.todayDate !== today) {
    state.todayCount = 0;
    state.todayDate = today;
  }
}

// === 艾宾浩斯调度 ===
function getWordProgress(idx) {
  return state.progress[idx] || { level: 0, nextReview: 0, lastReview: 0 };
}

function getDueWords() {
  const now = Date.now();
  const due = [];
  for (let i = 0; i < ALL_WORDS.length; i++) {
    const p = state.progress[i];
    if (p && p.level > 0 && p.level < 7 && p.nextReview <= now) {
      due.push({ idx: i, priority: now - p.nextReview }); // 越久没复习优先级越高
    }
  }
  due.sort((a, b) => b.priority - a.priority);
  return due.map(d => d.idx);
}

function getNewWords() {
  const newW = [];
  for (let i = 0; i < ALL_WORDS.length; i++) {
    if (!state.progress[i] || state.progress[i].level === 0) {
      newW.push(i);
    }
  }
  return newW;
}

function getLearnedCount() {
  let count = 0;
  for (const key in state.progress) {
    if (state.progress[key].level > 0) count++;
  }
  return count;
}

function getMasteredCount() {
  let count = 0;
  for (const key in state.progress) {
    if (state.progress[key].level >= 7) count++;
  }
  return count;
}

function pickNextWord() {
  // 优先：到期需要复习的词
  const due = getDueWords();
  if (due.length > 0) return due[0];

  // 其次：新词（限制每次学习数量）
  const newWords = getNewWords();
  if (newWords.length > 0) return newWords[0];

  return null; // 全部完成
}

function markWord(known, options = {}) {
  if (currentWordIdx === null) return;
  const { autoAdvance = false } = options;
  if (!autoAdvance) {
    stopPlayback();
  }

  const p = getWordProgress(currentWordIdx);
  const now = Date.now();

  if (known) {
    p.level = Math.min(p.level + 1, 7);
  } else {
    p.level = 1; // 重置到 Lv1，不是 Lv0，表示"见过但没记住"
  }

  p.lastReview = now;
  p.nextReview = now + INTERVALS[p.level];
  state.progress[currentWordIdx] = p;
  state.todayCount++;
  saveState();
  showNextWord(state.settings.autoPlay);
}

function skipWord() {
  stopPlayback();
  showNextWord(true);
}

function showPreviousWord() {
  if (historyCursor <= 0) return;
  stopPlayback();
  historyCursor -= 1;
  showWordByIndex(sessionHistory[historyCursor], { autoPlayOnce: true, historyNavigation: true });
}

// === TTS 播放 ===
function speak(text, lang, rate, gen) {
  return new Promise((resolve) => {
    if (gen !== playGeneration) { resolve(); return; }
    const u = new SpeechSynthesisUtterance(text);
    u.lang = lang;
    u.rate = rate || state.settings.speed;
    u.onend = () => resolve();
    u.onerror = () => resolve();
    currentUtterance = u;
    speechSynthesis.speak(u);
  });
}

// 提取 TTS 用的文本：只取第一个释义（/ 或 ( 之前的部分）
function getTTSText(zh) {
  return zh.split(/[\/\(（]/)[0].trim();
}

// 提取德语 TTS 文本：去掉冠词 der/die/das
function getDETTSText(de) {
  return de.replace(/^(?:der\/die|die\/der|der\/das|das\/der|die\/das|das\/die|der|die|das|sich)\s+/i, '').trim();
}

function clampInt(value, min, max, fallback) {
  const parsed = parseInt(value, 10);
  if (Number.isNaN(parsed)) return fallback;
  return Math.min(max, Math.max(min, parsed));
}

function hasExample(word) {
  return Boolean(word.example_de && word.example_zh);
}

function renderExample(word) {
  const block = document.getElementById('exampleBlock');
  const exampleDE = document.getElementById('wordExampleDE');
  const exampleZH = document.getElementById('wordExampleZH');
  if (!block || !exampleDE || !exampleZH) return;

  if (hasExample(word)) {
    exampleDE.textContent = word.example_de;
    exampleZH.textContent = word.example_zh;
    block.classList.remove('hidden');
  } else {
    exampleDE.textContent = "";
    exampleZH.textContent = "";
    block.classList.add('hidden');
  }
}

function formatWordMeta(word) {
  if (!word.pos) return '';
  if (word.pos === 'n') {
    return ARTICLE_PREFIX_RE.test(word.de) ? '' : '[n]';
  }
  return `[${word.pos}]`;
}

async function playWordSequence(wordIdx) {
  const gen = ++playGeneration; // 领取新一代，旧的全部失效
  const word = ALL_WORDS[wordIdx];
  const deSpeak = getDETTSText(word.de);
  const zhSpeak = getTTSText(word.zh);
  const deRepeat = state.settings.deRepeat;
  const pairRepeat = state.settings.pairRepeat;
  const speed = state.settings.speed;
  const gap = 120;
  const hasWordExample = hasExample(word);

  isPlaying = true;
  updatePlayButton();

  // 单词先连读，先把声音灌进去
  for (let i = 0; i < deRepeat; i++) {
    if (gen !== playGeneration) return;
    updatePlayStatus(`🇩🇪 ${deSpeak} ${i + 1}/${deRepeat}`);
    await speak(deSpeak, 'de-DE', speed, gen);
    if (gen !== playGeneration) return;
    await sleep(gap);
  }

  if (gen !== playGeneration) return;
  await sleep(300);

  // 再做德中交替，把发音和意思绑起来
  for (let i = 0; i < pairRepeat; i++) {
    if (gen !== playGeneration) return;
    updatePlayStatus(`🇩🇪🇨🇳 锚定 ${i + 1}/${pairRepeat}`);
    await speak(deSpeak, 'de-DE', speed, gen);
    if (gen !== playGeneration) return;
    await sleep(gap);
    await speak(zhSpeak, 'zh-CN', speed, gen);
    if (gen !== playGeneration) return;
    await sleep(gap);
  }

  if (hasWordExample) {
    await sleep(320);

    for (let i = 0; i < EXAMPLE_REPEAT; i++) {
      if (gen !== playGeneration) return;
      updatePlayStatus(`📝 例句 ${i + 1}/${EXAMPLE_REPEAT}`);
      await speak(word.example_de, 'de-DE', Math.max(0.8, speed * 0.95), gen);
      if (gen !== playGeneration) return;
      await sleep(220);
    }
  }

  // 只有当前代才更新状态
  if (gen === playGeneration) {
    isPlaying = false;
    updatePlayButton();
    if (state.settings.autoPlay && !isBrowsingHistory()) {
      updatePlayStatus("⏭ 自动切到下一个...");
      setTimeout(() => {
        if (gen === playGeneration && currentWordIdx === wordIdx) {
          markWord(true, { autoAdvance: true });
        }
      }, 420);
      return;
    }
    updatePlayStatus("✅ 播完了，按 🔁 重播整套 或 下一个 →");
  }
}

function stopPlayback() {
  playGeneration++; // 让所有正在跑的 async 循环立刻失效
  speechSynthesis.cancel();
  isPlaying = false;
  updatePlayButton();
  updatePlayStatus("");
}

function togglePlay() {
  if (currentWordIdx === null) return;
  if (isPlaying) {
    stopPlayback();
  } else {
    playWordSequence(currentWordIdx);
  }
}

function replayWord() {
  if (currentWordIdx === null) return;
  stopPlayback();
  setTimeout(() => playWordSequence(currentWordIdx), 50);
}

function changeSpeed() {
  const speeds = [0.7, 0.85, 1, 1.2, 1.5];
  const labels = ["0.7x", "0.85x", "1x", "1.2x", "1.5x"];
  let idx = speeds.indexOf(state.settings.speed);
  idx = (idx + 1) % speeds.length;
  state.settings.speed = speeds[idx];
  document.getElementById('speedLabel').textContent = labels[idx];
  saveState();
}

function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

// === UI ===
function showNextWord(autoPlayOnce) {
  const idx = pickNextWord();
  if (idx === null) {
    showEmptyState();
    return;
  }

  if (historyCursor < sessionHistory.length - 1) {
    sessionHistory = sessionHistory.slice(0, historyCursor + 1);
  }
  if (sessionHistory[sessionHistory.length - 1] !== idx) {
    sessionHistory.push(idx);
  }
  historyCursor = sessionHistory.length - 1;
  showWordByIndex(idx, { autoPlayOnce });
}

function showWordByIndex(idx, options = {}) {
  const { autoPlayOnce = false, historyNavigation = false } = options;
  currentWordIdx = idx;

  const word = ALL_WORDS[idx];
  const p = getWordProgress(idx);

  document.getElementById('wordDE').textContent = word.de;
  document.getElementById('wordZH').textContent = word.zh;
  document.getElementById('wordArticle').textContent = formatWordMeta(word);
  document.getElementById('wordLevel').textContent = p.level;
  document.getElementById('intervalText').textContent = INTERVAL_LABELS[p.level];
  renderExample(word);
  updatePlayStatus("");
  updateStats();
  updatePrevButton();

  // 只在用户按"下一个"时自动播放一次，播完就停
  if (autoPlayOnce && (state.settings.autoPlay || historyNavigation)) {
    setTimeout(() => playWordSequence(idx), 300);
  }
}

function showEmptyState() {
  const area = document.getElementById('cardArea');
  area.innerHTML = `
    <div class="empty-state">
      <h2>🎉 太强了</h2>
      <p>当前没有需要复习的单词</p>
      <p>已学 ${getLearnedCount()} 个 · 已掌握 ${getMasteredCount()} 个</p>
      <p style="margin-top:12px;color:#555;">下一个复习时间到了会自动出现</p>
      <button onclick="location.reload()">刷新检查</button>
    </div>
  `;
}

function updateStats() {
  const due = getDueWords().length;
  const learned = getLearnedCount();
  document.getElementById('todayCount').textContent = state.todayCount;
  document.getElementById('learnedCount').textContent = learned;
  document.getElementById('totalCount').textContent = ALL_WORDS.length;
  document.getElementById('dueCount').textContent = due;
  document.getElementById('progressFill').style.width = `${(learned / ALL_WORDS.length) * 100}%`;
}

function updatePrevButton() {
  const btn = document.getElementById('btnPrev');
  if (!btn) return;
  btn.disabled = historyCursor <= 0;
}

function updatePlayButton() {
  const btn = document.getElementById('btnPlay');
  if (isPlaying) {
    btn.textContent = '⏸';
    btn.classList.add('playing');
  } else {
    btn.textContent = '▶';
    btn.classList.remove('playing');
  }
}

function updatePlayStatus(text) {
  const el = document.getElementById('playStatus');
  el.textContent = text;
  el.classList.toggle('playing', isPlaying);
}

// === 设置 ===
function toggleSettings() {
  const overlay = document.getElementById('settingsOverlay');
  overlay.classList.toggle('show');
  if (overlay.classList.contains('show')) {
    document.getElementById('deRepeat').value = state.settings.deRepeat;
    document.getElementById('pairRepeat').value = state.settings.pairRepeat;
    document.getElementById('newPerSession').value = state.settings.newPerSession;
    document.getElementById('deRepeatVal').textContent = state.settings.deRepeat;
    document.getElementById('pairRepeatVal').textContent = state.settings.pairRepeat;
    document.getElementById('newPerSessionVal').textContent = state.settings.newPerSession;
    updateAutoPlayBtn();
  }
}

function updateSettings() {
  state.settings.deRepeat = parseInt(document.getElementById('deRepeat').value);
  state.settings.pairRepeat = parseInt(document.getElementById('pairRepeat').value);
  state.settings.newPerSession = parseInt(document.getElementById('newPerSession').value);
  document.getElementById('deRepeatVal').textContent = state.settings.deRepeat;
  document.getElementById('pairRepeatVal').textContent = state.settings.pairRepeat;
  document.getElementById('newPerSessionVal').textContent = state.settings.newPerSession;
  saveState();
}

function toggleAutoPlay() {
  state.settings.autoPlay = !state.settings.autoPlay;
  updateAutoPlayBtn();
  saveState();
}

function updateAutoPlayBtn() {
  const btn = document.getElementById('autoPlayBtn');
  btn.textContent = state.settings.autoPlay ? '开' : '关';
  btn.style.borderColor = state.settings.autoPlay ? '#4ecdc4' : '#333';
  btn.style.color = state.settings.autoPlay ? '#4ecdc4' : '#aaa';
}

function initLevelUI() {
  const btn = document.getElementById('levelBtn');
  if (btn) {
    btn.textContent = CURRENT_LEVEL;
    btn.title = `当前词库等级：${CURRENT_LEVEL}`;
  }
  document.querySelectorAll('[data-switch-level]').forEach((levelBtn) => {
    levelBtn.classList.toggle('active', levelBtn.dataset.switchLevel === CURRENT_LEVEL);
  });
  document.title = `德语病毒记忆 | ${LEVEL_META[CURRENT_LEVEL].title}`;
}

function resetProgress() {
  if (confirm('确定要重置所有进度吗？这个操作不可撤销。')) {
    localStorage.removeItem(STORAGE_KEY);
    location.reload();
  }
}

// === 键盘快捷键 ===
document.addEventListener('keydown', (e) => {
  if (document.getElementById('settingsOverlay').classList.contains('show')) return;
  switch(e.key) {
    case ' ':
    case 'Enter': e.preventDefault(); togglePlay(); break;
    case 'ArrowUp': case 'a': showPreviousWord(); break;
    case 'ArrowRight': case 'j': markWord(true); break;
    case 'ArrowLeft': case 'f': markWord(false); break;
    case 'ArrowDown': case 's': skipWord(); break;
    case 'r': replayWord(); break;
  }
});

// === 启动 ===
loadState();
initLevelUI();
showNextWord(true); // 首次加载自动播放第一个词
