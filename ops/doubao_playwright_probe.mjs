import { promises as fs } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const workspaceRoot = path.resolve(__dirname, '..');
const require = createRequire(import.meta.url);

function normalizeText(value) {
  return String(value ?? '').trim();
}

function parseArgs(argv) {
  const args = {};
  for (let index = 2; index < argv.length; index += 1) {
    const current = argv[index];
    if (!current.startsWith('--')) continue;
    const key = current.slice(2);
    const next = argv[index + 1];
    if (!next || next.startsWith('--')) {
      args[key] = '1';
      continue;
    }
    args[key] = next;
    index += 1;
  }
  return args;
}

function safeJsonStringify(value) {
  try {
    return JSON.stringify(value, null, 2);
  } catch (error) {
    return JSON.stringify({ error: error instanceof Error ? error.message : String(error) });
  }
}

function asRecord(value) {
  return value && typeof value === 'object' && !Array.isArray(value) ? value : undefined;
}

function parseBooleanEnv(value, defaultValue) {
  if (value === undefined || value === null || value === '') return defaultValue;
  const normalized = String(value).trim().toLowerCase();
  if (['1', 'true', 'yes', 'y', 'on'].includes(normalized)) return true;
  if (['0', 'false', 'no', 'n', 'off'].includes(normalized)) return false;
  return defaultValue;
}

function parseNumberEnv(value, defaultValue) {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : defaultValue;
}

function parsePositiveNumber(value, defaultValue) {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : defaultValue;
}

async function withSoftTimeout(promise, timeoutMs, fallbackValue) {
  let timer;
  try {
    return await Promise.race([
      Promise.resolve(promise).catch(() => fallbackValue),
      new Promise((resolve) => {
        timer = setTimeout(() => resolve(fallbackValue), timeoutMs);
      }),
    ]);
  } finally {
    if (timer) clearTimeout(timer);
  }
}

function resolvePathIfPresent(value) {
  if (!normalizeText(value)) return undefined;
  return path.resolve(normalizeText(value));
}

async function fileExists(filePath) {
  if (!filePath) return false;
  try {
    await fs.access(filePath);
    return true;
  } catch {
    return false;
  }
}

function defaultArtifactsDir() {
  return path.resolve(workspaceRoot, 'output', 'playwright');
}

function defaultConfigCandidates() {
  return [
    resolvePathIfPresent(process.env.GEO_EFFECT_PLAYWRIGHT_CONFIG_PATH),
    path.resolve(workspaceRoot, 'ops', 'effect_playwright.platforms.json'),
    path.resolve(workspaceRoot, 'ops', 'effect_playwright.platforms.example.json'),
  ].filter(Boolean);
}

const BUILTIN_PLATFORMS = {
  doubao: {
    entryUrl: 'https://www.doubao.com/chat/',
    promptSelectors: ['textarea', '[contenteditable="true"]'],
    sendSelectors: [
      'button[type="submit"]',
      '[data-testid="send-button"]',
      'button:has-text("发送")',
      'button[class*="send-msg-btn-bg"]',
      'button[class*="send-msg"]',
    ],
    responseSelectors: ['.markdown-body', '[data-testid="message-content"]', '[class*="message-content"]'],
    referenceItemSelectors: ['.reference-item', '[class*="reference-item"]'],
    referenceTitleSelectors: ['.ref-title', 'a'],
    referenceUrlSelectors: ['a[href]'],
    referenceUrlAttribute: 'href',
    referenceMediaSelectors: ['.ref-source', '[class*="source"]'],
    thoughtSelectors: ['[class*="thought"]', '[class*="reasoning"]'],
    shareButtonSelectors: ['button:has-text("分享")', '[aria-label*="分享"]'],
    shareUrlSelectors: ['input[value^="http"]', 'a[href^="http"]'],
    shareUrlAttribute: 'href',
    afterSendDelayMs: 1200,
    afterShareDelayMs: 1200,
  },
  tongyi: {
    entryUrl: 'https://www.tongyi.com/qianwen/',
    promptSelectors: ['textarea', '[contenteditable="true"]', 'input[placeholder*="问题"]'],
    sendSelectors: ['button[type="submit"]', 'button:has-text("发送")', '[aria-label*="发送"]'],
    responseSelectors: ['.markdown-body', '[class*="answer"]', '[class*="message-content"]', '[class*="response"]'],
    referenceItemSelectors: ['[class*="reference"] li', '[class*="citation"] li', '[class*="source"]'],
    referenceTitleSelectors: ['a', '[class*="title"]'],
    referenceUrlSelectors: ['a[href]'],
    referenceUrlAttribute: 'href',
    referenceMediaSelectors: ['[class*="source"]', '[class*="media"]'],
    thoughtSelectors: ['[class*="thought"]', '[class*="reasoning"]'],
    shareButtonSelectors: ['button:has-text("分享")', '[aria-label*="分享"]'],
    shareUrlSelectors: ['input[value^="http"]', 'a[href^="http"]'],
    shareUrlAttribute: 'href',
    afterSendDelayMs: 1500,
    afterShareDelayMs: 1200,
  },
  yuanbao: {
    entryUrl: 'https://yuanbao.tencent.com/',
    promptSelectors: ['textarea', '[contenteditable="true"]', 'input[placeholder*="输入"]'],
    sendSelectors: ['button[type="submit"]', 'button:has-text("发送")', '[aria-label*="发送"]'],
    responseSelectors: ['.markdown-body', '[class*="answer"]', '[class*="message-content"]', '[class*="response"]'],
    referenceItemSelectors: ['[class*="reference"] li', '[class*="citation"] li', '[class*="source"]'],
    referenceTitleSelectors: ['a', '[class*="title"]'],
    referenceUrlSelectors: ['a[href]'],
    referenceUrlAttribute: 'href',
    referenceMediaSelectors: ['[class*="source"]', '[class*="media"]'],
    thoughtSelectors: ['[class*="thought"]', '[class*="reasoning"]'],
    shareButtonSelectors: ['button:has-text("分享")', '[aria-label*="分享"]'],
    shareUrlSelectors: ['input[value^="http"]', 'a[href^="http"]'],
    shareUrlAttribute: 'href',
    afterSendDelayMs: 1500,
    afterShareDelayMs: 1200,
  },
};

async function loadConfig(platformName) {
  let loadedConfig = {};
  let configPath;
  for (const candidate of defaultConfigCandidates()) {
    if (!(await fileExists(candidate))) continue;
    configPath = candidate;
    loadedConfig = JSON.parse(await fs.readFile(candidate, 'utf8'));
    break;
  }

  const key = normalizeText(platformName).toLowerCase() || 'doubao';
  const configuredPlatform = loadedConfig.platforms?.[key] || {};
  const builtinPlatform = BUILTIN_PLATFORMS[key] || BUILTIN_PLATFORMS.doubao;
  const mergedPlatform = { ...builtinPlatform, ...configuredPlatform };
  const baseUserDataDir =
    resolvePathIfPresent(process.env.GEO_EFFECT_PLAYWRIGHT_USER_DATA_DIR) ||
    resolvePathIfPresent(loadedConfig.defaults?.userDataDir) ||
    path.resolve(workspaceRoot, '.playwright', 'geo-effect-user-data');
  const defaults = {
    headless: parseBooleanEnv(process.env.GEO_EFFECT_PLAYWRIGHT_HEADLESS, loadedConfig.defaults?.headless ?? false),
    timeoutMs: parseNumberEnv(process.env.GEO_EFFECT_PLAYWRIGHT_TIMEOUT_MS, loadedConfig.defaults?.timeoutMs ?? 90000),
    responseStableMs: parseNumberEnv(
      process.env.GEO_EFFECT_PLAYWRIGHT_RESPONSE_STABLE_MS,
      loadedConfig.defaults?.responseStableMs ?? 4000,
    ),
    userDataDir:
      resolvePathIfPresent(configuredPlatform.userDataDir) ||
      (key === 'doubao' ? baseUserDataDir : `${baseUserDataDir}-${key}`),
    storageStatePath:
      resolvePathIfPresent(process.env.GEO_EFFECT_PLAYWRIGHT_STORAGE_STATE_PATH) ||
      resolvePathIfPresent(loadedConfig.defaults?.storageStatePath),
    artifactsDir:
      resolvePathIfPresent(process.env.GEO_EFFECT_PLAYWRIGHT_ARTIFACTS_DIR) ||
      resolvePathIfPresent(loadedConfig.defaults?.artifactsDir) ||
      defaultArtifactsDir(),
    channel: process.env.GEO_EFFECT_PLAYWRIGHT_CHANNEL || loadedConfig.defaults?.channel || undefined,
  };

  return {
    configPath,
    defaults,
    platform: mergedPlatform,
  };
}

function loadPlaywrightModule() {
  const candidateBases = [
    workspaceRoot,
    path.resolve(workspaceRoot, 'nocobase-geo'),
  ];
  for (const base of candidateBases) {
    try {
      const resolved = require.resolve('playwright', { paths: [base] });
      return require(resolved);
    } catch {
      continue;
    }
  }
  return require('playwright');
}

async function firstVisibleLocator(scope, selectors) {
  for (const selector of selectors || []) {
    try {
      const locator = scope.locator(selector).first();
      if ((await locator.count()) > 0 && (await locator.isVisible({ timeout: 0 }).catch(() => false))) {
        return { selector, locator };
      }
    } catch {
      continue;
    }
  }
  return undefined;
}

async function lastLocator(scope, selectors) {
  for (const selector of selectors || []) {
    try {
      const locator = scope.locator(selector);
      const count = await locator.count();
      if (count > 0) {
        return { selector, locator: locator.nth(count - 1) };
      }
    } catch {
      continue;
    }
  }
  return undefined;
}

async function locatorText(scope, selectors) {
  const match = await firstVisibleLocator(scope, selectors);
  if (!match) return undefined;
  const text = await match.locator.innerText().catch(() => '');
  return normalizeText(text) || undefined;
}

async function locatorAttribute(scope, selectors, attributeName) {
  for (const selector of selectors || []) {
    try {
      const locator = scope.locator(selector).first();
      if ((await locator.count()) === 0) continue;
      const value = await locator.getAttribute(attributeName).catch(() => null);
      if (normalizeText(value)) return normalizeText(value);
      const inputValue = attributeName === 'value' ? await locator.inputValue().catch(() => '') : '';
      if (normalizeText(inputValue)) return normalizeText(inputValue);
    } catch {
      continue;
    }
  }
  return undefined;
}

async function fillPrompt(locator, text) {
  try {
    await locator.fill(text);
  } catch {
    await locator.click();
    await locator.press('Control+A').catch(() => undefined);
    await locator.press('Meta+A').catch(() => undefined);
    await locator.press('Backspace').catch(() => undefined);
    await locator.pressSequentially(text, { delay: 10 });
  }
}

async function waitForStableResponse(page, config, startedAtMs) {
  const timeoutMs = config.defaults.timeoutMs;
  const stableMs = config.defaults.responseStableMs;
  let lastText = '';
  let lastHtml = '';
  let stableSince = 0;
  while (Date.now() - startedAtMs < timeoutMs) {
    const responseMatch = await lastLocator(page, config.platform.responseSelectors);
    if (responseMatch) {
      const currentText = normalizeText(await responseMatch.locator.innerText().catch(() => ''));
      const currentHtml = await responseMatch.locator.innerHTML().catch(() => '');
      if (currentText) {
        if (currentText !== lastText) {
          lastText = currentText;
          lastHtml = currentHtml;
          stableSince = Date.now();
        } else if (Date.now() - stableSince >= stableMs) {
          return {
            replyText: currentText,
            replyHtml: currentHtml,
            responseSelector: responseMatch.selector,
          };
        }
      }
    }
    await page.waitForTimeout(800);
  }
  return { replyText: lastText, replyHtml: lastHtml };
}

async function extractPageReferences(page, config) {
  const references = [];
  const seen = new Set();
  for (const itemSelector of config.platform.referenceItemSelectors || []) {
    const itemLocator = page.locator(itemSelector);
    const count = await itemLocator.count().catch(() => 0);
    if (count === 0) continue;
    for (let index = 0; index < count; index += 1) {
      const item = itemLocator.nth(index);
      const title = await locatorText(item, config.platform.referenceTitleSelectors);
      const url =
        (await locatorAttribute(item, config.platform.referenceUrlSelectors, config.platform.referenceUrlAttribute || 'href')) ||
        (await locatorText(item, config.platform.referenceUrlSelectors));
      const mediaName = await locatorText(item, config.platform.referenceMediaSelectors);
      const dedupeKey = `${title || ''}::${url || ''}`;
      if (!title && !url) continue;
      if (dedupeKey.trim() && seen.has(dedupeKey)) continue;
      if (dedupeKey.trim()) seen.add(dedupeKey);
      references.push({
        title,
        url,
        mediaName,
        rank: references.length + 1,
      });
    }
    if (references.length > 0) break;
  }
  return references;
}

function normalizeInteger(value) {
  if (typeof value === 'number' && Number.isFinite(value)) return Math.trunc(value);
  if (typeof value === 'string' && value.trim()) {
    const parsed = Number.parseInt(value.trim(), 10);
    if (Number.isFinite(parsed)) return parsed;
  }
  return undefined;
}

function getNestedValue(value, pathItems) {
  let current = value;
  for (const key of pathItems) {
    if (Array.isArray(current)) {
      const index = Number(key);
      if (!Number.isInteger(index) || index < 0 || index >= current.length) return undefined;
      current = current[index];
      continue;
    }
    const record = asRecord(current);
    if (!record || !(key in record)) return undefined;
    current = record[key];
  }
  return current;
}

function extractText(value) {
  if (typeof value === 'string') {
    const trimmed = value.trim();
    return trimmed || undefined;
  }
  if (Array.isArray(value)) {
    const merged = value.map((item) => extractText(item)).filter(Boolean).join('\n').trim();
    return merged || undefined;
  }
  const record = asRecord(value);
  if (!record) return undefined;
  if (typeof record.text === 'string' && record.text.trim()) return record.text.trim();
  if ('content' in record) return extractText(record.content);
  return undefined;
}

function pickFirstString(value, paths) {
  const directText = extractText(value);
  if (directText) return directText;
  for (const pathItems of paths) {
    const extracted = extractText(getNestedValue(value, pathItems));
    if (extracted) return extracted;
  }
  return undefined;
}

function pickFirstArray(value, paths) {
  for (const pathItems of paths) {
    const candidate = getNestedValue(value, pathItems);
    if (Array.isArray(candidate)) return candidate;
  }
  return undefined;
}

function extractDoubaoReplyText(message) {
  const record = asRecord(message);
  if (!record) return undefined;
  const blocks = Array.isArray(record.content_block) ? record.content_block : [];
  const textParts = blocks
    .map((block) => {
      const blockRecord = asRecord(block);
      if (!blockRecord) return undefined;
      if (normalizeInteger(blockRecord.block_type) !== 10000) return undefined;
      return pickFirstString(blockRecord, [['content', 'text_block', 'text'], ['content', 'text'], ['content', 'summary']]);
    })
    .filter(Boolean);
  if (textParts.length > 0) return textParts.join('\n\n').trim();
  return pickFirstString(record, [['brief'], ['ext', 'brief'], ['display_content'], ['content']]);
}

function extractDoubaoThoughtText(message) {
  return pickFirstString(message, [['reasoning'], ['thought'], ['ext', 'reasoning'], ['ext', 'thought'], ['ext', 'deep_think_content']]);
}

function toDoubaoReference(result, fallbackRank) {
  const record = asRecord(result);
  const textCard = asRecord(getNestedValue(record, ['text_card'])) || record;
  if (!textCard) return null;
  const title = pickFirstString(textCard, [['title'], ['name']]);
  const url = pickFirstString(textCard, [['url'], ['link'], ['href']]);
  const mediaName = pickFirstString(textCard, [['sitename'], ['site_name'], ['mediaName'], ['source']]);
  const rank =
    normalizeInteger(getNestedValue(textCard, ['index'])) ??
    normalizeInteger(getNestedValue(textCard, ['original_doc_rank'])) ??
    fallbackRank;
  if (!title && !url) return null;
  return { title, url, mediaName, rank };
}

function extractDoubaoReferences(message) {
  const record = asRecord(message);
  if (!record) return [];
  const blocks = Array.isArray(record.content_block) ? record.content_block : [];
  const references = [];
  const seen = new Set();
  for (const block of blocks) {
    const blockRecord = asRecord(block);
    if (!blockRecord || normalizeInteger(blockRecord.block_type) !== 10025) continue;
    const results = pickFirstArray(blockRecord, [['content', 'search_query_result_block', 'results']]) || [];
    for (const result of results) {
      const reference = toDoubaoReference(result, references.length + 1);
      if (!reference) continue;
      const dedupeKey = `${reference.title || ''}::${reference.url || ''}`;
      if (dedupeKey.trim() && seen.has(dedupeKey)) continue;
      if (dedupeKey.trim()) seen.add(dedupeKey);
      references.push(reference);
    }
  }
  return references;
}

function extractBestDoubaoCandidate(value) {
  const candidates = [];
  const seen = new Set();
  const walk = (node) => {
    if (!node || typeof node !== 'object') return;
    if (seen.has(node)) return;
    seen.add(node);
    if (Array.isArray(node)) {
      for (const item of node) walk(item);
      return;
    }
    const record = asRecord(node);
    if (!record) return;
    if (Array.isArray(record.content_block)) {
      const replyText = extractDoubaoReplyText(record);
      const references = extractDoubaoReferences(record);
      const thoughtText = extractDoubaoThoughtText(record);
      const blockTypes = record.content_block.map((item) => normalizeInteger(asRecord(item)?.block_type)).filter(Boolean);
      const isFinished = normalizeInteger(record.status) === 1;
      const score =
        (replyText?.length || 0) +
        references.length * 1000 +
        (blockTypes.includes(10025) ? 5000 : 0) +
        (blockTypes.includes(10000) ? 500 : 0) +
        (isFinished ? 200 : 0);
      if (replyText || references.length > 0) {
        candidates.push({ replyText, references, thoughtText, structuredPayload: record, score });
      }
    }
    for (const child of Object.values(record)) {
      walk(child);
    }
  };
  walk(value);
  candidates.sort((left, right) => right.score - left.score);
  return candidates[0];
}

function extractDoubaoReplyFromBody(bodyText, questionText) {
  if (!normalizeText(bodyText)) return undefined;
  const lines = String(bodyText)
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean);
  const questionIndex = lines.findIndex((line) => line === normalizeText(questionText));
  if (questionIndex < 0) return undefined;
  const answerLines = [];
  for (let index = questionIndex + 1; index < lines.length; index += 1) {
    const line = lines[index];
    if (/^参考\s*\d+\s*篇资料$/.test(line)) break;
    if (line === '快速') break;
    if (/^找到\s*\d+\s*篇资料$/.test(line)) continue;
    answerLines.push(line);
  }
  const answer = answerLines.join('\n').trim();
  return answer || undefined;
}

const FILE_EXTENSION_PATTERN = /\.(pdf|docx?|xlsx?|pptx?|csv|txt|md|zip|rar|7z)(?:$|[?#])/i;
const FILE_KIND_PATTERN = /\b(file|attachment|document|doc|sheet|spreadsheet|excel|csv|ppt|presentation|pdf|markdown|text|archive|zip|rar|7z)\b/i;
const CAPTCHA_URL_PATTERN = /captcha|verifycenter|rc-verify|challenge/i;
const LOGIN_REQUIRED_TEXT_HINTS = [
  '登录以解锁更多功能',
  '抖音一键登录',
  '打开 豆包 App - 点击扫一扫',
  '已阅读并同意 用户协议',
  '二维码失效',
  '点击刷新',
  '请先登录',
  '扫码登录',
  '登录后继续',
];
const LOGIN_DIALOG_TEXT_HINTS = [
  '抖音一键登录',
  '打开 豆包 App - 点击扫一扫',
  '二维码失效',
  '点击刷新',
  '扫码登录',
  '使用手机登录',
];
const FAST_ACTION_TIMEOUT_MS = 1200;
const SOFT_FRAME_EVAL_TIMEOUT_MS = 350;
const HUMAN_VERIFICATION_TEXT_HINTS = [
  '请选择所有符合上述描述的图片',
  '拖拽到这里',
  '请完成安全验证',
  '请进行人机验证',
  '点击完成验证',
];

function sanitizeFileField(value, maxLength = 260) {
  const text = normalizeText(value);
  if (!text) return '';
  if (text.length > maxLength) return '';
  if ((text.match(/\n/g) || []).length > 1) return '';
  return text;
}

function looksLikeFileName(value) {
  return FILE_EXTENSION_PATTERN.test(normalizeText(value));
}

function looksLikeFileUrl(value) {
  const text = normalizeText(value);
  return FILE_EXTENSION_PATTERN.test(text) || /\/(download|attachment|file)\b/i.test(text);
}

function looksLikeFileKind(value) {
  return FILE_KIND_PATTERN.test(normalizeText(value));
}

function normalizeFileClue(clue, defaultSource = 'structured') {
  const name = sanitizeFileField(clue.name);
  const url = sanitizeFileField(clue.url, 600);
  const fileId = sanitizeFileField(clue.fileId, 200);
  const kind = sanitizeFileField(clue.kind, 120) || 'attachment';
  const source = sanitizeFileField(clue.source, 40) || defaultSource;
  const hasFileHint = looksLikeFileName(name) || looksLikeFileUrl(url) || looksLikeFileKind(kind);
  if (!name && !url && !fileId) return undefined;
  if (!hasFileHint && !fileId) return undefined;
  return { name, url, fileId, kind, source };
}

function extractFileClues(value) {
  const clues = [];
  const seenNodes = new Set();
  const seenClues = new Set();
  const pushClue = (clue) => {
    const normalized = normalizeFileClue(clue);
    if (!normalized) return;
    if (!normalized.name && !normalized.url && !normalized.fileId) return;
    const dedupeKey = `${normalized.name}::${normalized.url}::${normalized.fileId}`;
    if (seenClues.has(dedupeKey)) return;
    seenClues.add(dedupeKey);
    clues.push(normalized);
  };
  const walk = (node) => {
    if (!node || typeof node !== 'object') return;
    if (seenNodes.has(node)) return;
    seenNodes.add(node);
    if (Array.isArray(node)) {
      for (const item of node) walk(item);
      return;
    }
    const record = asRecord(node);
    if (!record) return;
    const candidateName =
      pickFirstString(record, [['file_name'], ['fileName'], ['filename'], ['name'], ['title'], ['doc_name'], ['attachment_name']]) || '';
    const candidateUrl = pickFirstString(record, [['url'], ['href'], ['link'], ['download_url'], ['source_url']]) || '';
    const candidateId = pickFirstString(record, [['file_id'], ['fileId'], ['doc_id'], ['resource_id']]) || '';
    const kind = pickFirstString(record, [['type'], ['kind'], ['mime_type'], ['mimeType']]) || '';
    if (candidateId || looksLikeFileName(candidateName) || looksLikeFileUrl(candidateUrl) || looksLikeFileKind(kind)) {
      pushClue({
        name: candidateName,
        url: candidateUrl,
        fileId: candidateId,
        kind,
      });
    }
    for (const child of Object.values(record)) {
      walk(child);
    }
  };
  walk(value);
  return clues;
}

async function extractDomFileClues(page) {
  const rawClues =
    (await page
      .evaluate(() => {
        const nodes = Array.from(
          document.querySelectorAll(
            'a, [class*="file"], [class*="attachment"], [data-testid*="file"], [data-testid*="attachment"]',
          ),
        );
        const clues = [];
        const seen = new Set();
        for (const node of nodes) {
          const text = (node.textContent || '').trim();
          const href = node.getAttribute?.('href') || '';
          const dataset = node.dataset || {};
          const fileId = dataset.fileId || dataset.resourceId || '';
          const kind = dataset.type || node.getAttribute?.('data-type') || '';
          if (!text && !href && !fileId) continue;
          if (!/\.(pdf|docx?|xlsx?|pptx?|csv|txt|md|zip|rar|7z)(?:$|[?#])/i.test(text + ' ' + href) && !/\b(file|attachment|document|doc|sheet|spreadsheet|excel|csv|ppt|presentation|pdf)\b/i.test(kind)) {
            continue;
          }
          const key = `${text}::${href}::${fileId}`;
          if (seen.has(key)) continue;
          seen.add(key);
          clues.push({
            name: text,
            url: href,
            fileId,
            kind: kind || 'attachment',
            source: 'dom',
          });
        }
        return clues;
      })
      .catch(() => [])) || [];
  return rawClues.map((item) => normalizeFileClue(item, 'dom')).filter(Boolean);
}

async function resolveShareUrl(page, config) {
  const shareButton = await firstVisibleLocator(page, config.platform.shareButtonSelectors);
  if (!shareButton) return undefined;
  await shareButton.locator.click().catch(() => undefined);
  await page.waitForTimeout(config.platform.afterShareDelayMs || 1200);
  return (
    (await locatorAttribute(page, config.platform.shareUrlSelectors, config.platform.shareUrlAttribute || 'href')) ||
    (await locatorAttribute(page, config.platform.shareUrlSelectors, 'value')) ||
    (await locatorText(page, config.platform.shareUrlSelectors))
  );
}

async function detectLoginRequired(page, platformName = 'platform') {
  if (page.url().includes('from_logout=1')) return `${platformName} automation profile is logged out`;
  const loginHint =
    (await withSoftTimeout(
      page
        .evaluate((hints) => {
          const text = document.body?.innerText || '';
          return hints.find((hint) => text.includes(hint)) || '';
        }, LOGIN_REQUIRED_TEXT_HINTS)
        .catch(() => ''),
      500,
      '',
    )) || '';
  if (loginHint) return `${platformName} automation profile is not logged in`;
  const loginButton = await firstVisibleLocator(page, ['button:has-text("登录")', 'a:has-text("登录")']);
  if (loginButton) return `${platformName} automation profile is not logged in`;
  return undefined;
}

async function isLoginDialogVisible(page) {
  return Boolean(
    (await withSoftTimeout(
      page
        .evaluate((hints) => {
          const text = document.body?.innerText || '';
          return hints.some((hint) => text.includes(hint));
        }, LOGIN_DIALOG_TEXT_HINTS)
        .catch(() => false),
      500,
      false,
    )) || false,
  );
}

async function clickLoginButtonIfPresent(page) {
  if (await isLoginDialogVisible(page)) return false;
  const loginButton = await firstVisibleLocator(page, [
    'button:has-text("登录")',
    'a:has-text("登录")',
  ]);
  if (!loginButton) return false;
  return await withSoftTimeout(
    loginButton.locator
      .click({ timeout: FAST_ACTION_TIMEOUT_MS, noWaitAfter: true })
      .then(() => true)
      .catch(() => false),
    FAST_ACTION_TIMEOUT_MS + 250,
    false,
  );
}

async function waitForAuthenticatedPrompt(page, config, requestPayload, verificationState, reason, platformName = 'platform') {
  const deadlineAt = Date.now() + manualLoginTimeoutMs(requestPayload, config);
  let loginDialogClicked = false;
  let lastLoginClickAt = 0;
  let promptReadySince = 0;
  await page.bringToFront().catch(() => undefined);

  while (Date.now() < deadlineAt) {
    const loginRequired = await detectLoginRequired(page, platformName);
    const promptMatch = await firstVisibleLocator(page, config.platform.promptSelectors);
    const verification = await detectHumanVerification(page, verificationState);
    if (!loginRequired && !verification && promptMatch) {
      if (!promptReadySince) {
        promptReadySince = Date.now();
      } else if (Date.now() - promptReadySince >= 1200) {
        clearHumanVerification(verificationState);
        return promptMatch;
      }
    } else {
      promptReadySince = 0;
    }

    if (!allowManualLogin(requestPayload)) {
      if (verification) {
        throw humanVerificationError(verification);
      }
      if (loginRequired) {
        throw new Error(`${loginRequired}. Please sign in with the configured browser profile first.`);
      }
      return undefined;
    }

    const loginDialogVisible = await isLoginDialogVisible(page);
    const shouldAttemptLoginClick =
      loginRequired &&
      !loginDialogVisible &&
      (!loginDialogClicked || Date.now() - lastLoginClickAt >= 3000);
    if (shouldAttemptLoginClick) {
      loginDialogClicked = await clickLoginButtonIfPresent(page);
      if (loginDialogClicked) lastLoginClickAt = Date.now();
    }
    await page.waitForTimeout(700);
  }

  throw new Error(
    reason === 'prepare-session'
      ? `等待${platformName}扫码登录超时，请扫码完成登录后重试。`
      : `等待${platformName}登录恢复超时，请扫码完成登录后重试。`,
  );
}

async function waitForHumanVerificationRecovery(page, config, requestPayload, verificationState, platformName = 'platform') {
  if (!allowManualLogin(requestPayload)) {
    return false;
  }
  const deadlineAt = Date.now() + manualLoginTimeoutMs(requestPayload, config);
  await page.bringToFront().catch(() => undefined);

  while (Date.now() < deadlineAt) {
    const loginRequired = await detectLoginRequired(page, platformName);
    const verification = await detectHumanVerification(page, verificationState);
    if (!loginRequired && !verification) {
      clearHumanVerification(verificationState);
      return true;
    }
    await page.waitForTimeout(1000);
  }

  throw new Error(`等待人工完成${platformName}验证超时，请处理后重试。`);
}

function markHumanVerification(state, evidence) {
  if (!state) return;
  state.active = true;
  const normalized = {
    source: normalizeText(evidence.source) || 'unknown',
    url: sanitizeFileField(evidence.url, 600),
    status: Number.isFinite(evidence.status) ? evidence.status : undefined,
    frameUrl: sanitizeFileField(evidence.frameUrl, 600),
    preview: sanitizeFileField(evidence.preview, 1200),
    buttonText: sanitizeFileField(evidence.buttonText, 240),
    imageCount: Number.isFinite(evidence.imageCount) ? evidence.imageCount : undefined,
    detectedAt: new Date().toISOString(),
  };
  const dedupeKey = `${normalized.source}::${normalized.url}::${normalized.frameUrl}::${normalized.preview}`;
  if (state.seen.has(dedupeKey)) return;
  state.seen.add(dedupeKey);
  state.evidence.push(normalized);
}

function clearHumanVerification(state) {
  if (!state) return;
  state.active = false;
}

function humanVerificationError(evidence, platformName = '平台') {
  const error = new Error(`${platformName}触发人机验证，请在已登录浏览器中手动完成验证后重试。`);
  error.name = 'HumanVerificationError';
  error.humanVerification = evidence;
  return error;
}

async function detectHumanVerification(page, state) {
  if (state?.active && state?.evidence?.length) {
    return {
      source: 'network',
      preview: state.evidence
        .map((item) => [item.source, item.url, item.frameUrl, item.preview].filter(Boolean).join(' | '))
        .join('\n')
        .slice(0, 1200),
      evidence: state.evidence,
    };
  }

  for (const frame of page.frames()) {
    if (frame.isDetached()) continue;
    const snapshot =
      (await withSoftTimeout(
        frame
          .evaluate((hints) => {
            const bodyText = document.body?.innerText || '';
            const dialogText = Array.from(
              document.querySelectorAll('[role="dialog"], [class*="modal"], [class*="captcha"], [class*="verify"]'),
            )
              .map((node) => node.textContent || '')
              .join('\n');
            const buttonText = Array.from(document.querySelectorAll('button, [role="button"]'))
              .map((node) => (node.textContent || '').trim())
              .filter(Boolean)
              .slice(0, 30)
              .join(' | ');
            const imageCount = document.querySelectorAll('img').length;
            const text = `${dialogText}\n${bodyText}`.slice(0, 4000);
            const hasHint = hints.some((hint) => text.includes(hint));
            const hasChallengeActions =
              text.includes('提交') &&
              (text.includes('刷新') || text.includes('反馈') || text.includes('拖拽到这里'));
            const hasCaptchaNode = Boolean(
              document.querySelector(
                '[class*="captcha"], [class*="verify"], [data-testid*="captcha"], [data-testid*="verify"]',
              ),
            );
            return {
              text,
              buttonText,
              imageCount,
              hasHint,
              hasChallengeActions,
              hasCaptchaNode,
            };
          }, HUMAN_VERIFICATION_TEXT_HINTS)
          .catch(() => undefined),
        SOFT_FRAME_EVAL_TIMEOUT_MS,
        undefined,
      )) || undefined;
    if (!snapshot) continue;
    if (snapshot.hasHint || snapshot.hasChallengeActions || (snapshot.hasCaptchaNode && snapshot.imageCount >= 6)) {
      const evidence = {
        source: 'dom',
        frameUrl: frame.url(),
        preview: snapshot.text,
        buttonText: snapshot.buttonText,
        imageCount: snapshot.imageCount,
      };
      markHumanVerification(state, evidence);
      return {
        ...evidence,
        evidence: state?.evidence || [evidence],
      };
    }
  }

  return undefined;
}

async function waitForDoubaoStructuredResponse(page, config, startedAtMs, questionText, verificationState, requestPayload) {
  const timeoutMs = config.defaults.timeoutMs;
  const stableMs = config.defaults.responseStableMs;
  const deadlineAt = Date.now() + timeoutMs;
  let lastReplyText = '';
  let lastReferences = [];
  let lastThoughtText;
  let lastThreadUrl;
  let lastStructuredPayload;
  let stableSince = 0;

  while (Date.now() < deadlineAt && Date.now() - startedAtMs < timeoutMs) {
    const verification = await detectHumanVerification(page, verificationState);
    if (verification) {
      if (allowManualLogin(requestPayload)) {
        await waitForHumanVerificationRecovery(page, config, requestPayload, verificationState);
        continue;
      }
      throw humanVerificationError(verification);
    }
    const snapshot =
      (await page
        .evaluate(() => {
          const routerData = window._ROUTER_DATA?.loaderData;
          const pageKey = routerData ? Object.keys(routerData).find((key) => key.includes('chat_(id)/page')) : undefined;
          const pageData = pageKey ? routerData?.[pageKey] : undefined;
          const messageList = Array.isArray(pageData?.messageList?.message_list) ? pageData.messageList.message_list : [];
          return {
            threadUrl: window.location.href,
            pageKey,
            messageCount: messageList.length,
            pageData,
            bodyText: document.body.innerText || '',
          };
        })
        .catch(() => undefined)) || undefined;

    if (snapshot?.pageData || snapshot?.bodyText) {
      const bestCandidate = extractBestDoubaoCandidate(snapshot.pageData);
      const replyText = bestCandidate?.replyText || extractDoubaoReplyFromBody(snapshot.bodyText, questionText) || '';
      const references = bestCandidate?.references || [];
      const thoughtText = bestCandidate?.thoughtText;
      if (replyText) {
        if (replyText !== lastReplyText) {
          lastReplyText = replyText;
          lastReferences = references;
          lastThoughtText = thoughtText;
          lastThreadUrl = snapshot.threadUrl;
          lastStructuredPayload = bestCandidate?.structuredPayload || snapshot.pageData;
          stableSince = Date.now();
        } else if (Date.now() - stableSince >= stableMs) {
          return {
            replyText,
            replyHtml: '',
            references,
            thoughtText,
            shareUrl: snapshot.threadUrl,
            threadUrl: snapshot.threadUrl,
            structuredPayload: bestCandidate?.structuredPayload || snapshot.pageData,
          };
        }
      }
    }
    await page.waitForTimeout(800);
  }
  return {
    replyText: lastReplyText || undefined,
    replyHtml: '',
    references: lastReferences,
    thoughtText: lastThoughtText,
    shareUrl: lastThreadUrl,
    threadUrl: lastThreadUrl,
    structuredPayload: lastStructuredPayload,
  };
}

function buildArtifactFilePath(artifactsDir, prefix, extension) {
  const fileName = `${prefix}_${Date.now()}.${extension}`;
  return path.join(artifactsDir, fileName);
}

function taskTypeOf(requestPayload) {
  return normalizeText(requestPayload?.taskType).toLowerCase() || 'question';
}

function allowManualLogin(requestPayload) {
  return parseBooleanEnv(requestPayload?.allowManualLogin, taskTypeOf(requestPayload) === 'prepare-session');
}

function manualLoginTimeoutMs(requestPayload, config) {
  return parsePositiveNumber(requestPayload?.manualLoginTimeoutMs, config.defaults.timeoutMs);
}

async function run() {
  const args = parseArgs(process.argv);
  const requestPath = normalizeText(args.request);
  const outputPath = normalizeText(args.output);
  if (!requestPath || !outputPath) {
    throw new Error('usage: node doubao_playwright_probe.mjs --request <request.json> --output <response.json>');
  }

  const requestPayload = JSON.parse(await fs.readFile(requestPath, 'utf8'));
  const platformName = normalizeText(requestPayload.platformName || 'doubao').toLowerCase() || 'doubao';
  const taskType = taskTypeOf(requestPayload);
  const config = await loadConfig(platformName);
  const playwright = loadPlaywrightModule();
  const browserType = playwright.chromium;
  if (!browserType) throw new Error('playwright.chromium is unavailable');
  await fs.mkdir(path.dirname(outputPath), { recursive: true });
  await fs.mkdir(config.defaults.artifactsDir, { recursive: true });

  let browser;
  let context;
  let page;
  const startedAt = Date.now();
  const networkSamples = [];
  const verificationState = { evidence: [], seen: new Set(), afterSendAt: 0, active: false };

  try {
    if (config.defaults.storageStatePath && !(await fileExists(config.defaults.storageStatePath))) {
      throw new Error(`Playwright storage state 不存在: ${config.defaults.storageStatePath}`);
    }
    const launchHeadless = taskType === 'prepare-session' || allowManualLogin(requestPayload) ? false : config.defaults.headless;
    if (config.defaults.userDataDir) {
      await fs.mkdir(config.defaults.userDataDir, { recursive: true });
      context = await browserType.launchPersistentContext(config.defaults.userDataDir, {
        headless: launchHeadless,
        channel: config.defaults.channel,
        viewport: { width: 1440, height: 960 },
      });
    } else {
      browser = await browserType.launch({
        headless: launchHeadless,
        channel: config.defaults.channel,
      });
      context = await browser.newContext({
        storageState: config.defaults.storageStatePath,
        viewport: { width: 1440, height: 960 },
      });
    }

    // Question runs use a fresh tab so prior turns do not contaminate the probe.
    // Session preparation keeps the first visible tab for QR login and manual recovery.
    page = taskType === 'prepare-session' ? context.pages()[0] || (await context.newPage()) : await context.newPage();
    page.setDefaultTimeout(config.defaults.timeoutMs);
    page.on('response', async (response) => {
      const responseUrl = response.url();
      if (verificationState.afterSendAt && CAPTCHA_URL_PATTERN.test(responseUrl)) {
        markHumanVerification(verificationState, {
          source: 'network',
          url: responseUrl,
          status: response.status(),
          preview: 'captcha resource requested',
        });
      }
      if (networkSamples.length >= 12) return;
      const headers = response.headers();
      const contentType = headers['content-type'] || headers['Content-Type'] || '';
      if (!String(contentType).includes('json')) return;
      try {
        const body = await response.json();
        const bestCandidate = extractBestDoubaoCandidate(body);
        const fileClues = extractFileClues(body);
        if (verificationState.afterSendAt && fileClues.some((item) => CAPTCHA_URL_PATTERN.test(`${item.name} ${item.url}`))) {
          markHumanVerification(verificationState, {
            source: 'network-body',
            url: responseUrl,
            status: response.status(),
            preview: fileClues
              .map((item) => `${item.name} ${item.url}`.trim())
              .filter(Boolean)
              .join(' | ')
              .slice(0, 1200),
          });
        }
        const hasStructuredAnswer = Boolean(bestCandidate?.replyText || (bestCandidate?.references || []).length > 0);
        if (hasStructuredAnswer) {
          networkSamples.push({
            url: responseUrl,
            status: response.status(),
            replyText: bestCandidate?.replyText,
            references: bestCandidate?.references || [],
            thoughtText: bestCandidate?.thoughtText,
            fileClues,
          });
        }
      } catch {
        return;
      }
    });

    await page.goto(config.platform.entryUrl, { waitUntil: 'domcontentloaded', timeout: config.defaults.timeoutMs });
    await page.waitForTimeout(2500);
    let promptMatch = await waitForAuthenticatedPrompt(page, config, requestPayload, verificationState, taskType, platformName);
    if (!promptMatch) {
      throw new Error(`未找到提问输入框，请检查登录态或平台选择器配置: ${platformName}`);
    }

    if (taskType === 'prepare-session') {
      const screenshotPath = buildArtifactFilePath(config.defaults.artifactsDir, `${platformName}_session_ready`, 'png');
      await page.screenshot({ path: screenshotPath, fullPage: true });
      const result = {
        ok: true,
        vendor: 'playwright-session',
        executionMode: 'playwright-session',
        replyText: '',
        replyHtml: '',
        thoughtText: '',
        shareUrl: '',
        threadUrl: page.url(),
        screenshotPath,
        durationMs: Date.now() - startedAt,
        references: [],
        fileClues: [],
        capturedAt: new Date().toISOString(),
        questionText: '',
        requestPayload,
        responsePayload: {
          currentUrl: page.url(),
          configPath: config.configPath,
          userDataDir: config.defaults.userDataDir,
          bodyTextPreview:
            (await page.evaluate(() => (document.body.innerText || '').slice(0, 2000)).catch(() => '')) || '',
          verificationEvidence: verificationState.evidence,
          sessionReady: true,
        },
        errorMessage: '',
      };
      await fs.writeFile(outputPath, `${safeJsonStringify(result)}\n`, 'utf8');
      return;
    }

    let sendSucceeded = false;
    for (let attempt = 0; attempt < 2; attempt += 1) {
      clearHumanVerification(verificationState);
      promptMatch = await waitForAuthenticatedPrompt(page, config, requestPayload, verificationState, 'question', platformName);
      if (!promptMatch) {
        throw new Error(`未找到提问输入框，请检查登录态或平台选择器配置: ${platformName}`);
      }
      await fillPrompt(promptMatch.locator, requestPayload.questionText);

      const sendMatch = await firstVisibleLocator(page, config.platform.sendSelectors);
      verificationState.afterSendAt = Date.now();
      if (sendMatch) {
        await sendMatch.locator.click();
      } else {
        await promptMatch.locator.press('Enter');
      }
      await page.waitForTimeout(config.platform.afterSendDelayMs || 1200);

      const loginRequiredAfterSend = await detectLoginRequired(page, platformName);
      if (loginRequiredAfterSend) {
        if (allowManualLogin(requestPayload)) {
          await waitForAuthenticatedPrompt(page, config, requestPayload, verificationState, 'login-after-send', platformName);
          continue;
        }
        throw new Error(`${loginRequiredAfterSend}. Please sign in with the configured browser profile first.`);
      }

      const humanVerificationAfterSend = await detectHumanVerification(page, verificationState);
      if (humanVerificationAfterSend) {
        if (allowManualLogin(requestPayload)) {
          await waitForHumanVerificationRecovery(page, config, requestPayload, verificationState, platformName);
        } else {
          throw humanVerificationError(humanVerificationAfterSend, platformName);
        }
      }
      sendSucceeded = true;
      break;
    }

    if (!sendSucceeded) {
      throw new Error(`${platformName}问题发送失败，请确认登录态恢复后重试。`);
    }

    const responseStartedAt = Date.now();
    const structuredResponse =
      platformName === 'doubao'
        ? await waitForDoubaoStructuredResponse(
            page,
            config,
            responseStartedAt,
            requestPayload.questionText,
            verificationState,
            requestPayload,
          )
        : { replyText: '', replyHtml: '', references: [], thoughtText: '', threadUrl: page.url() };
    const domResponse =
      structuredResponse.replyText?.trim() ? undefined : await waitForStableResponse(page, config, responseStartedAt);
    const replyText = structuredResponse.replyText || domResponse?.replyText || '';
    const replyHtml = structuredResponse.replyHtml || domResponse?.replyHtml || '';
    if (!replyText.trim()) {
      const humanVerificationBeforeThrow = await detectHumanVerification(page, verificationState);
      if (humanVerificationBeforeThrow) {
        if (allowManualLogin(requestPayload)) {
          await waitForHumanVerificationRecovery(page, config, requestPayload, verificationState, platformName);
        } else {
          throw humanVerificationError(humanVerificationBeforeThrow, platformName);
        }
      }
    }

    const finalReplyText =
      replyText.trim()
        ? replyText
        : platformName === 'doubao'
          ? (await waitForDoubaoStructuredResponse(page, config, responseStartedAt, requestPayload.questionText, verificationState, requestPayload)).replyText || ''
          : '';
    const finalReplyHtml = replyText.trim() ? replyHtml : domResponse?.replyHtml || '';
    if (!finalReplyText.trim()) {
      throw new Error(`未捕获到${platformName}回答文本，请检查选择器或登录态`);
    }

    const shareUrl = (await resolveShareUrl(page, config)) || structuredResponse.shareUrl || page.url();
    const thoughtText = structuredResponse.thoughtText || (await locatorText(page, config.platform.thoughtSelectors));
    const pageReferences =
      structuredResponse.references?.length > 0 ? structuredResponse.references : await extractPageReferences(page, config);
    const structuredFileClues = extractFileClues(structuredResponse.structuredPayload);
    const networkFileClues = networkSamples
      .filter((item) => normalizeText(item.replyText) || (item.references || []).length > 0)
      .flatMap((item) => item.fileClues || []);
    const domFileClues = await extractDomFileClues(page);
    const fileClues = [];
    const seenFileClues = new Set();
    for (const item of [...structuredFileClues, ...networkFileClues, ...domFileClues]) {
      const normalized = normalizeFileClue(item);
      if (!normalized) continue;
      const key = `${normalized.name}::${normalized.url}::${normalized.fileId}`;
      if (seenFileClues.has(key)) continue;
      seenFileClues.add(key);
      fileClues.push(normalized);
    }

    const screenshotPath = buildArtifactFilePath(config.defaults.artifactsDir, `${platformName}_capture`, 'png');
    await page.screenshot({ path: screenshotPath, fullPage: true });

    const durationMs = Date.now() - startedAt;
    const responseBody = {
      ok: true,
      mode: 'playwright-session',
      platformName,
      currentUrl: page.url(),
      configPath: config.configPath,
      shareUrl,
      threadUrl: structuredResponse.threadUrl || page.url(),
      screenshotPath,
      thoughtText,
      references: pageReferences,
      fileClues,
      durationMs,
      networkSamples,
      verificationEvidence: verificationState.evidence,
      structuredPayload: structuredResponse.structuredPayload,
    };

    const result = {
      ok: true,
      vendor: 'playwright-session',
      executionMode: 'playwright-session',
      replyText: finalReplyText,
      replyHtml: finalReplyHtml,
      thoughtText,
      shareUrl,
      threadUrl: structuredResponse.threadUrl || page.url(),
      screenshotPath,
      durationMs,
      references: pageReferences,
      fileClues,
      capturedAt: new Date().toISOString(),
      questionText: requestPayload.questionText,
      requestPayload,
      responsePayload: responseBody,
      errorMessage: '',
    };
    await fs.writeFile(outputPath, `${safeJsonStringify(result)}\n`, 'utf8');
  } catch (error) {
    let failureScreenshotPath = '';
    let currentUrl = '';
    let bodyTextPreview = '';
    const humanVerification =
      error && typeof error === 'object' && error !== null && 'humanVerification' in error ? error.humanVerification : undefined;
    try {
      currentUrl = page?.url?.() || '';
    } catch {
      currentUrl = '';
    }
    try {
      if (page) {
        failureScreenshotPath = buildArtifactFilePath(config.defaults.artifactsDir, `${platformName}_failure`, 'png');
        await page.screenshot({ path: failureScreenshotPath, fullPage: true }).catch(() => undefined);
        bodyTextPreview =
          (await page.evaluate(() => (document.body.innerText || '').slice(0, 4000)).catch(() => '')) || '';
      }
    } catch {
      failureScreenshotPath = '';
      bodyTextPreview = '';
    }
    const result = {
      ok: false,
      vendor: 'playwright-session',
      executionMode: 'playwright-session',
      replyText: '',
      replyHtml: '',
      thoughtText: '',
      shareUrl: '',
      threadUrl: currentUrl,
      screenshotPath: failureScreenshotPath,
      durationMs: Date.now() - startedAt,
      references: [],
      fileClues: [],
      capturedAt: new Date().toISOString(),
      questionText: requestPayload.questionText,
      requestPayload,
      responsePayload: {
        currentUrl,
        bodyTextPreview,
        networkSamples,
        verificationEvidence: humanVerification?.evidence || verificationState.evidence,
      },
      errorMessage: error instanceof Error ? error.message : String(error),
    };
    await fs.writeFile(outputPath, `${safeJsonStringify(result)}\n`, 'utf8');
  } finally {
    await context?.close().catch(() => undefined);
    await browser?.close().catch(() => undefined);
  }
}

run().catch(async (error) => {
  const args = parseArgs(process.argv);
  const outputPath = normalizeText(args.output);
  if (outputPath) {
    await fs.mkdir(path.dirname(outputPath), { recursive: true }).catch(() => undefined);
    const result = {
      ok: false,
      vendor: 'playwright-session',
      executionMode: 'playwright-session',
      replyText: '',
      replyHtml: '',
      thoughtText: '',
      shareUrl: '',
      threadUrl: '',
      screenshotPath: '',
      durationMs: 0,
      references: [],
      fileClues: [],
      capturedAt: new Date().toISOString(),
      questionText: '',
      requestPayload: {},
      responsePayload: {},
      errorMessage: error instanceof Error ? error.message : String(error),
    };
    await fs.writeFile(outputPath, `${safeJsonStringify(result)}\n`, 'utf8').catch(() => undefined);
  }
  process.exitCode = 1;
});
