import {
  $,
  S,
  actions,
  call,
  go,
  icon,
  ib,
  esc,
  msg,
  api,
  sync,
  sidebar,
  render,
  notify,
  popup,
  toolName,
  markdown,
  copy,
  fmtTime,
  readText,
  fail,
  ask,
} from './ui.js';

export const modes = {
  auto: ['sliders-horizontal', 'الأدوات', 'اكتب رسالتك أو صف المهمة التي تريد تنفيذها...'],
  chat: ['message-circle', 'محادثة فقط', 'اطرح سؤالك على النموذج...'],
  delegate: ['workflow', 'تخطيط وتنفيذ', 'صف الخطوات المطلوبة بوضوح ليخطّط الوكيل لاستخدام الأدوات...'],
  search: ['globe', 'بحث الويب', 'ما الموضوع الذي تريد البحث عنه في ويكيبيديا؟'],
  code: ['code-xml', 'كتابة كود', 'صف البرنامج الذي تريد كتابته واللغة المطلوبة...'],
  plan: ['list-checks', 'تخطيط مهمة', 'ما الهدف الذي تريد وضع خطة له؟'],
  summarize: ['file-text', 'تلخيص مستند', 'ألصق نصًا أو أرفق ملفًا لتلخيصه محليًا...'],
  analyze_text: ['file-chart-column', 'تحليل ملف', 'أرفق ملفًا نصيًا لتحليله أو ألصق النص هنا...'],
  calculate: ['calculator', 'الآلة الحاسبة', 'أدخل العملية الحسابية، مثل (120 + 35) × 4'],
  analyze_code: ['scan-text', 'مراجعة Python', 'أرفق ملف Python أو ألصق الشيفرة هنا...'],
  test_code: ['terminal', 'اختبار Python', 'أرفق ملفًا أو ألصق الكود للاختبار المعزول...'],
  report: ['clipboard-list', 'إنشاء تقرير', 'أدخل النص أو أرفق مستندًا لإعداد تقرير محلي...'],
  create_task: ['square-check-big', 'إضافة مهمة', 'اكتب عنوان المهمة، ثم وصفها في السطر التالي...'],
  remember: ['brain', 'حفظ معلومة', 'ماذا تريد أن أحفظ في الذاكرة؟'],
  write_file: ['file-plus-2', 'حفظ مرفق', 'أرفق الملف المطلوب حفظه في مساحة العمل...'],
};
const suggestions = [
  ['search', 'globe', 'بحث على الويب', 'blue'],
  ['code', 'code-xml', 'كتابة كود', 'lavender'],
  ['analyze_text', 'file-chart-column', 'تحليل ملف', 'mint'],
  ['plan', 'list-checks', 'تخطيط مهمة', 'peach'],
];
const phoneShortcuts = [
  ['calculate', 'calculator', 'حساب سريع', 'blue'],
  ['summarize', 'file-text', 'تلخيص نص', 'lavender'],
  ['analyze_text', 'file-chart-column', 'تحليل ملف', 'mint'],
  ['create_task', 'square-check-big', 'إضافة مهمة', 'peach'],
];
const localPhone = () => S.android && S.preferences.provider === 'offline';
const checks = {
  numeric: 'قيمة عددية صالحة',
  counted: 'تمّ الإحصاء',
  extract: 'استخراج من النص',
  persisted: 'تمت مطابقة السجل',
  queried: 'تم الاستعلام',
  syntax: 'فحص البنية',
  digest: 'تطابقت بصمة الملف',
  isolated: 'انتهت العملية المعزولة',
  sources: 'تم فحص بنية المراجع',
  json: 'بنية JSON صالحة',
  response: 'تم استلام نص من النموذج، دون تدقيق الحقائق',
  schema: 'الخطة مطابقة للمخطط',
  project: 'تمت مطابقة ملفات المشروع',
  read: 'تمت القراءة',
};
const statusMap = {
  waiting: 'بانتظار موافقتك',
  running: 'قيد التنفيذ',
  queued: 'في قائمة الانتظار',
  succeeded: 'اكتمل التنفيذ',
  failed: 'تعذّر إكمال المهمة',
  cancelled: 'توقّف التنفيذ',
};
const risks = {
  model: 'إرسال إلى مزوّد النموذج',
  write: 'تعديل بيانات',
  read: 'قراءة بيانات خاصة',
  network: 'اتصال خارجي',
  execute: 'تنفيذ معزول',
  local: 'استخدام أداة محلية',
};
const fields = {
  path: 'مسار الملف',
  content: 'المحتوى',
  revision: 'بصمة النسخة الحالية',
  destination: 'المسار الجديد',
  title: 'العنوان',
  kind: 'النوع',
  query: 'نص البحث',
  url: 'الوجهة',
  text: 'النص',
  alias: 'الاسم',
  details: 'الوصف',
  status: 'الحالة',
  priority: 'الأولوية',
  expression: 'العملية',
  model: 'النموذج',
  endpoint: 'عنوان المزوّد',
  messages: 'الرسائل والسياق',
  code: 'الشيفرة',
  files: 'الملفات',
  scope: 'النطاق',
  max_tokens: 'حد الرموز',
  temperature: 'حرارة النموذج',
};
const isActive = (run) => run && ['running', 'queued', 'waiting'].includes(run.status);
const pending = () => S.chat?.runs.find(isActive);
const watchers = new Map();
function hero() {
  return `<div class="welcome">
    <div class="hero-art"><div class="aura"></div><img src="/static/assets/orb.webp" width="154" height="154" alt="${esc(S.name)}" fetchpriority="high"></div>
    <b class="compact-name" dir="ltr">${esc(S.name)}</b>
    <h1>كيف يمكنني <span>مساعدتك</span> اليوم؟</h1>
    <p>${localPhone() ? 'الأدوات جاهزة. اختر نموذجًا للمحادثة الحرّة.' : 'وكيلك الذكي للبحث، البرمجة، تحليل الملفات وإدارة المهام.'}</p>
  </div>`;
}
function quickActions() {
  const items = localPhone() ? phoneShortcuts : suggestions;
  return `<div class="suggestions">${items
    .map(
      ([
        mode,
        ico,
        text,
        color,
      ]) => `<button class="suggestion ${mode === S.mode ? 'picked' : ''}" data-do="pick-mode" data-mode="${mode}">
    <span class="tile ${color}">${icon(ico, 22)}</span>${icon('arrow-up-left', 17)}<strong>${text}</strong></button>`,
    )
    .join('')}</div>`;
}
function composer() {
  const run = pending(),
    waiting = isActive(run);
  const mode = S.mode;
  const [ico, label, placeholder] = modes[mode];
  const decorated = !['auto', 'search'].includes(mode);
  return `<div class="compose-wrap">
    <form id="composer" class="composer" data-submit="send">
      ${S.taskID ? `<div class="tag-line">${icon('square-check-big', 16)}مهمة مرتبطة: ${esc(S.tasks.find((t) => t.id === S.taskID)?.title || '')}${ib('x', 'إزالة الارتباط', 'detach-task', '', 15)}</div>` : ''}
      ${S.attachment ? `<div class="attached">${S.attachment.content.startsWith('data:image/') ? `<img src="${S.attachment.content}" alt="" style="width:42px;height:42px;object-fit:cover;border-radius:8px;flex:none">` : icon('file-text', 20)}<div><b dir="ltr">${esc(S.attachment.path)}</b><small>${S.attachment.content.startsWith('data:image/') ? 'صورة' : 'مرفق'} · ${Math.ceil(new Blob([S.attachment.content]).size / 1024)} KB</small></div>${ib('x', 'إزالة المرفق', 'detach', '', 16)}</div>` : ''}
      <textarea dir="auto" rows="2" name="prompt" id="prompt" data-input="draft" maxlength="16000" aria-label="الرسالة" placeholder="${esc(placeholder)}">${esc(S.draft)}</textarea>
      <div class="composer-bar">
        <div class="composer-start">
          ${ib('paperclip', 'إرفاق ملف نصي', 'attach', '', 21)}<i></i>
          <button type="button" class="composer-tool ${decorated ? 'chosen' : ''}" data-do="modes" title="اختيار الأداة">${icon(decorated ? ico : 'sliders-horizontal', 18)}<span>${decorated ? label : 'الأدوات'}</span>${icon('chevron-down', 14)}</button>
          ${decorated ? ib('x', 'عودة للوضع التلقائي', 'reset-mode', '', 15) : `<button type="button" class="composer-tool search-toggle ${mode === 'search' ? 'chosen' : ''}" data-do="search-mode" title="البحث في ويكيبيديا" aria-pressed="${mode === 'search'}">${icon('globe', 18)}<span>بحث الويب</span></button>`}
        </div>
        ${waiting ? `<button type="button" class="send stop" data-do="cancel" data-id="${run.id}" title="إيقاف" aria-label="إيقاف">${icon('square', 17)}</button>` : `<button type="submit" class="send" aria-label="إرسال" title="إرسال (Enter)">${icon('arrow-up', 23)}</button>`}
      </div>
    </form>
  </div>`;
}
function trust() {
  return `<div class="trust">${icon('shield-check', 16)}<span>لن يتم تنفيذ أي إجراء حساس دون موافقتك.</span></div>`;
}
function adjust() {
  const ta = $('#prompt');
  if (!ta) return;
  ta.style.height = 'auto';
  ta.style.height = Math.min(168, ta.scrollHeight) + 'px';
  ta.style.overflowY = ta.scrollHeight > 170 ? 'auto' : 'hidden';
  ta.dir = ta.value ? 'auto' : 'rtl';
}
function updateComposer(focus = true) {
  if (S.page !== 'chat') return;
  const box = $('.compose-wrap');
  if (!box) {
    renderChat();
    return;
  }
  box.outerHTML = composer();
  if ($('.suggestions')) $('.suggestions').outerHTML = quickActions();
  adjust();
  if (focus) {
    const ta = $('#prompt');
    ta.focus({ preventScroll: true });
    ta.setSelectionRange(ta.value.length, ta.value.length);
  }
}
function approval(r) {
  const preview = r.preview;
  if (!preview) return '';
  const note =
    preview.risk === 'model'
      ? 'ستُرسل الرسائل والسياق التالي إلى المزوّد الموضّح. سيُطلب إذن منفصل لكل استدعاء.'
      : preview.risk === 'execute'
        ? 'راجع الشيفرة كاملة قبل تشغيلها. لا تشغّل كودًا لا تثق به.'
        : preview.risk === 'network'
          ? 'سيتصل الوكيل بمصدر خارجي، ولن يتّبع أي تعليمات تعيدها الخدمة.'
          : preview.risk === 'write' && preview.args.revision
            ? 'سيتم تغيير ملف موجود. راجع المحتوى قبل المتابعة.'
            : 'راجع تفاصيل العملية. هذه الموافقة صالحة لهذه الخطوة مرة واحدة فقط.';
  return `<div class="approval" role="region" aria-label="طلب إذن">
    <div class="approval-top"><span class="tile peach">${icon('shield-alert', 22)}</span><div><strong>${esc(toolName(preview.tool))}</strong><small>${esc(risks[preview.risk])} · تنتهي الموافقة ${fmtTime(r.expires * 1000)}</small></div></div>
    <p>${note}</p>
    <dl class="payload">${Object.entries(preview.args)
      .filter(([, v]) => v !== null && v !== '')
      .map(
        ([k, v]) =>
          `<dt>${esc(fields[k] || k)}</dt><dd dir="auto">${esc(typeof v === 'object' ? JSON.stringify(v, null, 2) : v)}</dd>`,
      )
      .join('')}</dl>
    <div class="action-row"><button class="primary" data-do="decision" data-allow="yes" data-id="${r.id}" data-challenge="${r.challenge}">${icon('check', 17)}السماح مرة واحدة</button><button class="secondary" data-do="decision" data-allow="no" data-id="${r.id}" data-challenge="${r.challenge}">رفض</button></div>
  </div>`;
}
function trace(r) {
  const ongoing = isActive(r);
  const current = r.steps[r.cursor];
  const stateIcon = ongoing
    ? r.status === 'waiting'
      ? 'clock-3'
      : 'loader-circle'
    : r.status === 'succeeded'
      ? 'circle-check'
      : r.status === 'failed'
        ? 'circle-alert'
        : 'circle-pause';
  const title =
    r.provider === 'device' && r.generated_tokens != null
      ? r.generated_tokens
        ? `توليد على الهاتف · ${r.generated_tokens} رمزًا`
        : 'جارٍ تجهيز النموذج على الهاتف'
      : ongoing && r.status !== 'waiting'
        ? toolName(current?.tool)
        : statusMap[r.status];
  const showError = r.error && !['cancelled', 'denied'].includes(r.error);
  const isModel = r.steps.some((s) => ['reply', 'code', 'plan', 'delegate'].includes(s.tool));
  return `<div class="trace ${r.status}" data-run="${r.id}">
    <details ${ongoing && r.steps.length > 1 ? 'open' : ''}><summary>${icon(stateIcon, 16)}<span>${esc(title)}</span><small>· ${r.steps.length > 1 ? `${r.cursor}/${r.steps.length} خطوات` : isModel ? esc(r.model) : esc(toolName(r.steps[0].tool))}</small>${icon('chevron-down', 14)}</summary>
    <ol>${r.steps.map((s) => `<li class="${s.status}">${icon(s.status === 'done' ? 'check' : s.status === 'failed' ? 'circle-alert' : s.status === 'waiting' ? 'clock-3' : 'circle', 14)}<span>${esc(toolName(s.tool))}</span><em>${esc(checks[s.verification] || { pending: 'لاحقًا', cancelled: 'متوقّف', waiting: 'بانتظار الإذن', running: 'جارٍ التنفيذ', failed: 'لم يكتمل' }[s.status] || '')}</em></li>`).join('')}</ol></details>
    ${r.status === 'waiting' ? approval(r) : ''}
    ${ongoing && r.stream_text ? `<div class="bubble stream-live" dir="auto">${esc(r.stream_text)}<span class="cursor">▍</span></div>` : ''}
    ${showError ? `<div class="problem">${icon('circle-alert', 18)}<span>${esc(msg(r.error))}</span><button class="text-btn" data-do="retry-run" data-run="${r.id}">إعادة المحاولة</button>${r.error.startsWith('model_') || r.error === 'key_required' ? (S.android && r.error !== 'key_required' ? '<button class="text-btn" data-do="go" data-page="library">مكتبة النماذج</button>' : '<button class="text-btn" data-do="go" data-page="center">مركز النماذج</button>') : ''}</div>` : ''}
    ${r.error === 'denied' ? '<p class="muted">تم رفض الإذن. لم تُنفّذ هذه الخطوة.</p>' : ''}
  </div>`;
}
function userMessage(m) {
  return `<article class="message user">
    <div class="bubble">${m.attachment ? `<span class="file-label">${icon('paperclip', 14)}<bdi>${esc(m.attachment)}</bdi></span>` : ''}<div dir="auto">${esc(m.content)}</div></div>
    <div class="user-actions">${ib('copy', 'نسخ', 'copy-message', `data-id="${m.id}"`, 15)}${ib('pencil-line', 'إعادة استخدام النص', 'reuse-message', `data-id="${m.id}"`, 15)}<small>${fmtTime(m.created)}</small></div></article>`;
}
function assistant(m, r) {
  return `<article class="message assistant">
    <header class="assistant-title"><img src="/static/assets/orb.webp" width="31" height="31" alt=""><b dir="ltr">${esc(S.name)}</b>${m ? `<small>${fmtTime(m.created)}</small>` : ''}</header>
    <div class="assistant-body">${r ? trace(r) : ''}
    ${
      m
        ? `<div class="rich">${markdown(m.content)}</div><div class="answer-actions">
      ${ib('copy', 'نسخ الرد', 'copy-message', `data-id="${m.id}"`, 16)}
      ${ib('bookmark-plus', 'حفظ في الذاكرة', 'remember-message', `data-id="${m.id}"`, 16)}
      ${ib('file-plus-2', 'حفظ في ملف', 'save-message', `data-id="${m.id}"`, 16)}
    </div>`
        : ''
    }</div></article>`;
}
function transcript() {
  const runs = Object.fromEntries(S.chat.runs.map((r) => [r.id, r]));
  const messages = S.chat.messages;
  const html = messages
    .map((m, i) => {
      const run = runs[m.run_id];
      if (m.role === 'assistant') return assistant(m, run);
      const answer = messages[i + 1];
      return userMessage(m) + (run && (!answer || answer.run_id !== m.run_id) ? assistant(null, run) : '');
    })
    .join('');
  return `<div id="scroll"><div class="thread" aria-live="polite">${html}</div></div>
    <div class="thread-dock"><div class="chat-width">${composer()}</div>${trust()}</div>`;
}
function renderChat() {
  const surface = $('#surface');
  const active = $('#prompt') === document.activeElement;
  if (S.chat && S.cid) {
    surface.innerHTML = `<div class="thread-page">${transcript()}</div>`;
    adjust();
    const scroll = $('#scroll');
    scroll.scrollTop = scroll.scrollHeight;
    const run = pending();
    if (run) watch(run);
  } else {
    surface.innerHTML = `<div class="landing"><div class="landing-center"><div class="chat-width">${hero()}${composer()}${localPhone() ? `<div class="device-tip"><button data-do="go" data-page="library">${icon('sparkles', 17)}<b>ذكاء على هاتفك · بلا مفتاح</b><span>${S.providers.device?.count || ''} نموذجًا</span>${icon('arrow-left', 16)}</button></div>` : ''}${quickActions()}</div></div>${trust()}</div>`;
    adjust();
  }
  if (active) $('#prompt')?.focus({ preventScroll: true });
}
function modeMenu(el) {
  const allowed = Object.entries(modes).filter(
    ([k]) => k !== 'test_code' || S.tools.find((t) => t.name === k)?.available,
  );
  popup(
    el,
    `<div class="pop-title">وضع الرسالة</div>${allowed.map(([id, [ico, name]]) => `<button data-do="pick-mode" data-mode="${id}">${icon(ico, 17)}<span>${id === 'auto' ? 'اختيار تلقائي' : name}</span>${S.mode === id ? icon('check', 15) : ''}</button>`).join('')}<hr><button data-do="go" data-page="tools">${icon('blocks', 17)}كل الأدوات والصلاحيات</button>`,
    248,
  );
}
function pick(mode) {
  S.mode = mode;
  updateComposer();
  if (mode === 'analyze_text' && !S.attachment && !S.draft) $('#attachment-picker').click();
}
function watch(run) {
  if (!isActive(run) || watchers.has(run.id)) return;
  const wait = run.status === 'waiting';
  const delay = wait
    ? Math.max(1000, run.expires * 1000 - Date.now() + 1000)
    : Math.min(4400, 900 + watchers.size * 380);
  watchers.set(
    run.id,
    setTimeout(() => poll(run), delay),
  );
}
async function poll(run) {
  watchers.delete(run.id);
  try {
    const fresh = await api('/runs/' + run.id);
    const change =
      fresh.status !== run.status ||
      fresh.cursor !== run.cursor ||
      fresh.generated_tokens !== run.generated_tokens ||
      fresh.stream_text !== run.stream_text;
    if (change && (fresh.status === 'waiting' || !isActive(fresh))) {
      await sync();
      sidebar();
      if (S.page === 'chat' && S.cid === run.conversation_id) {
        const data = await api('/conversations/' + S.cid);
        if (S.page === 'chat' && S.cid === data.id) {
          S.chat = data;
          renderChat();
        }
      } else {
        if (S.page === 'tasks') render();
        if (S.cid === run.conversation_id && S.page !== 'chat') S.chat = null;
        notify(statusMap[fresh.status], fresh.status === 'failed' ? 'bad' : 'good');
      }
    } else if (change && S.page === 'chat' && S.cid === run.conversation_id && S.chat) {
      S.chat.runs = S.chat.runs.map((r) => (r.id === fresh.id ? fresh : r));
      const old = $(`[data-run="${run.id}"]`);
      if (old) old.outerHTML = trace(fresh);
    }
    watch(fresh);
  } catch (e) {
    if (e.code === 'not_found') return;
    const delay = e.code === 'rate_limit' ? 15000 : 4000;
    watchers.set(
      run.id,
      setTimeout(() => poll(run), delay),
    );
  }
}
async function send() {
  if (pending() || S.sends.has(S.cid)) return;
  const cid = S.cid;
  let text = S.draft.trim();
  if (!text && S.attachment) {
    if (S.attachment.content.startsWith('data:image/')) {
      S.mode = 'chat';
      text = 'صف هذه الصورة وحلّلها';
    } else {
      if (S.mode === 'auto') S.mode = 'analyze_text';
      text = modes[S.mode][1] + ' · ' + S.attachment.path;
    }
  }
  if (!text) {
    $('#prompt')?.focus();
    return;
  }
  if (S.mode === 'write_file' && !S.attachment) {
    notify('أرفق الملف المطلوب حفظه أولًا.', 'bad');
    return;
  }
  const data = {
    conversation_id: cid,
    message: text,
    mode: S.mode,
    attachment: S.attachment,
    task_id: S.taskID,
  };
  S.sends.add(cid);
  const btn = $('.send');
  if (btn) btn.disabled = true;
  try {
    const run = await api('/runs', 'POST', data);
    // Update history before making the new thread interactive, avoiding stale row actions.
    await sync();
    if (S.cid === cid && S.page === 'chat') {
      S.draft = '';
      S.attachment = null;
      S.taskID = null;
      S.mode = 'auto';
      await go('chat', run.conversation_id);
    } else sidebar();
    watch(S.chat?.runs.find((item) => item.id === run.id) || run);
  } finally {
    S.sends.delete(cid);
    if (btn) btn.disabled = false;
  }
}
function messageFor(el) {
  return S.chat.messages.find((m) => String(m.id) === el.dataset.id)?.content || '';
}
async function decide(el) {
  const rid = el.dataset.id;
  const row = el.closest('.action-row');
  row.querySelectorAll('button').forEach((b) => (b.disabled = true));
  try {
    const next = await api(`/runs/${rid}/decision`, 'POST', {
      challenge: el.dataset.challenge,
      allow: el.dataset.allow === 'yes',
    });
    clearTimeout(watchers.get(rid));
    watchers.delete(rid);
    await sync();
    sidebar();
    if (S.page === 'chat' && S.cid === next.conversation_id) await go('chat', S.cid);
    watch(S.chat?.runs.find((item) => item.id === next.id) || next);
  } finally {
    row.querySelectorAll('button').forEach((b) => (b.disabled = false));
  }
}
async function cancel(el) {
  if (
    !(await ask(
      'إيقاف التنفيذ؟',
      'ستتوقّف الخطوات المتبقية فقط. لا يمكن التراجع عن خطوات مكتملة أو عن طلب أُرسل بالفعل.',
      'إيقاف',
    ))
  )
    return;
  const rid = el.dataset.id;
  const run = await api(`/runs/${rid}/cancel`, 'POST', {});
  clearTimeout(watchers.get(rid));
  watchers.delete(rid);
  await sync();
  sidebar();
  if (S.cid === run.conversation_id) await go('chat', S.cid);
}
async function startDraft(text = '', mode = 'auto', attachment = null, taskID = null) {
  await call('new');
  S.draft = text;
  S.mode = mode;
  S.attachment = attachment;
  S.taskID = taskID;
  updateComposer();
}
$('#attachment-picker').addEventListener('change', async (e) => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  try {
    S.attachment = await readText(file);
    updateComposer();
  } catch (err) {
    fail(err);
  }
});
document.addEventListener('keydown', (e) => {
  if (e.target.id !== 'prompt' || e.isComposing) return;
  if (e.key === 'Enter' && !e.shiftKey && (!S.android || e.ctrlKey)) {
    e.preventDefault();
    call('send');
  }
});
for (const ev of ['dragover', 'drop'])
  document.addEventListener(ev, async (e) => {
    if (!e.dataTransfer?.types.includes('Files')) return;
    e.preventDefault();
    if (ev !== 'drop' || !e.target.closest('#composer')) return;
    try {
      S.attachment = await readText(e.dataTransfer.files[0]);
      updateComposer();
    } catch (err) {
      fail(err);
    }
  });
actions({
  'retry-run': async (el) => {
    const run = S.runs.find((r) => r.id === el.dataset.run);
    if (!run || !run.message) return;
    $('#prompt').value = run.message;
    await send();
  },
  'render-chat': renderChat,
  send: send,
  'start-draft': startDraft,
  draft: (el) => {
    S.draft = el.value;
    adjust();
  },
  modes: modeMenu,
  'pick-mode': (el) => pick(el.dataset.mode),
  'search-mode': () => pick(S.mode === 'search' ? 'auto' : 'search'),
  'reset-mode': () => pick('auto'),
  attach: () => $('#attachment-picker').click(),
  detach: () => {
    S.attachment = null;
    updateComposer();
  },
  'detach-task': () => {
    S.taskID = null;
    updateComposer();
  },
  decision: decide,
  cancel: cancel,
  'copy-message': (el) => copy(messageFor(el)),
  'reuse-message': (el) => {
    S.draft = messageFor(el);
    updateComposer();
  },
  'remember-message': (el) =>
    call('memory-form', { title: 'من المحادثة', content: messageFor(el).slice(0, 4000), kind: 'fact' }),
  'save-message': (el) => call('file-form', { path: 'answer.md', content: messageFor(el) }),
});
