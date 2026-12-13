// Shared DOM helpers and same-origin API client. All interpolated user/model data is escaped.
export const $ = (q, root = document) => root.querySelector(q);
export const $$ = (q, root = document) => [...root.querySelectorAll(q)];
export const esc = (v) =>
  String(v ?? '').replace(
    /[&<>"']/g,
    (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[m],
  );
export const icon = (name, size = 20) =>
  `<svg aria-hidden="true" class="icon" width="${size}" height="${size}" viewBox="0 0 24 24"><use href="/static/assets/icons.svg#${name}"></use></svg>`;
export const ib = (name, hint, action, extra = '', size = 19) =>
  `<button type="button" class="ib" data-do="${action}" title="${esc(hint)}" aria-label="${esc(hint)}" ${extra}>${icon(name, size)}</button>`;
export const option = (value, text, active) =>
  `<option value="${esc(value)}" ${active === value ? 'selected' : ''}>${esc(text)}</option>`;
export const fmtDate = (n, full = false) =>
  new Intl.DateTimeFormat('ar-MA-u-nu-latn', {
    day: 'numeric',
    month: 'short',
    ...(full ? { hour: '2-digit', minute: '2-digit', hour12: false } : {}),
  }).format(new Date(n));
export const fmtTime = (n) =>
  new Intl.DateTimeFormat('ar-EG-u-nu-latn', { hour: '2-digit', minute: '2-digit', hour12: false }).format(
    new Date(n),
  );
export const short = (s, n = 70) => (s.length > n ? s.slice(0, n - 1) + '…' : s);
export const settings = (key, value) => {
  try {
    if (value === undefined) return localStorage.getItem('rem:' + key);
    localStorage.setItem('rem:' + key, value);
  } catch {
    /* private browser or blocked storage; use in-memory state */
  }
};
const sessionID = () => {
  const id = Array.from(crypto.getRandomValues(new Uint8Array(32)), (x) =>
    x.toString(16).padStart(2, '0'),
  ).join('');
  try {
    if (!sessionStorage.getItem('rem-preview')) sessionStorage.setItem('rem-preview', id);
    return sessionStorage.getItem('rem-preview');
  } catch {
    return id;
  }
};
const session = sessionID();
let auth = '';
export const setAuth = (t) => {
  auth = t;
};
// Only a packaged client can install an in-process transport before app.js runs.
export const device = {};
export const S = {
  android: false,
  page: 'chat',
  cid: null,
  conversations: [],
  tasks: [],
  agents: [],
  tools: [],
  preferences: {},
  providers: {},
  files: [],
  memories: [],
  models: null,
  chat: null,
  draft: '',
  mode: 'auto',
  attachment: null,
  taskID: null,
  dark: settings('theme') === 'dark',
  section: 'models',
  sends: new Set(),
};
export const messages = {
  bad_origin: 'تعذّر التحقق من أصل الطلب. افتح الواجهة من عنوان الخادم نفسه.',
  auth_required: 'رمز الدخول غير صحيح.',
  missing_session: 'تعذّر فتح الجلسة.',
  local_only: 'هذا الخادم يقبل الاتصالات المحلية فقط.',
  rate_limit: 'طلبات كثيرة في وقت قصير. انتظر دقيقة ثم أعد المحاولة.',
  not_found: 'لم يُعثر على العنصر المطلوب.',
  invalid_input: 'تحقق من الحقول وحجم المحتوى واسم الملف أو النموذج.',
  bad_expression: 'تعذّر الحساب. راجع الأرقام والأقواس أو القسمة على صفر.',
  calculation_limit: 'تجاوز التعبير حدود الحاسبة المسموحة.',
  secret_in_content: 'يبدو أن النص يتضمن مفتاحًا أو بيانات دخول. أزلها قبل المتابعة.',
  busy: 'للمحادثة عملية جارية. أكملها أو أوقفها أولًا.',
  too_many_jobs: 'أكمل أو ألغِ بعض الطلبات المعلّقة أولًا.',
  plan_limit: 'الحد الأقصى ست خطوات في الأمر الواحد.',
  invalid_plan: 'لم ينتج النموذج خطة صالحة وآمنة. لم تُنفّذ خطواتها. جرّب أوامر محدّدة.',
  stale_approval: 'انتهت صلاحية هذه الموافقة أو تم استخدامها. أعد فتح المحادثة.',
  approval_changed: 'تغيّرت البيانات بعد طلب الإذن. أُوقف التنفيذ، أرسل الطلب مجدّدًا.',
  disabled: 'الأداة أو الوكيل معطّل. راجع صفحة الوكلاء أو الأدوات.',
  confirm_required: 'يلزم تأكيد العملية.',
  model_required:
    'يتطلّب هذا الطلب نموذجًا. اختر Ollama أو مزوّدًا متوافقًا من الإعدادات، أو جرّب إحدى الأدوات المحلية.',
  key_required: 'اضبط مفتاح API من الإعدادات قبل استخدام المزوّد.',
  provider_changed: 'تغيّر النموذج. أعد إرسال الطلب باستخدام الإعدادات الجديدة.',
  key_endpoint_changed: 'تغيّر عنوان المزوّد. أدخل مفتاحًا خاصًا بالعنوان الجديد.',
  locked_key: 'تعذّرت قراءة المفتاح المشفّر. أعد حفظه.',
  key_managed: 'لا يمكن تعديل المفتاح من هذه الجلسة.',
  demo_restricted: 'هذه الميزة غير متاحة في المعاينة. استخدم النسخة المحلية.',
  model_auth: 'رفض المزوّد المصادقة. تحقق من المفتاح وصلاحياته.',
  model_not_found: 'النموذج أو مسار الخدمة غير موجود. تحقق من اسم النموذج وتثبيته.',
  model_rate: 'بلغ المزوّد حد الطلبات. أعد المحاولة لاحقًا.',
  model_error: 'أرجع خادم النموذج خطأ. تحقق من إمكانات النموذج والذاكرة المتاحة.',
  model_invalid: 'لم يُرجع النموذج نصًا صالحًا للعرض.',
  model_timeout: 'انتهت مهلة النموذج. اختر نموذجًا أصغر أو زد المهلة.',
  model_unavailable:
    'تعذّر الوصول إلى النموذج. تأكد من تشغيل الخدمة، أو جرّب أدوات الحساب وتحليل النصوص دون نموذج.',
  model_context_limit: 'النص أطول من الحد المسموح لإرساله إلى النموذج. لخّصه محليًا أولًا.',
  local_model_only: 'اختر نموذج Ollama مثبّتًا محليًا.',
  source_auth: 'رفض المصدر الاتصال.',
  source_unavailable: 'المصدر غير متاح. تحقق من اتصال الشبكة.',
  source_invalid: 'تعذّرت قراءة بيانات المصدر.',
  source_error: 'لم يقبل المصدر طلب البحث.',
  source_timeout: 'انتهت مهلة المصدر.',
  source_large: 'تجاوز رد المصدر الحد المسموح به.',
  source_rate: 'تم بلوغ حدّ الطلبات لدى المصدر.',
  source_not_found: 'لم يُعثر على المصدر.',
  bad_query: 'أدخل عبارة بحث من 1 إلى 240 حرفًا.',
  unknown_api: 'واجهة API غير معتمدة. استخدم اسمًا من قائمة الخادم.',
  sandbox_unavailable: 'مختبر Python المعزول غير مفعّل أو غير متاح. لم يُشغّل الكود.',
  test_failed: 'فشل الاختبار المعزول. راجع المخرجات.',
  invalid_code: 'توجد مشكلة في بنية شيفرة Python.',
  sandbox_timeout: 'انتهى الوقت المسموح للاختبار.',
  code_too_long: 'أدخل شيفرة Python حتى 24 كيلوبايت.',
  file_conflict: 'الملف موجود أو تغيّر منذ فتحه. راجع النسخة الحالية قبل الحفظ.',
  file_required: 'أرفق ملفًا، أو اكتب مسار الملف ونصه بعد أمر /write.',
  bad_path: 'تحقق من المسار وامتداد الملف.',
  project_name: 'استخدم اسمًا إنجليزيًا صغيرًا يبدأ بحرف ويتضمّن حروفًا وأرقامًا وشرطة سفلية فقط.',
  report_extension: 'يجب أن يكون امتداد التقرير md.',
  attachment_mismatch: 'الوضع المختار لا يقبل مرفقًا. اختر التحليل أو التلخيص أو المحادثة.',
  text_required: 'أدخل نصًا أو أرفق مستندًا للمتابعة.',
  unknown_command: 'أمر غير معروف. افتح دليل الأوامر من قائمة الأدوات.',
  denied: 'رُفض الإذن.',
  cancelled: 'تم إيقاف التنفيذ.',
  expired: 'انتهت مهلة الموافقة (15 دقيقة).',
  interrupted: 'توقّف الخادم قبل اكتمال المهمة. راجع النتائج قبل إعادة المحاولة.',
  verification_failed: 'تعذّر التحقق من المخرجات.',
  backup_large: 'تجاوزت النسخة حدود التصدير. احتفظ بنسخة من قاعدة البيانات محليًا.',
  body_too_large: 'حجم البيانات أكبر من المسموح.',
  storage_error: 'تعذّر إتمام عملية قاعدة البيانات.',
  network: 'تعذّر الاتصال بالخادم. تحقق من تشغيله وأعد المحاولة.',
};
export const msg = (code) => messages[code] || 'تعذّر إتمام العملية. راجع المدخلات وسجل النشاط.';
export class APIError extends Error {
  constructor(code) {
    super(msg(code));
    this.code = code;
  }
}
export async function api(path, method = 'GET', body, confirmed = false) {
  if (device.request) return device.request(path, method, body, confirmed);
  const headers = { 'X-REM-Client': '1', 'X-REM-Session': session };
  if (auth) headers.Authorization = 'Bearer ' + auth;
  if (confirmed) headers['X-REM-Confirm'] = 'yes';
  const config = { method, headers, cache: 'no-store', redirect: 'error', credentials: 'same-origin' };
  if (body !== undefined || ['PUT', 'POST', 'PATCH'].includes(method)) {
    headers['Content-Type'] = 'application/json';
    config.body = JSON.stringify(body ?? {});
  }
  let res;
  try {
    res = await fetch('/api' + path, config);
  } catch {
    throw new APIError('network');
  }
  if (res.ok && res.headers.get('content-type') === 'application/zip') return res.blob();
  const result = await res.json().catch(() => {
    throw new APIError('network');
  });
  if (!res.ok) throw new APIError(result.error || 'network');
  return result;
}
export const write = (path, method, body) => api(path, method, body, true);
export const sync = async () => Object.assign(S, await api('/state'));
export const endpointModel = (p) =>
  p.provider === 'device'
    ? p.device_model
    : p.provider === 'openai'
      ? p.openai_model
      : p.provider === 'ollama'
        ? p.ollama_model
        : 'أدوات محلية';
export const providerName = (key) =>
  ({ device: 'على الهاتف · بلا مفتاح', ollama: 'Ollama', openai: 'OpenAI-compatible', offline: 'أدوات فقط' })[
    key
  ];
export const formatModel = (name) =>
  name === S.preferences.device_model && S.providers.device
    ? S.providers.device.name
    : name
        .replace(/^qwen(\d[.\d]*):([.\d]+)b$/i, 'Qwen $1 · $2B')
        .replace(/^llama(\d[.\d]*):([.\d]+)b$/i, 'Llama $1 · $2B');
export const toolName = (name) =>
  ({ reply: 'صياغة الرد', delegate: 'تخطيط الأدوات', code: 'كتابة الكود', plan: 'إعداد الخطة' })[name] ||
  S.tools.find((t) => t.name === name)?.label ||
  name;
export function notify(text, tone = 'good') {
  const block = document.createElement('div');
  block.className = 'toast ' + tone;
  block.innerHTML = icon(tone === 'good' ? 'circle-check' : 'circle-alert', 19) + `<span>${esc(text)}</span>`;
  const modal = $('#modal');
  if (modal.open) {
    modal.querySelector('.dialog-feedback')?.remove();
    block.classList.add('dialog-feedback');
    modal.prepend(block);
  } else {
    const queue = $('#notifications');
    if (queue.children.length >= 2) queue.firstChild.remove();
    queue.append(block);
  }
  setTimeout(() => block.remove(), tone === 'good' ? 3000 : 5500);
}
export function fail(e) {
  notify(e instanceof APIError ? e.message : msg('internal_error'), 'bad');
}

// Only allow a small Markdown subset; no raw HTML, images or executable URLs.
function inline(text) {
  const re =
    /(`[^`\n]{1,1000}`|\*\*[^*\n]+\*\*|\[[^\]\n]+\]\(https:\/\/[a-z]{2}\.wikipedia\.org\/\?curid=\d+\))/g;
  return text
    .split(re)
    .map((chunk, i) => {
      if (i % 2 === 0) return esc(chunk);
      if (chunk[0] === '`') return `<code dir="auto">${esc(chunk.slice(1, -1))}</code>`;
      if (chunk[0] === '*') return `<strong>${esc(chunk.slice(2, -2))}</strong>`;
      const [title, url] = chunk.slice(1, -1).split('](');
      return `<a href="${esc(url)}" rel="noreferrer noopener" target="_blank">${esc(title)} ${icon('external-link', 13)}</a>`;
    })
    .join('');
}
export function markdown(text) {
  return text
    .split(/```/)
    .map((part, i) => {
      if (i % 2) {
        const lang = part.match(/^([a-zA-Z0-9_+#.-]{0,18})\n/);
        const code = lang ? part.slice(lang[0].length) : part;
        return `<div class="codeblock" dir="ltr"><header><span>${esc(lang?.[1] || 'text')}</span>${ib('copy', 'نسخ الشيفرة', 'copy-code', '', 16)}</header><pre><code>${esc(code.trimEnd())}</code></pre></div>`;
      }
      return part
        .trim()
        .split('\n')
        .map((line) => {
          if (/^#{1,4} /.test(line)) return `<h4 dir="auto">${inline(line.replace(/^#+ /, ''))}</h4>`;
          return `<div dir="auto">${inline(line.replace(/^[-*] /, '• ')) || '<br>'}</div>`;
        })
        .join('');
    })
    .join('');
}
export async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const ta = document.createElement('textarea');
    ta.value = text;
    $('#app').append(ta);
    ta.select();
    const ok = document.execCommand('copy');
    ta.remove();
    if (!ok) {
      notify('لا يملك المتصفح إذن النسخ.', 'bad');
      return;
    }
  }
  notify('تم النسخ');
}
export function download(filename, content, mime = 'text/plain') {
  if (device.save) return device.save(filename, content);
  const url = URL.createObjectURL(new Blob([content], { type: mime + ';charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
export async function readText(file) {
  if (!file || !file.size || file.size > 52428800) throw new APIError('body_too_large');
  const textExt =
    /^([\p{L}\p{N}_-][\p{L}\p{N}_ .()+-]{0,78})\.(txt|md|json|csv|tsv|py|js|ts|html|css|yml|yaml|xml|toml|log|sql|rs|go|java|c|cpp|sh)$/iu;
  const binExt =
    /^([\p{L}\p{N}_-][\p{L}\p{N}_ .()+-]{0,78})\.(png|jpg|jpeg|webp|gif|svg|pdf|docx|xlsx|pptx|mp3|wav|mp4|zip)$/iu;
  if (file.name.length > 80 || (!textExt.test(file.name) && !binExt.test(file.name))) {
    throw new APIError('invalid_input');
  }
  if (binExt.test(file.name)) {
    const ext = file.name.rsplit ? '' : file.name.split('.').pop().toLowerCase();
    const mimeMap = {
      png: 'image/png',
      jpg: 'image/jpeg',
      jpeg: 'image/jpeg',
      webp: 'image/webp',
      gif: 'image/gif',
      svg: 'image/svg+xml',
      pdf: 'application/pdf',
    };
    const dataUrl = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        let res = String(reader.result || '');
        const wanted = mimeMap[ext];
        if (wanted && res.startsWith('data:') && !res.startsWith(`data:${wanted};`)) {
          const comma = res.indexOf(',');
          if (comma > 0) res = `data:${wanted};base64,${res.slice(comma + 1)}`;
        }
        resolve(res);
      };
      reader.onerror = () => reject(new APIError('invalid_input'));
      reader.readAsDataURL(file);
    });
    return { path: file.name, content: dataUrl };
  }
  try {
    const text = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer());
    if (!text.trim() || text.includes('\0')) throw Error();
    return { path: file.name, content: text };
  } catch {
    throw new APIError('invalid_input');
  }
}
export function empty(ico, title, sub = '', action = '') {
  return `<div class="empty"><span class="tile lavender">${icon(ico, 26)}</span><h3>${esc(title)}</h3><p>${esc(sub)}</p>${action}</div>`;
}
export function hidePopup() {
  $('#popup').hidden = true;
}
let currentAnchor;
export function popup(anchor, html, width = 240, align = 'right') {
  const box = $('#popup');
  if (!box.hidden && currentAnchor === anchor) {
    hidePopup();
    return;
  }
  box.hidden = false;
  box.innerHTML = html;
  box.style.width = Math.min(innerWidth - 24, width) + 'px';
  currentAnchor = anchor;
  const rect = anchor.getBoundingClientRect();
  const w = box.offsetWidth,
    h = box.offsetHeight;
  const x = Math.min(innerWidth - w - 12, Math.max(12, align === 'left' ? rect.left : rect.right - w));
  let y = rect.bottom + 8;
  if (y + h > innerHeight - 10 && rect.top > h + 10) y = rect.top - h - 8;
  box.style.left = x + 'px';
  box.style.top = Math.min(Math.max(10, y), innerHeight - h - 10) + 'px';
}
export function dialog(title, content, wide = false) {
  hidePopup();
  const d = $('#modal');
  d.className = wide ? 'wide' : '';
  d.innerHTML = `<header><h2 id="modal-title">${esc(title)}</h2>${ib('x', 'إغلاق', 'close')}</header><div class="dialog-content">${content}</div>`;
  d.setAttribute('aria-labelledby', 'modal-title');
  if (!d.open) d.showModal();
  const focus = $('[autofocus]', d);
  if (focus) focus.focus();
}
export function close() {
  $('#modal').close();
}
$('#modal').addEventListener('close', () => {
  if (!$('#modal').open) $('#modal').replaceChildren();
});
export function ask(title, description, submit = 'تأكيد', danger = false) {
  const d = $('#confirm');
  d.innerHTML = `<form method="dialog"><span class="tile ${danger ? 'pink' : 'lavender'}">${icon(danger ? 'triangle-alert' : 'shield-check', 23)}</span><h2>${esc(title)}</h2><p>${esc(description)}</p><footer><button class="primary ${danger ? 'danger' : ''}" value="yes">${esc(submit)}</button><button value="no" autofocus class="secondary">إلغاء</button></footer></form>`;
  d.returnValue = 'no';
  d.showModal();
  return new Promise((res) =>
    d.addEventListener('close', () => res(d.returnValue === 'yes'), { once: true }),
  );
}
export function formFooter(title = 'حفظ') {
  return `<footer><button type="submit" class="primary">${esc(title)}</button><button type="button" data-do="close" class="secondary">إلغاء</button></footer>`;
}
export const events = new Map();
export function actions(handlers) {
  for (const [key, fn] of Object.entries(handlers)) events.set(key, fn);
}
export async function call(key, ...args) {
  if (!events.has(key)) return;
  try {
    return await events.get(key)(...args);
  } catch (e) {
    fail(e);
  }
}
export const go = (page, cid = null) => call('navigate', page, cid);
export const sidebar = () => call('render-sidebar');
export const topbar = () => call('render-header');
export const render = () => call('render-page');
export const savePrefs = async (patch) => {
  Object.assign(S, await write('/preferences', 'PUT', { ...S.preferences, ...patch }));
  topbar();
  sidebar();
};
const locked = new WeakSet();
async function handle(el, key, ...args) {
  if (!el || locked.has(el) || el.disabled) return;
  locked.add(el);
  try {
    await call(key, el, ...args);
  } finally {
    locked.delete(el);
  }
}
document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-do]');
  if (!$('#popup').hidden && el !== currentAnchor) hidePopup();
  if (el) handle(el, el.dataset.do, e);
  if (e.target === $('#modal') && !$('#modal').classList.contains('login')) {
    const r = e.target.getBoundingClientRect();
    if (e.clientY < r.top || e.clientY > r.bottom || e.clientX < r.left || e.clientX > r.right) close();
  }
});
document.addEventListener('submit', (e) => {
  const form = e.target;
  if (!form.dataset.submit) return;
  e.preventDefault();
  handle(form, form.dataset.submit, new FormData(form), e.submitter);
});
document.addEventListener('change', (e) => {
  if (e.target.dataset.change) handle(e.target, e.target.dataset.change);
});
document.addEventListener('input', (e) => {
  if (e.target.dataset.input) call(e.target.dataset.input, e.target);
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') hidePopup();
});
window.addEventListener('resize', hidePopup);
actions({
  close: close,
  go: (el) => go(el.dataset.page),
  'copy-code': (el) => copy($('code', el.closest('.codeblock')).textContent),
});
