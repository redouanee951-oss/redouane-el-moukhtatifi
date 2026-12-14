import {
  $,
  S,
  icon,
  ib,
  esc,
  short,
  api,
  write,
  sync,
  setAuth,
  msg,
  actions,
  call,
  go,
  sidebar,
  topbar,
  render,
  popup,
  hidePopup,
  dialog,
  close,
  ask,
  notify,
  settings,
  formatModel,
  endpointModel,
  providerName,
  savePrefs,
  empty,
} from './ui.js';
import './chat.js';
import './pages.js';
import './library.js';
import './center.js';

if ('serviceWorker' in navigator) {
  void navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch((error) => {
    console.warn('Service worker registration failed', error);
  });
}

const sections = {
  chat: ['message-square-text', 'المحادثة'],
  tasks: ['square-check-big', 'المهام'],
  memory: ['brain', 'الذاكرة'],
  agents: ['bot', 'الوكلاء'],
  tools: ['blocks', 'الأدوات'],
  files: ['folder-open', 'الملفات'],
  library: ['layers-3', 'مكتبة النماذج'],
  center: ['sparkles', 'AI Model Center'],
  council: ['users', 'الوكيل الموحّد (Multi-AI)'],
  keys: ['key-round', 'API Keys Manager'],
  diagnostics: ['activity', 'AI Diagnostics'],
  settings: ['settings', 'الإعدادات'],
  activity: ['activity', 'سجل النشاط'],
};
const small = () => matchMedia('(max-width:850px)').matches;
let revision = 0;
function theme() {
  document.documentElement.dataset.theme = S.dark ? 'dark' : 'light';
  $('meta[name=theme-color]').content = S.dark ? '#12141d' : '#ffffff';
}
theme();
function brand() {
  return `<button class="brand" data-do="new" title="${esc(S.name)}"><img src="/static/assets/brand.svg" width="40" height="40" alt=""><span dir="ltr"><strong>REDOUANE</strong><small>EL MOUKHTATIFI</small></span></button>`;
}
function history(items = S.conversations) {
  return items
    .map(
      (c) => `<div class="history-item ${S.page === 'chat' && S.cid === c.id ? 'current' : ''}">
    <button type="button" data-do="open-chat" data-id="${c.id}" title="${esc(c.title)}">${icon(c.status === 'waiting' ? 'shield-alert' : c.active_run ? 'loader-circle' : 'message-square', 16)}<span dir="auto">${esc(c.title)}</span></button>
    ${ib('ellipsis', 'خيارات المحادثة', 'chat-options', `data-id="${c.id}"`, 16)}</div>`,
    )
    .join('');
}
function renderSidebar() {
  const before = $('#recent')?.scrollTop || 0;
  const count = S.tasks.filter((t) => t.status !== 'done').length;
  const recent = $('#recent');
  // Keep the navigation controls stable while an asynchronous run finishes.
  if (recent) {
    document.querySelectorAll('#sidebar .nav').forEach((button) => {
      const selected = button.dataset.page === S.page;
      button.classList.toggle('selected', selected);
      if (selected) button.setAttribute('aria-current', 'page');
      else button.removeAttribute('aria-current');
      if (button.dataset.page === 'tasks') {
        button.querySelector('.count')?.remove();
        if (count) button.insertAdjacentHTML('beforeend', `<b class="count">${count}</b>`);
      }
    });
    const snapshot = JSON.stringify([S.page, S.cid, S.conversations]);
    if (recent.dataset.state !== snapshot) {
      recent.innerHTML = S.conversations.length
        ? history()
        : `<div class="history-hint">لا توجد محادثات بعد</div>`;
      recent.dataset.state = snapshot;
      recent.scrollTop = before;
    }
    return;
  }
  $('#sidebar').innerHTML = `
    <div class="brand-row">${brand()}${ib('panel-right', 'طيّ القائمة', 'sidebar', '', 19)}</div>
    <div class="side-content">
      <button class="new-chat" data-do="new">${icon('plus', 20)}<strong>محادثة جديدة</strong><kbd dir="ltr">${navigator.platform.includes('Mac') ? '⌘' : 'Ctrl'} K</kbd></button>
      <nav class="nav-list">${Object.entries(sections)
        .slice(0, 11)
        .map(
          ([id, [ico, label]]) => `
        <button class="nav ${S.page === id ? 'selected' : ''}" data-do="go" data-page="${id}" ${S.page === id ? 'aria-current="page"' : ''}>${icon(ico)}<span>${label}</span>${id === 'tasks' && count ? `<b class="count">${count}</b>` : ''}</button>`,
        )
        .join('')}
      </nav>
      <div class="side-line"></div>
      <div class="recent-header"><span>المحادثات الأخيرة</span>${ib('search', 'البحث في المحادثات', 'find-chat', '', 17)}</div>
      <div id="recent">${S.conversations.length ? history() : `<div class="history-hint">لا توجد محادثات بعد</div>`}</div>
    </div>
    <div class="side-bottom">
      <button class="nav ${S.page === 'settings' ? 'selected' : ''}" data-do="go" data-page="settings">${icon('settings')}<span>الإعدادات</span>${icon('chevron-left', 15)}</button>
      <div class="side-line"></div>
      <button class="profile" data-do="about" title="حول المشروع"><div class="avatar" dir="ltr">RM</div><span><b dir="ltr">${esc(S.founder)}</b><small>المؤسس والمطوّر</small></span>${icon('chevrons-up-down', 15)}</button>
    </div>`;
  $('#recent').scrollTop = before;
}
function renderHeader() {
  const p = S.preferences;
  const phone = p.provider === 'device',
    local = p.provider === 'ollama',
    offline = p.provider === 'offline';
  const ready = phone
    ? S.providers.device?.ready
    : local
      ? S.models?.includes(p.ollama_model)
      : offline || ['environment', 'vault'].includes(S.providers.key_source) || S.providers.keyless;
  const unknown = local && S.models === undefined;
  const hint = phone
    ? ready
      ? 'توليد محلي بلا مفتاح'
      : 'نزّل نموذجًا على هاتفك'
    : unknown
      ? 'جارٍ التحقق'
      : ready
        ? local
          ? 'النموذج متاح محليًا'
          : offline
            ? 'الأدوات جاهزة'
            : 'المزوّد مهيّأ'
        : local
          ? 'تحقّق من Ollama'
          : 'أضف مفتاح API';
  const providerLabel = phone
    ? 'على الهاتف'
    : local
      ? 'محلي'
      : offline
        ? 'دون نموذج'
        : S.demo
          ? 'متوافق'
          : 'سحابي';
  const model = endpointModel(p);
  $('#topbar').innerHTML = `
    <div class="header-start">
      <button class="ib reveal" data-do="sidebar" title="فتح القائمة" aria-label="فتح القائمة">${icon(small() ? 'menu' : 'panel-right-open', 21)}</button>
      ${
        S.page === 'chat'
          ? `<button class="model-switch" data-do="model-menu" title="اختيار النموذج · ${esc(providerName(p.provider))}">
        <span class="model-icon">${icon(phone ? 'cpu' : local ? 'layers-3' : offline ? 'blocks' : 'cloud', 21)}</span>
        <strong dir="auto">${esc(formatModel(model))}</strong>${icon('chevron-down', 16)}</button>
        <button class="status-chip ${ready ? '' : 'unready'}" data-do="go" data-page="library" title="${esc(hint)}"><span class="status-dot"></span>${ready || unknown ? providerLabel : local ? 'غير متصل' : 'إعداد'}</button>`
          : `<button class="page-label" data-do="go" data-page="chat">${icon('message-square-text', 18)}<span>المحادثة</span></button>${icon('chevron-left', 15)}<b class="active-page">${sections[S.page][1]}</b>`
      }
    </div>
    <div class="header-end">
      <button type="button" class="activity-link ${S.page === 'activity' ? 'highlighted' : ''}" data-do="go" data-page="activity" title="سجل النشاط">${icon('activity', 19)}<span>سجل النشاط</span></button>
      <i></i>${ib(S.dark ? 'sun' : 'moon', S.dark ? 'الوضع النهاري' : 'الوضع الليلي', 'theme', '', 20)}${ib('circle-help', 'المساعدة ودليل الأوامر', 'guide', '', 20)}
    </div>`;
}
async function models() {
  if (!S.providers.ollama) return;
  try {
    S.models = (await api('/providers/ollama')).models;
  } catch {
    S.models = null;
  }
  topbar();
}
async function navigate(page, cid = null) {
  if (!sections[page]) return;
  hidePopup();
  document.body.classList.remove('drawer');
  if ($('#modal').open) close();
  const id = ++revision;
  if (page === 'chat' && !cid && S.cid && S.page !== 'chat') cid = S.cid;
  if (page === 'chat' && S.cid !== cid) {
    S.cid = cid;
    S.draft = '';
    S.mode = 'auto';
    S.attachment = null;
    S.taskID = null;
    S.chat = null;
  }
  S.page = page;
  sidebar();
  topbar();
  $('#surface').className = page === 'chat' ? 'chat-surface' : 'content-surface';
  if (page === 'chat' && cid) {
    const chat = await api('/conversations/' + cid);
    if (id !== revision) return;
    S.chat = chat;
  }
  if (page === 'memory' || page === 'files' || page === 'activity' || page === 'tasks') {
    const key = { memory: 'memories', files: 'files', activity: 'audit', tasks: 'tasks' }[page];
    const response = await api('/' + key);
    if (id !== revision) return;
    S[key] = response;
  }
  await render();
  $('#surface').scrollTop = 0;
  document.title = page === 'chat' ? S.name : `${sections[page][1]} · ${S.name}`;
}
function findChat() {
  dialog(
    'المحادثات الأخيرة',
    `<div class="filter">${icon('search', 18)}<input type="search" autocomplete="off" data-input="query-chat" placeholder="ابحث في عناوين المحادثات..." autofocus></div>
    <div id="history-dialog">${history() || empty('messages-square', 'ليست لديك محادثات بعد', 'ستظهر هنا عند إرسال أول رسالة.')}</div>`,
  );
}
function modelMenu(el) {
  const p = S.preferences;
  const list = [...new Set([...(S.models || []), p.ollama_model])];
  const opts = list.map((m) => ['ollama', m]);
  if (S.providers.device?.ready) opts.unshift(['device', p.device_model]);
  opts.push(['openai', p.openai_model], ['offline', 'الأدوات المحلية']);
  popup(
    el,
    `<button data-do="go" data-page="library">${icon('layers-3', 19)}<span class="stack"><b>مكتبة النماذج</b><small>${S.android ? 'تنزيل بلا مفتاح أو ربط مزوّد' : 'اكتشاف النماذج المحلية والسحابية'}</small></span>${icon('chevron-left', 16)}</button><hr>
    <div class="pop-title">اختيار المحرّك</div>
    ${opts.map(([key, model]) => `<button data-do="choose-provider" data-provider="${key}" data-model="${esc(model)}">${icon(['ollama', 'device'].includes(key) ? 'cpu' : key === 'openai' ? 'cloud' : 'blocks', 19)}<span class="stack"><b dir="auto">${esc(formatModel(short(model, 32)))}</b><small>${esc(providerName(key))}</small></span>${p.provider === key && (model === endpointModel(p) || key === 'offline') ? icon('check', 18) : ''}</button>`).join('')}
    <hr><button data-do="model-settings">${icon('sliders-horizontal', 17)}إعدادات النماذج و API</button>`,
    274,
  );
}
async function chooseProvider(el) {
  const provider = el.dataset.provider;
  if (
    provider === 'openai' &&
    !['environment', 'vault'].includes(S.providers.key_source) &&
    !S.providers.keyless
  ) {
    S.section = 'models';
    await go('settings');
    notify('اضبط مفتاح API من قسم إعدادات النماذج.', 'bad');
    return;
  }
  await savePrefs({ provider, ...(provider === 'ollama' ? { ollama_model: el.dataset.model } : {}) });
  if (S.android && S.page === 'chat' && !S.cid) await render();
  notify('تم تغيير المحرّك');
}
function guide() {
  dialog(
    'دليل البدء السريع',
    `<article class="guide prose">
    <h3>ابدأ بطلب واحد</h3><p>اكتب سؤالك أو اختر أداة محدّدة تحت حقل الرسالة. يعمل الحساب والملفات والتحليل والتلخيص دون نموذج. لإنشاء نصوص وأكواد، اختر نموذجًا في الإعدادات.</p>
    <h3>نفّذ عدة خطوات</h3><p>اربط أوامر واضحة بالرمز <bdi class="token">|&gt;</bdi> لتمرير النتيجة. مثال: قراءة ملف محفوظ ثم تلخيصه وتصدير تقرير.</p>
    <pre dir="ltr">/read notes.txt |&gt; /summary |&gt; /report result.md</pre>
    <p>يمكن أيضًا اختيار «تخطيط وتنفيذ» واقتراح الخطوات باستخدام نموذج يدعم JSON. التنفيذ الحساس يتوقف للمراجعة. تحقق من المعطيات الظاهرة قبل الموافقة.</p>
    <h3>المرفقات والخصوصية</h3><p>يمكن إرفاق ملف نصي واحد بصيغة UTF-8 حتى 100 كيلوبايت. لا يُحفظ في صفحة الملفات إلا باختيارك. عند استخدام نموذج بعيد، راجع محتوى الطلب كاملًا قبل الإرسال، بما فيه سياق المحادثة.</p>
    ${S.demo ? '<p class="notice">هذه معاينة معزولة لكل جلسة تبويب. لا تضع فيها بيانات سرية. لتشغيل دائم استخدم النسخة المحلية.</p>' : ''}
    ${S.android ? '<h3>على هاتفك</h3><p>أرسل بالضغط على السهم، أو اضغط Enter لبدء سطر جديد. يعمل الوكيل على هاتفك دون خادم حاسوب. تحتاج المحادثة الحرّة إلى مزوّد تختاره من الإعدادات.</p>' : '<h3>اختصارات</h3><p><kbd>Enter</kbd> للإرسال، <kbd dir="ltr">Shift + Enter</kbd> لسطر جديد، <kbd dir="ltr">Ctrl + K</kbd> لمحادثة جديدة.</p>'}
    <footer><button class="primary" data-do="go" data-page="tools">استكشف الأدوات</button><button class="secondary" data-do="model-settings">إعدادات النماذج</button></footer>
    </article>`,
    true,
  );
}
function about() {
  dialog(
    'حول المشروع',
    `<div class="about"><img src="/static/assets/brand.svg" width="68" height="68" alt=""><h3 dir="ltr">${esc(S.name)}</h3><div class="badge">الإصدار <bdi>${esc(S.version)}${S.android ? ' · Android' : ''}</bdi></div><p>وكيل ذكاء اصطناعي مفتوح المصدر، يربط النماذج المحلية والسحابية بأدوات قابلة للتحكم.</p><small>المطوّر والمؤسس</small><b dir="ltr">${esc(S.founder)}</b><p dir="ltr">© 2027 ${esc(S.founder)} · MIT</p></div><footer><button class="primary" data-do="guide">دليل الاستخدام</button></footer>`,
  );
}
actions({
  navigate: navigate,
  'render-sidebar': renderSidebar,
  'render-header': renderHeader,
  'load-models': models,
  'render-page': () =>
    call(
      S.page === 'library'
        ? 'render-library'
        : S.page === 'center'
          ? 'render-center'
          : S.page === 'council'
            ? 'render-council'
            : S.page === 'keys'
            ? 'render-keys'
            : S.page === 'diagnostics'
              ? 'render-diagnostics'
              : S.page === 'chat'
                ? 'render-chat'
                : 'render-section',
    ),
  new: () => {
    S.cid = null;
    S.chat = null;
    S.attachment = null;
    S.taskID = null;
    S.draft = '';
    S.mode = 'auto';
    return go('chat');
  },
  'open-chat': (el) => go('chat', el.dataset.id),
  sidebar: () => {
    if (small()) document.body.classList.toggle('drawer');
    else {
      document.body.classList.toggle('collapsed');
      settings('collapsed', document.body.classList.contains('collapsed') ? 'yes' : 'no');
    }
  },
  theme: () => {
    S.dark = !S.dark;
    settings('theme', S.dark ? 'dark' : 'light');
    theme();
    topbar();
  },
  'model-menu': modelMenu,
  'choose-provider': chooseProvider,
  'model-settings': () => {
    S.section = 'models';
    return go('settings');
  },
  guide: guide,
  about: about,
  'find-chat': findChat,
  'query-chat': (el) => {
    const found = S.conversations.filter((c) =>
      c.title.toLocaleLowerCase().includes(el.value.toLocaleLowerCase()),
    );
    $('#history-dialog').innerHTML = history(found) || empty('search', 'لا توجد نتائج مطابقة');
  },
  'chat-options': (el) => {
    if ($('#modal').open) {
      close();
      return;
    }
    const id = el.dataset.id;
    popup(
      el,
      `<button data-do="rename-chat" data-id="${id}">${icon('pencil-line', 17)}تغيير العنوان</button><button data-do="delete-chat" data-id="${id}" class="red">${icon('trash-2', 17)}حذف المحادثة</button>`,
      187,
      'left',
    );
  },
  'rename-chat': (el) => {
    const c = S.conversations.find((c) => c.id === el.dataset.id);
    dialog(
      'تغيير عنوان المحادثة',
      `<form data-submit="save-title" data-id="${c.id}"><label>العنوان<input autofocus required maxlength="140" name="title" dir="auto" value="${esc(c.title)}"></label><footer><button class="primary" type="submit">حفظ</button></footer></form>`,
    );
  },
  'save-title': async (form, data) => {
    await write('/conversations/' + form.dataset.id, 'PUT', { title: data.get('title') });
    close();
    await sync();
    sidebar();
    notify('تم تحديث العنوان');
  },
  'delete-chat': async (el) => {
    if (
      !(await ask(
        'حذف المحادثة؟',
        'ستُحذف الرسائل وخطوات التنفيذ نهائيًا. لن تتأثر الملفات والمعلومات المحفوظة في الذاكرة.',
        'حذف',
        true,
      ))
    )
      return;
    await write('/conversations/' + el.dataset.id, 'DELETE');
    await sync();
    sidebar();
    if (el.dataset.id === S.cid) await call('new');
    notify('حُذفت المحادثة');
  },
  unlock: async (form, data) => {
    setAuth(data.get('token'));
    form.reset();
    await boot();
  },
  'retry-init': () => boot(),
});
window.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') document.body.classList.remove('drawer');
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k' && !$('dialog[open]')) {
    e.preventDefault();
    call('new');
  }
});
window.addEventListener('resize', () => {
  if (!small()) document.body.classList.remove('drawer');
});
$('#modal').addEventListener('cancel', (e) => {
  if ($('#modal').classList.contains('login')) e.preventDefault();
});
async function boot() {
  try {
    await sync();
    close();
    $('#startup').hidden = true;
    $('#app').hidden = false;
    if (!small() && settings('collapsed') === 'yes') document.body.classList.add('collapsed');
    S.models = undefined;
    await navigate('chat');
    if (
      S.preferences.provider === 'ollama' &&
      /^(https?:\/\/)(127\.0\.0\.1|localhost|\[::1\])([:/]|$)/i.test(S.providers.ollama)
    )
      models();
  } catch (e) {
    if (e.code === 'auth_required') {
      const wasOpen = $('#modal').open;
      dialog(
        'تسجيل الدخول',
        `<form data-submit="unlock"><p>أدخل رمز الدخول الذي ضبطته في متغيّر الخادم <bdi>REM_AUTH_TOKEN</bdi>.</p>
        <label>رمز الدخول<input required type="password" name="token" dir="ltr" autofocus autocomplete="current-password"></label>
        ${wasOpen ? `<small class="red">${esc(msg(e.code))}</small>` : ''}<footer><button class="primary" type="submit">دخول</button></footer></form>`,
      );
      $('#modal').className = 'login';
    } else {
      $('#startup').innerHTML =
        `${icon('cloud-off', 34)}<p>${esc(msg(e.code))}</p><button class="primary" data-do="retry-init">إعادة المحاولة</button>`;
    }
  }
}
boot();
