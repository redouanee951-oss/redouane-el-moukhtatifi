import {
  $,
  S,
  icon,
  ib,
  option,
  esc,
  short,
  fmtDate,
  msg,
  api,
  write,
  sync,
  sidebar,
  render,
  call,
  go,
  actions,
  ask,
  dialog,
  close,
  empty,
  notify,
  formFooter,
  readText,
  savePrefs,
  download,
  fail,
} from './ui.js';

const button = (ico, text, key, cls = 'primary', extra = '') =>
  `<button type="button" class="${cls}" data-do="${key}" ${extra}>${icon(ico, 17)}${text}</button>`;
const tags = { todo: 'للإنجاز', doing: 'قيد التنفيذ', done: 'مكتملة' };
const priority = { normal: 'عادية', low: 'منخفضة', high: 'عالية' };
const riskNames = {
  local: 'محلية',
  execute: 'تنفيذ معزول',
  network: 'اتصال خارجي',
  read: 'قراءة',
  write: 'كتابة',
};
const toolIcons = {
  inspect_project: 'folder-open',
  identity: 'badge-check',
  calculate: 'calculator',
  analyze_text: 'scan-text',
  summarize: 'file-text',
  create_task: 'square-check-big',
  list_tasks: 'list-todo',
  remember: 'bookmark-plus',
  recall: 'text-search',
  analyze_code: 'code-xml',
  test_code: 'terminal',
  read_file: 'file-search',
  write_file: 'file-plus-2',
  list_files: 'folders',
  move_file: 'folder-input',
  report: 'file-chart-column',
  project: 'folder-plus',
  search: 'globe',
  api_get: 'braces',
};
const palette = ['lavender', 'blue', 'mint', 'peach'];
const languages = {
  auto: 'تلقائي · لغة الرسالة',
  ar: 'العربية الفصحى',
  ary: 'الدارجة المغربية',
  fr: 'Français',
  en: 'English',
  es: 'Español',
};
const switcher = (on, data, desc) =>
  `<button type="button" class="switch" aria-label="${esc(desc)}" role="switch" aria-checked="${on}" ${data}><span></span></button>`;
const filter = (placeholder, key) =>
  `<div class="filter">${icon('search', 17)}<input type="search" placeholder="${esc(placeholder)}" aria-label="${esc(placeholder)}" data-input="${key}"></div>`;
const activePrefs = () => S.preferences;
function section(title, desc, actions, html) {
  $('#surface').innerHTML =
    `<div class="page ${S.page}-page"><div class="page-intro"><div><h1>${title}</h1><p>${desc}</p></div><div class="action-row">${actions}</div></div>${html}</div>`;
}
function showTasks() {
  const columns = Object.entries(tags)
    .map(([status, label]) => {
      const tasks = S.tasks.filter((t) => t.status === status);
      return `<section class="column ${status}"><header><i></i><h3>${label}</h3><b class="count">${tasks.length}</b>${ib('plus', 'إضافة مهمة', 'add-task', `data-status="${status}"`, 18)}</header>
      <div class="task-list">${
        tasks
          .map((t) => {
            const id = `data-id="${t.id}"`;
            const chat = S.conversations.find((c) => c.id === t.conversation_id);
            return `<article class="task card" ${id}>
          <header><small class="priority ${t.priority}">${priority[t.priority]}</small><div class="grow"></div>${ib('pencil', 'تعديل', 'edit-task', id, 15)}${ib('trash-2', 'حذف', 'delete-task', id, 15)}</header>
          <h3 dir="auto">${esc(t.title)}</h3>${t.details ? `<p dir="auto">${esc(short(t.details, 180))}</p>` : ''}
          ${chat ? `<button class="text-btn" data-do="open-chat" data-id="${chat.id}">${icon('message-square', 15)}${chat.status === 'waiting' ? 'بانتظار موافقتك' : chat.active_run ? 'جارٍ التنفيذ' : 'عرض المحادثة'}</button>` : ''}
          <footer><select data-change="move-task" aria-label="حالة المهمة" ${id}>${Object.entries(tags)
            .map(([key, val]) => option(key, val, status))
            .join('')}</select><div class="grow"></div>
          ${!chat?.active_run && status !== 'done' ? `<button type="button" class="text-btn" data-do="launch-task" ${id}>${icon('play', 14)}إرسال للوكيل</button>` : icon(status === 'done' ? 'circle-check' : 'clock-3', 17)}
          </footer></article>`;
          })
          .join('') ||
        `<button data-do="add-task" class="empty-column" data-status="${status}">${icon('plus', 17)}إضافة مهمة</button>`
      }</div></section>`;
    })
    .join('');
  section(
    'إدارة المهام',
    'نظّم مهامك وتابع تنفيذها. راجع النتائج قبل تعليم المهمة كمكتملة.',
    button('plus', 'مهمة جديدة', 'add-task'),
    `<div class="board">${columns}</div>`,
  );
}
function taskForm(task = {}) {
  dialog(
    task.id ? 'تعديل المهمة' : 'مهمة جديدة',
    `<form data-submit="save-task" data-id="${task.id || ''}">
    <label>عنوان المهمة<input dir="auto" autofocus name="title" required maxlength="140" placeholder="مثال: إعداد ملخّص أسبوعي" value="${esc(task.title)}"></label>
    <label>التفاصيل<textarea dir="auto" name="details" rows="4" placeholder="أضف تعليمات أو ملاحظات..." maxlength="4000">${esc(task.details)}</textarea></label>
    <div class="form-grid"><label>الحالة<select name="status">${Object.entries(tags)
      .map(([key, val]) => option(key, val, task.status))
      .join('')}</select></label>
    <label>الأولوية<select name="priority">${Object.entries(priority)
      .map(([key, val]) => option(key, val, task.priority))
      .join('')}</select></label></div>
    ${formFooter(task.id ? 'حفظ التعديلات' : 'إضافة المهمة')}</form>`,
  );
}
const getTask = (el) => S.tasks.find((t) => t.id === el.dataset.id);
async function refreshTasks() {
  S.tasks = await api('/tasks');
  if (S.page === 'tasks') showTasks();
  sidebar();
}
function memoryCards(memories) {
  return (
    memories
      .map(
        (
          m,
        ) => `<article class="memory card"><header><span class="badge ${m.kind === 'fact' ? 'blue' : 'lavender'}">${icon(m.kind === 'fact' ? 'bookmark' : 'sliders-horizontal', 14)}${m.kind === 'fact' ? 'معلومة' : 'تفضيل'}</span><div class="grow"></div>
    ${ib('pencil', 'تعديل', 'edit-memory', `data-id="${m.id}"`, 16)}${ib('trash-2', 'حذف', 'delete-memory', `data-id="${m.id}"`, 16)}</header>
    <h3 dir="auto">${esc(m.title)}</h3><p dir="auto">${esc(m.content)}</p><small>${fmtDate(m.updated, true)}</small>
    </article>`,
      )
      .join('') ||
    empty(
      'brain',
      S.memories.length ? 'لم نعثر على نتائج' : 'ذاكرتك فارغة',
      S.memories.length
        ? 'جرّب كلمة بحث أخرى.'
        : 'احفظ معلومة أو تفضيلًا ليستخدمه الوكيل في المحادثات القادمة.',
      !S.memories.length ? button('plus', 'إضافة إلى الذاكرة', 'add-memory', 'secondary') : '',
    )
  );
}
function showMemory() {
  section(
    'الذاكرة',
    'أدر المعلومات والتفضيلات التي يمكن للوكيل استعادتها بين المحادثات.',
    button('database', 'نقل البيانات', 'backup-settings', 'secondary') +
      button('plus', 'إضافة معلومة', 'add-memory'),
    `<div class="toolbar">${filter('البحث في الذاكرة...', 'find-memory')}
      <div class="auto-recall">الاسترجاع التلقائي ${switcher(S.preferences.recall_memory, 'data-do="toggle-recall"', 'الاسترجاع التلقائي')}</div></div>
    <div class="cards" id="memories">${memoryCards(S.memories)}</div>`,
  );
}
function memoryForm(m = {}) {
  dialog(
    m.id ? 'تعديل الذاكرة' : 'إضافة إلى الذاكرة',
    `<form data-submit="save-memory" data-id="${m.id || ''}">
    <label>النوع<select name="kind">${option('fact', 'معلومة', m.kind)}${option('preference', 'تفضيل', m.kind)}</select></label>
    <label>العنوان<input name="title" dir="auto" autofocus required maxlength="140" placeholder="مثال: أسلوب الكتابة" value="${esc(m.title)}"></label>
    <label>المحتوى<textarea name="content" dir="auto" rows="5" required maxlength="4000" placeholder="مثال: أفضّل الشرح بأمثلة قصيرة.">${esc(m.content)}</textarea></label>
    <small>لا تحفظ مفاتيح أو كلمات مرور هنا. الذاكرة منفصلة عن سجل المحادثات.</small>
    ${formFooter(m.id ? 'حفظ التعديلات' : 'حفظ في الذاكرة')}</form>`,
  );
}
let memorySeq = 0;
function showAgents() {
  const prefs = activePrefs();
  const cards = S.agents
    .map((a, i) => {
      const on = !prefs.disabled_agents.includes(a.name);
      const count = S.tools.filter((t) => t.owner === a.name).length;
      return `<article class="agent card ${!on ? 'off' : ''}"><header><span class="tile ${palette[i % 4]}">${icon(a.icon, 23)}</span><div class="grow"></div>
      ${a.required ? `<span class="badge">${icon('lock-keyhole', 13)}أساسي</span>` : switcher(on, `data-do="agent-switch" data-key="${a.name}"`, a.label)}</header>
      <h3>${esc(a.label)}</h3><p>${esc(a.description)}</p><footer><small class="availability ${on ? '' : 'inactive'}"><i></i>${on ? 'مفعّل' : 'متوقف'}</small><div class="grow"></div>
      ${count ? `<button class="text-btn" data-do="agent-tools" data-key="${a.name}">الأدوات (${count})${icon('chevron-left', 13)}</button>` : ''}</footer></article>`;
    })
    .join('');
  section(
    'الوكلاء',
    'تتعاون هذه الوحدات في التخطيط والتنفيذ والتحقق. يمكنك إيقاف الوحدات الاختيارية.',
    '',
    `<div class="cards">${cards}</div>`,
  );
}
let owner = 'all';
function toolCards(list) {
  const prefs = activePrefs();
  return (
    list
      .map((t) => {
        const on = !prefs.disabled_tools.includes(t.name);
        const usable = t.available && !prefs.disabled_agents.includes(t.owner);
        const prompt = t.risk !== 'local' || prefs.confirm_tools.includes(t.name);
        const field = `data-key="${t.name}"`;
        return `<article class="tool card ${usable && on ? '' : 'off'}"><header><span class="tile ${t.risk === 'network' ? 'blue' : t.risk === 'write' ? 'peach' : t.risk === 'local' ? 'mint' : 'lavender'}">${icon(toolIcons[t.name] || 'blocks', 21)}</span><div class="grow"></div>
      ${usable ? switcher(on, `data-do="tool-switch" ${field}`, t.label) : `<small>${!t.available ? 'غير متاح' : 'الوكيل متوقف'}</small>`}</header>
      <h3>${esc(t.label)}</h3><p>${esc(t.description)}</p><div class="tool-info"><span class="badge">${esc(riskNames[t.risk])}</span>
      ${t.risk === 'local' ? `<select aria-label="صلاحية ${esc(t.label)}" data-change="tool-policy" ${field}>${option('auto', 'تلقائي', prompt ? 'ask' : 'auto')}${option('ask', 'اسأل أولًا', prompt ? 'ask' : 'auto')}</select>` : `<span class="muted">${icon('shield-check', 14)}موافقة إلزامية</span>`}</div>
      <footer><code dir="ltr">${esc(t.example.split(' ')[0])}</code><div class="grow"></div><button class="text-btn" data-do="try-tool" ${field} ${!usable || !on ? 'disabled' : ''}>تجربة${icon('arrow-up-left', 15)}</button></footer></article>`;
      })
      .join('') || empty('blocks', 'لا توجد أدوات مطابقة', 'جرّب البحث في كل الوكلاء.')
  );
}
function showTools() {
  const owners = S.agents.filter((a) => S.tools.some((t) => t.owner === a.name));
  section(
    'الأدوات والصلاحيات',
    'اختر الأدوات المتاحة للوكيل. لا يمكن تجاوز الموافقة على الإجراءات الحساسة.',
    button('book-open', 'دليل الاستخدام', 'guide', 'secondary'),
    `
    <div class="toolbar">${filter('ابحث عن أداة...', 'tool-search')}
    <select id="owner" data-change="owner" aria-label="الوكيل">${option('all', 'جميع الوكلاء', owner)}${owners.map((a) => option(a.name, a.label, owner)).join('')}</select></div>
    <div class="cards" id="tools">${toolCards(S.tools.filter((t) => owner === 'all' || t.owner === owner))}</div>`,
  );
}
function updateTools() {
  const text = $('.toolbar input').value.toLowerCase();
  $('#tools').innerHTML = toolCards(
    S.tools.filter(
      (t) =>
        (owner === 'all' || owner === t.owner) &&
        [t.name, t.label, t.description, t.example].join(' ').toLowerCase().includes(text),
    ),
  );
}
async function toggleList(el, key) {
  const list = new Set(S.preferences[key]),
    name = el.dataset.key;
  if (list.has(name)) list.delete(name);
  else list.add(name);
  await savePrefs({ [key]: [...list] });
  if (S.page === 'tools') updateTools();
  else render();
}
function fileList(list) {
  return list.length
    ? `<div class="sheet">${list
        .map((f) => {
          const attr = `data-path="${esc(f.path)}"`;
          const ico = f.path.match(/\.(py|js|ts|html|css|go)$/i)
            ? 'file-code-2'
            : f.path.match(/\.(csv|json|tsv)$/i)
              ? 'file-chart-column'
              : 'file-text';
          return `<div class="file-row"><span class="tile lavender">${icon(ico, 21)}</span><button class="file-title" data-do="open-file" ${attr}><bdi>${esc(f.path)}</bdi><small>${fmtDate(f.updated, true)} · <bdi>${(f.size / 1024).toFixed(1)} KB</bdi></small></button>
      <div class="row-actions">${ib('message-square-plus', 'استخدام في محادثة', 'chat-file', attr, 17)}${ib('folder-input', 'نقل أو إعادة تسمية', 'move-file', attr, 17)}${ib('download', 'تنزيل', 'download-file', attr, 17)}${ib('trash-2', 'حذف', 'delete-file', attr, 17)}</div></div>`;
        })
        .join('')}</div>`
    : empty(
        'folder-open',
        S.files.length ? 'لا توجد نتائج' : 'لا توجد ملفات بعد',
        S.files.length ? 'ابحث عن مسار مختلف.' : 'أنشئ ملفًا أو استورد مستندًا نصيًا من جهازك.',
        S.files.length ? '' : button('file-plus-2', 'إنشاء ملف', 'new-file', 'secondary'),
      );
}
async function refreshFiles() {
  if (S.page !== 'files') return;
  S.files = await api('/files');
  if (S.page === 'files') showFiles();
}
function showFiles() {
  section(
    'الملفات',
    'مساحة عمل نصية معزولة عن ملفات النظام. استخدم / لإنشاء مسارات فرعية.',
    button('archive', 'تصدير ZIP', 'archive-files', 'secondary', S.files.length ? '' : 'disabled') +
      button('upload', 'استيراد', 'import-file', 'secondary') +
      button('plus', 'ملف جديد', 'new-file'),
    `
    <div class="toolbar">${filter('بحث في مسارات الملفات...', 'query-file')}<small>ملفات وصور · حتى 50 MB للملف</small></div>
    <div id="files">${fileList(S.files)}</div><input id="file-import" data-change="file-import" type="file" hidden>`,
  );
}
function fileForm(file = {}) {
  const existing = !!file.revision;
  dialog(
    existing ? 'تحرير الملف' : 'حفظ ملف نصي',
    `<form data-submit="save-file" data-revision="${file.revision || ''}">
    <label>المسار<input name="path" required maxlength="200" dir="ltr" ${existing ? 'readonly' : 'autofocus'} placeholder="project/notes.txt" value="${esc(file.path)}"></label>
    <label>المحتوى<textarea class="edit-content" name="content" ${existing ? 'autofocus' : ''} dir="auto" maxlength="100000" rows="11" required spellcheck="false">${esc(file.content)}</textarea></label>
    <small>نص UTF-8 فقط. عند الحفظ تُكتب البيانات في قاعدة المشروع ولا يتم تشغيلها.</small>${formFooter(existing ? 'حفظ التعديلات' : 'حفظ الملف')}</form>`,
    true,
  );
}
const getFile = (el) => api('/files/content?path=' + encodeURIComponent(el.dataset.path));
const currentFile = (el) => S.files.find((f) => f.path === el.dataset.path);
function moveFile(el) {
  const f = currentFile(el);
  dialog(
    'نقل أو إعادة تسمية',
    `<form data-submit="save-move" data-old="${esc(f.path)}" data-revision="${f.revision}"><label>المسار الجديد<input name="destination" autofocus required maxlength="200" dir="ltr" value="${esc(f.path)}"></label>${formFooter('نقل الملف')}</form>`,
  );
}
const auditLabels = {
  'chat.rename': 'تغيير عنوان محادثة',
  'chat.delete': 'حذف محادثة',
  'plan.created': 'بناء خطة التنفيذ',
  'approval.required': 'طلب إذن',
  'approval.granted': 'منح إذن لمرة واحدة',
  'run.complete': 'اكتمال التنفيذ',
  'run.denied': 'رفض الإذن',
  'run.cancelled': 'إيقاف المهمة',
  'run.expired': 'انتهاء الإذن',
  'memory.create': 'حفظ في الذاكرة',
  'memory.delete': 'حذف من الذاكرة',
  'memory.update': 'تعديل الذاكرة',
  'task.create': 'إنشاء مهمة',
  'task.update': 'تحديث مهمة',
  'task.delete': 'حذف مهمة',
  'file.archive': 'تصدير الملفات',
  'file.read': 'قراءة ملف',
  'file.save': 'حفظ ملف',
  'file.move': 'نقل ملف',
  'file.delete': 'حذف ملف',
  'preferences.update': 'تحديث الإعدادات',
  'credential.save': 'حفظ مفتاح مشفّر',
  'credential.delete': 'إزالة المفتاح',
  'provider.test': 'اختبار مزوّد النموذج',
  'model.download': 'بدء تنزيل نموذج',
  'model.pause': 'إيقاف تنزيل مؤقّت',
  'model.discover': 'جلب دليل النماذج',
  'model.installed': 'اكتمل التحقق من النموذج',
  'model.delete': 'حذف أوزان نموذج',
  'data.import': 'استيراد البيانات',
  'data.export': 'تصدير البيانات',
};
const outcomes = {
  waiting: 'طلب موافقة',
  ok: 'نجاح',
  succeeded: 'اكتمل',
  running: 'بدء',
  failed: 'فشل',
  cancelled: 'توقّف',
};
function showActivity() {
  const body = S.audit
    .map((a) => {
      const label =
        auditLabels[a.event] ||
        (a.event.startsWith('tool.')
          ? S.tools.find((t) => t.name === a.event.slice(5))?.label || 'استدعاء النموذج'
          : a.event.startsWith('run.')
            ? msg(a.event.slice(4))
            : 'عملية');
      return `<div class="log-row"><span class="log-icon">${icon(a.event.startsWith('approval') ? 'shield-check' : a.event.startsWith('tool') ? 'blocks' : 'activity', 18)}</span><div><strong>${esc(label)}</strong><small dir="ltr">${esc(a.event)} ${a.run_id ? ' · ' + esc(a.run_id.slice(0, 8)) : ''}</small></div><div class="grow"></div><span class="badge ${a.outcome === 'failed' ? 'pink' : a.outcome === 'ok' || a.outcome === 'succeeded' ? 'mint' : 'blue'}">${esc(outcomes[a.outcome])}</span><time>${fmtDate(a.created, true)}</time></div>`;
    })
    .join('');
  section(
    'سجل النشاط',
    'آخر 100 حدث. لا يتضمن السجل نصوص الرسائل أو محتوى الملفات أو المفاتيح.',
    button('refresh-cw', 'تحديث', 'refresh-log', 'secondary'),
    body
      ? `<div class="sheet">${body}</div>`
      : empty('activity', 'لا نشاط بعد', 'ستظهر هنا عمليات الأدوات والموافقات وتغييرات الإعدادات.'),
  );
}
function providerForm() {
  const p = activePrefs();
  const available = S.providers.key_source;
  const editKey = !S.demo && available !== 'environment';
  const card = (k, ico, name, desc) =>
    `<label class="provider"><input type="radio" name="provider" value="${k}" data-change="provider" ${p.provider === k ? 'checked' : ''} ${S.demo && k === 'openai' && !S.providers.keyless ? 'disabled' : ''}><div>${icon(ico, 22)}<strong>${name}</strong><small>${desc}</small></div></label>`;
  return `<form id="provider-form" data-submit="save-provider" class="settings-panel card">
    <h3>محرّك الذكاء الاصطناعي</h3>
    <button type="button" class="library-entry" data-do="go" data-page="library"><span class="tile lavender">${icon('layers-3', 21)}</span><span><b>مكتبة النماذج</b><small>${S.android ? 'تنزيل وتشغيل محلي بلا مفتاح، أو اختيار نموذج من خادمك.' : 'اكتشف نماذج Ollama وخادمك المتوافق ودليل OpenRouter.'}</small></span>${icon('chevron-left', 18)}</button>
    ${S.android ? '<button type="button" class="endpoint-button" data-do="device-addresses">تعديل عناوين المزوّدين</button>' : ''}
    <div class="providers ${S.android ? 'phone-providers' : ''}">${S.android ? card('device', 'cpu', 'على الهاتف', 'بلا مفتاح أو خادم') : ''}${card('ollama', 'cpu', 'Ollama', S.android ? 'يتطلّب خدمة منفصلة' : 'نموذج محلي')}${card('openai', 'cloud', 'OpenAI-compatible', S.demo ? 'واجهة متوافقة محلية' : 'واجهة مزوّد سحابي')}${card('offline', 'blocks', 'أدوات فقط', 'دون نموذج لغوي')}</div>
    ${S.android ? `<div id="device-fields" ${p.provider === 'device' ? '' : 'hidden'}><p>${S.providers.device?.ready ? `النموذج: <bdi>${esc(S.providers.device.name)}</bdi>` : 'نزّل نموذجًا وفعّله أولًا من المكتبة.'} يعمل محليًا بحد أقصى 768 رمز إخراج و3072 رمز سياق، وقد يقل الحد حسب النموذج.</p><button class="text-btn" type="button" data-do="go" data-page="library">اختيار نموذج على الهاتف</button></div>` : ''}
    <div id="ollama-fields" ${p.provider === 'ollama' ? '' : 'hidden'}><label>اسم نموذج Ollama<div class="input-line"><input dir="ltr" name="ollama_model" maxlength="120" required list="local-models" autocomplete="off" value="${esc(p.ollama_model)}">${ib('refresh-cw', 'تحديث القائمة', 'load-local')}</div></label>
      <datalist id="local-models">${(S.models || []).map((key) => option(key, key, null)).join('')}</datalist>
      <small id="ollama-hint">${S.models?.length ? 'اختر من النماذج المثبّتة أو أدخل الاسم كاملًا.' : 'شغّل خدمة Ollama وثبّت النموذج أولًا، ثم حدّث القائمة.'}</small>
      <p class="endpoint">عنوان الخادم: <bdi>${esc(S.providers.ollama)}</bdi></p></div>
    <div id="openai-fields" ${p.provider === 'openai' ? '' : 'hidden'}>
      <label>اسم النموذج لدى المزوّد<input required name="openai_model" maxlength="120" dir="ltr" value="${esc(p.openai_model)}"></label>
      <p class="endpoint">عنوان الخدمة: <bdi>${esc(S.providers.openai)}</bdi></p>
      <p class="notice">${S.android ? 'تحقّق من العنوان قبل إضافة مفتاحك.' : 'يُحدَّد العنوان في <bdi>REM_OPENAI_BASE_URL</bdi> على الخادم.'} يطلب الوكيل تأكيد كل رسالة قبل إرسالها إلى هذا المزوّد.</p>
    </div>
    <div id="gen-fields" ${p.provider === 'offline' ? 'hidden' : ''}>
      <div class="form-grid"><label>حدّ رموز الإخراج<input dir="ltr" type="number" step="1" required min="64" max="4096" name="max_tokens" value="${p.max_tokens}"></label>
      <label>درجة الإبداع<input dir="ltr" type="number" step="0.05" min="0" max="1.5" required name="temperature" value="${p.temperature}"></label></div>
      <small>يستخدم الاختبار رسالة قصيرة ثابتة دون سجل محادثتك. قد تُطبّق رسوم عند استعمال خادم خارجي.</small>
      <div id="probe" role="status"></div>
    </div>
    <footer><button type="submit" class="primary">${icon('save', 17)}حفظ الإعدادات</button>
    <button id="probe-btn" type="button" class="secondary" data-do="probe" ${p.provider === 'offline' ? 'hidden' : ''}>${icon('cable', 17)}اختبار الاتصال</button></footer>
  </form>
  <form class="settings-panel card" data-submit="save-key" autocomplete="off"><div class="setting-title">${icon('key-round', 20)}<h3>مفتاح API</h3><span class="grow"></span><span class="badge">${S.demo ? 'مغلق في المعاينة' : { none: 'غير مضبوط', vault: 'محفوظ ومشفّر', locked: 'مقفل', environment: 'من متغيّرات البيئة' }[available]}</span></div>
    ${
      editKey
        ? `<label>مفتاح المزوّد المتوافق<input name="key" type="password" autocomplete="new-password" dir="ltr" minlength="6" maxlength="1024" required placeholder="${available === 'vault' ? 'Enter replacement key' : 'API key'}"></label>
    <small>تُحفظ القيمة مشفّرة ${S.android ? 'على هاتفك باستخدام Android Keystore' : 'على خادمك'}، ولا تُعاد إلى الواجهة أو التصدير. تحقّق من العنوان قبل الحفظ: <bdi>${esc(S.providers.openai)}</bdi></small>
    <footer><button type="submit" class="secondary">حفظ المفتاح</button>${['vault', 'locked'].includes(available) ? button('trash-2', 'إزالة المفتاح', 'delete-key', 'secondary red') : ''}</footer>`
        : `<p>${S.demo ? 'المعاينة تستخدم محركًا محليًا ولا تستقبل مفاتيح. أدخل مفتاحك الجديد فقط في نسختك الخاصة.' : 'يدار المفتاح على الخادم عبر REM_OPENAI_API_KEY ولا يمكن استبداله من المتصفح.'}</p>`
    }</form>`;
}
function behaviorForm() {
  return `<form class="settings-panel card" data-submit="save-language"><div class="setting-title">${icon('languages', 21)}<h3>لغة الردود</h3></div>
    <label>اللغة المفضّلة<select name="language">${Object.entries(languages)
      .map(([k, v]) => option(k, v, S.preferences.language))
      .join('')}</select></label>
    <small>يستنتج الوضع التلقائي لغة الرسالة. تظل واجهة التطبيق عربية، وتتأثر جودة الردود بالنموذج المختار.</small>
    <footer><button type="submit" class="primary">حفظ اللغة</button></footer></form>
    <div class="settings-panel card"><div class="setting-title">${icon('brain', 21)}<h3>تخصيص السياق</h3><span class="grow"></span>${switcher(S.preferences.recall_memory, 'data-do="toggle-recall"', 'الاسترجاع التلقائي')}</div><p>السماح بإضافة ما يصل إلى أربع معلومات وتفضيلات مرتبطة بالاستعلام إلى سياق النموذج. لا يشمل هذا الخيار رسائل المحادثة الحالية.</p></div>`;
}
function dataForm() {
  return `<div class="settings-panel card"><div class="setting-title">${icon('database-backup', 22)}<h3>نسخة من بياناتك</h3></div>
    <p>يتضمن ملف JSON المحادثات والذاكرة والمهام والملفات النصية. تُستبعد المفاتيح وسياسات الوصول وسجلات العمليات وخطط التنفيذ.</p>
    <p class="notice">الملف غير مشفّر. خزّنه في مكان آمن. الحدّ الأقصى للنسخة الواحدة 4 ميبيبايت.</p>
    <footer>${button('download', 'تصدير البيانات', 'backup', 'primary')}${button('upload', 'استيراد نسخة', 'restore', 'secondary')}</footer></div>
    <div class="settings-panel card"><h3>الاستيراد والدمج</h3><p>تُضاف المحادثات المستوردة كسجلات جديدة دون إعادة تنفيذ أي أمر. يتم تخطّي المعلومات والمهام المكرّرة والملفات التي تحمل المسار نفسه.</p></div>`;
}
function showSettings() {
  const tabs = {
    models: ['cpu', 'النماذج و API'],
    behavior: ['languages', 'اللغة والسياق'],
    data: ['database', 'البيانات'],
  };
  const nav = Object.entries(tabs)
    .map(
      ([id, [ico, label]]) =>
        `<button type="button" class="${S.section === id ? 'selected' : ''}" data-do="settings-tab" data-tab="${id}">${icon(ico, 17)}${label}</button>`,
    )
    .join('');
  section(
    'الإعدادات',
    'اضبط محرّك الوكيل واللغة والبيانات بما يناسب طريقة عملك.',
    '',
    `<div class="tabs">${nav}</div>${S.section === 'models' ? providerForm() : S.section === 'behavior' ? behaviorForm() : dataForm()}`,
  );
}
function collectProvider() {
  const data = Object.fromEntries(new FormData($('#provider-form')));
  return {
    ...S.preferences,
    ...data,
    max_tokens: Number(data.max_tokens),
    temperature: Number(data.temperature),
  };
}
function providerChanged(el) {
  if ($('#device-fields')) $('#device-fields').hidden = el.value !== 'device';
  $('#ollama-fields').hidden = el.value !== 'ollama';
  $('#openai-fields').hidden = el.value !== 'openai';
  for (const sel of ['#gen-fields', '#probe-btn']) $(sel).hidden = el.value === 'offline';
  $('#probe').textContent = '';
}
async function probe(el) {
  if (!$('#provider-form').reportValidity()) return;
  const data = collectProvider();
  if (S.android && data.provider === 'device' && !S.providers.device?.ready) {
    await go('library');
    return;
  }
  const box = $('#probe');
  el.disabled = true;
  box.className = 'waiting';
  box.textContent = 'جارٍ إرسال رسالة اختبار قصيرة...';
  try {
    const result = await write('/providers/test', 'POST', data);
    box.className = 'ok';
    box.textContent = `استجاب ${result.model} بنجاح خلال ${result.latency_ms} ms.`;
  } catch (e) {
    box.className = 'red';
    box.textContent = msg(e.code);
  } finally {
    el.disabled = false;
  }
}
async function backup() {
  if (
    !(await ask(
      'تصدير نسخة غير مشفّرة؟',
      'ستشمل النسخة نصوص المحادثات والملفات. لا تشاركها مع جهات غير موثوقة.',
      'تنزيل',
    ))
  )
    return;
  const data = await write('/export', 'GET');
  download(
    'redouane-' + new Date().toISOString().slice(0, 10) + '.json',
    S.android ? data : JSON.stringify(data),
    'application/json',
  );
}
$('#backup-picker').addEventListener('change', async (e) => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  if (file.size > 4 * 1024 * 1024) {
    notify(msg('body_too_large'), 'bad');
    return;
  }
  let data;
  try {
    data = JSON.parse(await file.text());
  } catch {
    notify('ملف JSON غير صالح.', 'bad');
    return;
  }
  if (
    !(await ask(
      'استيراد ودمج البيانات؟',
      'تأكّد من أن النسخة من مصدر موثوق. قد تؤثر الذاكرة المستوردة في ردود النموذج.',
      'استيراد',
    ))
  )
    return;
  try {
    const result = await write('/import', 'POST', data);
    await sync();
    sidebar();
    notify(
      `المحادثات: ${result.conversations}، الذاكرة: ${result.memories}، المهام: ${result.tasks}، الملفات: ${result.files}، المتخطّاة: ${result.skipped}`,
    );
  } catch (err) {
    fail(err);
  }
});
actions({
  'render-section': () =>
    ({
      tasks: showTasks,
      memory: showMemory,
      agents: showAgents,
      tools: showTools,
      files: showFiles,
      activity: showActivity,
      settings: showSettings,
    })[S.page](),
  'add-task': (el) => taskForm({ status: el.dataset.status || 'todo' }),
  'edit-task': (el) => taskForm(getTask(el)),
  'save-task': async (form, data) => {
    const id = form.dataset.id;
    await write('/tasks' + (id ? '/' + id : ''), id ? 'PUT' : 'POST', Object.fromEntries(data));
    await refreshTasks();
    close();
    notify('تم حفظ المهمة');
  },
  'move-task': async (el) => {
    const { title, details, priority } = getTask(el);
    try {
      await write('/tasks/' + el.dataset.id, 'PUT', { title, details, priority, status: el.value });
    } finally {
      await refreshTasks();
    }
  },
  'launch-task': (el) => {
    const t = getTask(el);
    return call('start-draft', [t.title, t.details].filter(Boolean).join('\n'), 'auto', null, t.id);
  },
  'delete-task': async (el) => {
    if (!(await ask('حذف المهمة؟', 'لن يتم حذف المحادثة المرتبطة بها.', 'حذف', true))) return;
    await write('/tasks/' + el.dataset.id, 'DELETE');
    await refreshTasks();
    notify('تم الحذف');
  },
  'find-memory': async (el) => {
    const seq = ++memorySeq;
    const list = await api('/memories?q=' + encodeURIComponent(el.value));
    if (seq === memorySeq && $('#memories')) $('#memories').innerHTML = memoryCards(list);
  },
  'memory-form': memoryForm,
  'add-memory': () => memoryForm(),
  'edit-memory': (el) => memoryForm(S.memories.find((m) => m.id === el.dataset.id)),
  'save-memory': async (form, data) => {
    const id = form.dataset.id;
    await write('/memories' + (id ? '/' + id : ''), id ? 'PUT' : 'POST', Object.fromEntries(data));
    if (S.page === 'memory') {
      ++memorySeq;
      S.memories = await api('/memories');
      if (S.page === 'memory') showMemory();
    }
    close();
    notify('تم الحفظ في الذاكرة');
  },
  'toggle-recall': async () => {
    await savePrefs({ recall_memory: !S.preferences.recall_memory });
    render();
  },
  'delete-memory': async (el) => {
    if (
      !(await ask(
        'حذف هذه المعلومة؟',
        'ستتوقف استعادتها من الذاكرة. لا يحذف هذا الإجراء الرسائل السابقة التي تحتويها.',
        'حذف',
        true,
      ))
    )
      return;
    await write('/memories/' + el.dataset.id, 'DELETE');
    await go('memory');
    notify('حُذفت المعلومة');
  },
  'agent-switch': (el) => toggleList(el, 'disabled_agents'),
  'agent-tools': (el) => {
    owner = el.dataset.key;
    return go('tools');
  },
  owner: (el) => {
    owner = el.value;
    updateTools();
  },
  'tool-search': updateTools,
  'tool-switch': (el) => toggleList(el, 'disabled_tools'),
  'tool-policy': (el) => toggleList(el, 'confirm_tools'),
  'try-tool': (el) => call('start-draft', S.tools.find((t) => t.name === el.dataset.key).example),
  'file-form': fileForm,
  'new-file': () => fileForm(),
  'import-file': () => $('#file-import').click(),
  'file-import': async (el) => {
    const f = el.files[0];
    el.value = '';
    if (f) fileForm(await readText(f));
  },
  'query-file': (el) => {
    $('#files').innerHTML = fileList(
      S.files.filter((f) => f.path.toLowerCase().includes(el.value.toLowerCase())),
    );
  },
  'open-file': async (el) => fileForm(await getFile(el)),
  'save-file': async (form, data) => {
    const revision = form.dataset.revision || null;
    if (revision && !(await ask('حفظ التغييرات؟', 'ستحل النسخة الجديدة محل محتوى الملف الحالي.', 'حفظ')))
      return;
    await write('/files/content', 'PUT', { ...Object.fromEntries(data), revision });
    await refreshFiles();
    close();
    notify('تم حفظ الملف');
  },
  'move-file': moveFile,
  'save-move': async (form, data) => {
    await write('/files/move', 'POST', {
      path: form.dataset.old,
      destination: data.get('destination'),
      revision: form.dataset.revision,
    });
    await refreshFiles();
    close();
    notify('تم نقل الملف');
  },
  'chat-file': async (el) => {
    const { path, content } = await getFile(el);
    return call('start-draft', '', path.endsWith('.py') ? 'analyze_code' : 'summarize', { path, content });
  },
  'archive-files': async () => {
    if (
      !(await ask(
        'تصدير مساحة العمل؟',
        'سيتضمّن الأرشيف جميع الملفات النصية ومساراتها. راجع الشيفرة قبل تشغيلها على جهازك.',
        'تنزيل ZIP',
      ))
    )
      return;
    download('workspace.zip', await write('/files/archive', 'GET'), 'application/zip');
  },
  'download-file': async (el) => {
    const f = await getFile(el);
    download(f.path.split('/').pop(), f.content);
  },
  'delete-file': async (el) => {
    const f = currentFile(el);
    if (!(await ask('حذف الملف نهائيًا؟', f.path, 'حذف', true))) return;
    await write('/files/content?path=' + encodeURIComponent(f.path) + '&revision=' + f.revision, 'DELETE');
    await go('files');
    notify('تم حذف الملف');
  },
  'refresh-log': () => go('activity'),
  'backup-settings': () => {
    S.section = 'data';
    return go('settings');
  },
  'settings-tab': (el) => {
    S.section = el.dataset.tab;
    showSettings();
  },
  provider: providerChanged,
  probe: probe,
  'save-provider': async () => {
    const p = collectProvider();
    if (S.android && p.provider === 'device' && !S.providers.device?.ready) return go('library');
    await savePrefs(p);
    if (p.provider === 'ollama') await call('load-models');
    notify('تم حفظ إعدادات المحرّك');
  },
  'load-local': async (el) => {
    el.disabled = true;
    await call('load-models');
    el.disabled = false;
    if (!$('#local-models')) return;
    $('#local-models').innerHTML = (S.models || []).map((key) => option(key, key, null)).join('');
    $('#ollama-hint').textContent = S.models?.length
      ? 'النماذج المثبّتة: ' + S.models.join(' · ')
      : S.models === null
        ? 'الخدمة غير متاحة. شغّل Ollama وحاول مجددًا.'
        : 'لم يتم تثبيت نموذج بعد.';
  },
  'save-language': async (form, data) => {
    await savePrefs({ language: data.get('language') });
    notify('تم تحديث لغة الردود');
  },
  'save-key': async (form, data) => {
    if (
      !(await ask(
        'حفظ مفتاح المزوّد؟',
        'سيرتبط حصريًا بالعنوان ' + S.providers.openai + ' ويستبدل أي مفتاح محفوظ محليًا.',
        'حفظ',
      ))
    )
      return;
    try {
      await write('/credentials', 'PUT', { key: data.get('key') });
    } finally {
      form.reset();
    }
    await sync();
    showSettings();
    notify('حُفظ المفتاح مشفّرًا');
  },
  'delete-key': async () => {
    if (
      !(await ask(
        'إزالة مفتاح API؟',
        'لن يُحذف المفتاح من حساب المزوّد. هذه العملية تزيل النسخة المحلية فقط.',
        'إزالة',
        true,
      ))
    )
      return;
    await write('/credentials', 'DELETE');
    await sync();
    showSettings();
    notify('تمت إزالة المفتاح');
  },
  backup: backup,
  restore: () => $('#backup-picker').click(),
});
