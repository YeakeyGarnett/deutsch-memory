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
const STORAGE_KEY = "deutsch_memory_v1";

// 合并词库（去重）
const _raw = [...W1, ...W2, ...W3, ...W4, ...W5, ...W6, ...W7, ...W8, ...W9, ...W10];
const _seen = new Set();
const ALL_WORDS = _raw.filter(w => {
  const key = w.de.toLowerCase();
  if (_seen.has(key)) return false;
  _seen.add(key);
  return true;
});

// 状态
let state = {
  progress: {},   // { wordIndex: { level, nextReview, lastReview } }
  todayCount: 0,
  todayDate: "",
  settings: { deRepeat: 10, zhRepeat: 10, newPerSession: 20, autoPlay: true, speed: 1 }
};

let currentWordIdx = null;
let isPlaying = false;
let playGeneration = 0; // 每次播放递增，旧的自动失效
let currentUtterance = null;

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

function markWord(known) {
  if (currentWordIdx === null) return;
  stopPlayback();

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
  showNextWord(true); // 传 true 表示用户主动点击，触发自动播放
}

function skipWord() {
  stopPlayback();
  showNextWord(true);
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
  return de.replace(/^(der|die|das|sich)\s+/i, '').trim();
}

async function playWordSequence(wordIdx) {
  const gen = ++playGeneration; // 领取新一代，旧的全部失效
  const word = ALL_WORDS[wordIdx];
  const deSpeak = getDETTSText(word.de);
  const zhSpeak = getTTSText(word.zh);
  const deRepeat = state.settings.deRepeat;
  const zhRepeat = state.settings.zhRepeat;
  const speed = state.settings.speed;
  const gap = 80; // 每次重复之间的间隔

  isPlaying = true;
  updatePlayButton();

  // 德语连珠炮
  for (let i = 0; i < deRepeat; i++) {
    if (gen !== playGeneration) return;
    updatePlayStatus(`🇩🇪 ${deSpeak} ${i + 1}/${deRepeat}`);
    await speak(deSpeak, 'de-DE', speed, gen);
    if (gen !== playGeneration) return;
    await sleep(gap);
  }

  if (gen !== playGeneration) return;
  await sleep(300);

  // 中文连珠炮
  for (let i = 0; i < zhRepeat; i++) {
    if (gen !== playGeneration) return;
    updatePlayStatus(`🇨🇳 ${zhSpeak} ${i + 1}/${zhRepeat}`);
    await speak(zhSpeak, 'zh-CN', speed, gen);
    if (gen !== playGeneration) return;
    await sleep(gap);
  }

  // 只有当前代才更新状态
  if (gen === playGeneration) {
    isPlaying = false;
    updatePlayButton();
    updatePlayStatus("✅ 播完了，按 🔁 重播 或 下一个 →");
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
  currentWordIdx = idx;

  if (idx === null) {
    showEmptyState();
    return;
  }

  const word = ALL_WORDS[idx];
  const p = getWordProgress(idx);

  document.getElementById('wordDE').textContent = word.de;
  document.getElementById('wordZH').textContent = word.zh;
  document.getElementById('wordArticle').textContent = word.pos === 'n' ? '' : `[${word.pos}]`;
  document.getElementById('wordLevel').textContent = p.level;
  document.getElementById('intervalText').textContent = INTERVAL_LABELS[p.level];
  updatePlayStatus("");
  updateStats();

  // 只在用户按"下一个"时自动播放一次，播完就停
  if (autoPlayOnce && state.settings.autoPlay) {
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
    document.getElementById('zhRepeat').value = state.settings.zhRepeat;
    document.getElementById('newPerSession').value = state.settings.newPerSession;
    document.getElementById('deRepeatVal').textContent = state.settings.deRepeat;
    document.getElementById('zhRepeatVal').textContent = state.settings.zhRepeat;
    document.getElementById('newPerSessionVal').textContent = state.settings.newPerSession;
    updateAutoPlayBtn();
  }
}

function updateSettings() {
  state.settings.deRepeat = parseInt(document.getElementById('deRepeat').value);
  state.settings.zhRepeat = parseInt(document.getElementById('zhRepeat').value);
  state.settings.newPerSession = parseInt(document.getElementById('newPerSession').value);
  document.getElementById('deRepeatVal').textContent = state.settings.deRepeat;
  document.getElementById('zhRepeatVal').textContent = state.settings.zhRepeat;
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
    case 'ArrowRight': case 'j': markWord(true); break;
    case 'ArrowLeft': case 'f': markWord(false); break;
    case 'ArrowDown': case 's': skipWord(); break;
    case 'r': replayWord(); break;
  }
});

// === 启动 ===
loadState();
showNextWord(true); // 首次加载自动播放第一个词
