// Model library. All network requests are explicit user actions, never search-as-you-type.
import {
  $,
  S,
  api,
  write,
  sync,
  actions,
  ask,
  call,
  close,
  dialog,
  empty,
  esc,
  fail,
  go,
  icon,
  ib,
  msg,
  notify,
  savePrefs,
  topbar,
  render,
  copy,
  messages,
} from './ui.js';

Object.assign(messages, {
  model_engine: 'تعذّر فتح محرّك الهاتف. تأكّد من تثبيت نسخة التطبيق المناسبة لمعالجك.',
  model_format: 'لم يتمكّن المحرّك من قراءة هذا النموذج. جرّب نموذجًا آخر.',
  model_compute: 'توقّف توليد النص. أغلق التطبيقات الثقيلة وجرّب رسالة أقصر أو نموذجًا أخفّ.',
  model_ram_low: 'الذاكرة المتاحة لا تكفي الآن. أغلق التطبيقات الثقيلة أو اختر نموذجًا أصغر.',
  model_storage_low: 'المساحة المتاحة لا تكفي للتنزيل. اترك 105 MB إضافية على الأقل.',
  model_bad_range:
    'لا يمكن استكمال التنزيل من هذا المصدر الآن. حاول لاحقًا أو احذف الجزء المحفوظ وأعد المحاولة.',
  model_transfer_busy: 'يوجد تنزيل قيد التنفيذ. انتظر اكتماله أو أوقفه مؤقتًا.',
  model_checksum: 'لم تتطابق بصمة الملف مع النسخة المعتمدة، فحُذف لحمايتك. أعد التنزيل.',
  model_download_error: 'توقّف التنزيل. راجع اتصالك ثم اضغط «استئناف». لن يُشغّل أي ملف ناقص.',
  model_redirect: 'تم حظر التحويل إلى وجهة تنزيل غير موثوقة.',
  model_link_expired: 'هذا الملف غير متاح حاليًا من المصدر. جرّب نموذجًا آخر أو أعد المحاولة لاحقًا.',
  model_not_installed: 'نزّل نموذجًا من المكتبة وفعّله لاستخدامه على هاتفك.',
  model_already_installed: 'هذا النموذج مثبّت بالفعل.',
});

const ROUTER = 'https://openrouter.ai/api/v1';
const size = (n) => (n >= 1e9 ? `${(n / 1e9).toFixed(2)} GB` : `${(n / 1e6).toFixed(1)} MB`);
const badge = (label, color = '') => `<span class="ml-badge ${color}">${label}</span>`;
const button = (label, action, ico, value = '', cls = 'secondary', disabled = false) =>
  `<button type="button" class="${cls}" data-do="${action}" data-key="${esc(value)}" ${disabled ? 'disabled' : ''}>${ico ? icon(ico, 16) : ''}${label}</button>`;
const open = () => S.page === 'library' && $('#model-library');
const transferring = () => ['download', 'verify'].includes(phone?.transfer?.phase);
const model = (id) => phone?.items.find((m) => m.id === id);
const path = (key) => '/device/models/' + encodeURIComponent(key);
let tab,
  phone,
  directory,
  discovered,
  timer,
  ticket = 0;
let server = 'ollama',
  query = '',
  filter = 'all',
  count = 15;
let changing = false;

function mark(name) {
  const key = name.replace(/^~/, '').split('/')[0].toLowerCase();
  let theme = 'blue',
    letter = key.slice(0, 2).toUpperCase();
  if (key.startsWith('qwen')) [theme, letter] = ['violet', 'Q'];
  else if (key.startsWith('smol')) [theme, letter] = ['orange', 'S'];
  else if (key.includes('granite') || key.startsWith('ibm')) [theme, letter] = ['blue', 'G'];
  else if (key.includes('phi')) [theme, letter] = ['sky', 'Φ'];
  else if (key.startsWith('jais')) [theme, letter] = ['green', 'ج'];
  else if (key.startsWith('deepseek')) [theme, letter] = ['blue', 'D'];
  else if (key.includes('google')) [theme, letter] = ['sky', 'G'];
  else if (key.includes('openai')) [theme, letter] = ['green', 'O'];
  else if (key.includes('anthropic')) [theme, letter] = ['orange', 'A'];
  else if (key.includes('mistral') || key.startsWith('ministral')) [theme, letter] = ['orange', 'M'];
  else if (key.includes('llama') || key.startsWith('meta')) [theme, letter] = ['blue', 'L'];
  else if (key.includes('olmo')) [theme, letter] = ['green', 'O'];
  else if (key.includes('salamandra')) [theme, letter] = ['violet', 'S'];
  return `<span class="ml-mark ${theme}" dir="ltr" aria-hidden="true">${esc(letter)}</span>`;
}
function starter() {
  if (!phone?.ram || phone.ram > 3.15e9) return 'qwen35-08';
  return phone.ram >= 2.4e9 ? 'qwen25-05' : 'smol2-135';
}
function reset() {
  query = '';
  filter = 'all';
  count = 15;
}
function chips() {
  const labels =
    tab === 'device'
      ? [
          ['all', 'الكل'],
          ['installed', 'مثبّتة'],
          ['small', 'أقل من 550 MB'],
          ['code', 'برمجة'],
          ['multi', 'لغات متعددة'],
        ]
      : tab === 'cloud'
        ? [
            ['all', 'الكل'],
            ['free', 'فئة :free'],
            ['qwen', 'Qwen'],
            ['deepseek', 'DeepSeek'],
            ['google', 'Google'],
            ['openai', 'OpenAI'],
            ['anthropic', 'Anthropic'],
          ]
        : [];
  return labels
    .map(
      ([id, label]) =>
        `<button type="button" dir="auto" data-do="ml-filter" aria-pressed="${filter === id}" data-key="${id}">${label}</button>`,
    )
    .join('');
}
function tabs() {
  const choices = [
    ...(S.android ? [['device', 'cpu', 'الهاتف', phone.items.length]] : []),
    ['cloud', 'cloud', 'السحابة', directory.models.length],
    ['server', 'server', 'خادمي', ''],
  ];
  return choices
    .map(
      ([key, ico, label, n]) =>
        `<button type="button" data-do="ml-tab" data-key="${key}" aria-pressed="${tab === key}">${icon(ico, 17)}${label}${n ? `<b>${n}</b>` : ''}</button>`,
    )
    .join('');
}
function feature() {
  if (tab === 'device') {
    const active = model(phone.active);
    const installed = phone.items.filter((m) => m.installed).length;
    return `<div class="ml-hero ${active ? 'is-active' : ''}">
      <span class="ml-signal">${icon('shield-check', 16)} على الهاتف · بلا مفتاح</span>
      <h2>${active ? `<bdi>${esc(active.name)}</bdi>` : 'محادثة خاصة بلا إنترنت'}</h2>
      <p>${active ? 'النموذج مُفعّل. تبقى رسائلك على جهازك، وأدوات الشبكة تحتاج موافقتك.' : 'نزّل نموذجًا مرة واحدة، ثم استخدمه دون حساب أو خادم. قد تُخطئ النماذج الصغيرة.'}</p>
      <div class="ml-stats">${icon('hard-drive', 15)} <bdi>${size(phone.space)}</bdi> متاحة<i></i>${installed} مثبّتة${phone.ram ? `<i></i><bdi>${(phone.ram / 1e9).toFixed(1)} GB RAM</bdi>` : ''}</div>
      ${active ? button('العودة للمحادثة', 'ml-chat', 'message-square-text', '', 'ml-go') : ''}
      <div class="ml-orbit" aria-hidden="true">${icon(active ? 'check' : 'layers-3', 28)}</div>
    </div>`;
  }
  if (tab === 'cloud') {
    return `<div class="ml-hero cloud-head">
      <span class="ml-signal">${icon('key-round', 15)} يتطلّب حسابًا ومفتاحًا</span>
      <h2>دليل <bdi>OpenRouter</bdi></h2>
      <p>معرّفات نصية مرشّحة، وليست نماذج مثبّتة. قد تتغير الإتاحة والرسوم؛ حتى مسارات <bdi>:free</bdi> تحتاج مفتاحًا ولها حدود.</p>
      <div class="ml-stats">${icon('clock-3', 14)}<bdi>${esc(directory.date || 'تحديث مباشر')}</bdi><i></i>${directory.models.length} معرّفًا</div>
      <div class="ml-orbit" aria-hidden="true">${icon('cloud', 28)}</div>
    </div>`;
  }
  const ollama = server === 'ollama';
  return `<div class="ml-server">
      <div class="ml-tabs ml-sources">${[
        ['ollama', 'Ollama'],
        ['openai', 'OpenAI-compatible'],
      ]
        .map(
          ([id, label]) =>
            `<button data-do="ml-server" data-key="${id}" aria-pressed="${server === id}">${label}</button>`,
        )
        .join('')}</div>
      <h3>${ollama ? 'نماذج Ollama المثبّتة' : 'نماذج خادمك المتوافق'}</h3>
      <p>${ollama ? 'لا يحتاج مفتاحًا. ثبّت نموذجًا على خادم Ollama ثم اطلب قائمته.' + (S.android ? ' عنوان 127.0.0.1 يعني هذا الهاتف.' : '') : 'استورد المعرّفات التي يعرضها مسار ‎/models. ليست كل خدمة أو كل نتيجة متوافقة مع الدردشة.'}</p>
      <code dir="ltr">${esc(S.providers[server])}</code>
      <div>${button('جلب القائمة', 'ml-discover', 'refresh-cw', '', 'primary')}${button('إعدادات الربط', 'model-settings', 'settings-2')}</div>
    </div>`;
}
function transfer() {
  if (!open()) return;
  const box = $('#ml-transfer');
  if (!box) return;
  const t = phone?.transfer;
  const m = model(t?.id);
  if (!m || (!transferring() && !['failed', 'paused'].includes(t.phase))) {
    box.innerHTML = '';
    return;
  }
  const pct = Math.floor((100 * t.done) / t.size);
  const state = t.error
    ? msg(t.error)
    : {
        download: 'جارٍ التنزيل · أبقِ التطبيق مفتوحًا',
        verify: 'جارٍ فحص بصمة SHA-256',
        paused: 'التنزيل متوقّف مؤقتًا',
      }[t.phase];
  const alive = transferring();
  if (box.dataset.token !== `${t.id}.${t.phase}.${t.error}` || !box.firstChild) {
    box.dataset.token = `${t.id}.${t.phase}.${t.error}`;
    box.innerHTML = `<div class="ml-progress"><div><b dir="ltr">${esc(m.name)}</b>
      ${button(alive ? 'إيقاف مؤقت' : t.done ? 'استئناف' : 'إعادة المحاولة', alive ? 'ml-pause' : 'ml-info', alive ? 'pause' : 'play', m.id, 'ml-pause')}</div>
      <p class="${t.error ? 'red' : ''}">${esc(state)}</p><progress max="100"></progress><small dir="ltr"></small></div>`;
  }
  $('progress', box).value = pct;
  $('small', box).textContent = `${pct}%  ·  ${size(t.done)} / ${size(t.size)}`;
}
function matches(m) {
  const q = query.trim().toLowerCase();
  if (q && ![m.id, m.name, m.repo, m.use, m.quant].filter(Boolean).join(' ').toLowerCase().includes(q))
    return false;
  if (filter === 'all') return true;
  if (tab === 'cloud')
    return filter === 'free' ? m.id.endsWith(':free') : m.id.replace(/^~/, '').startsWith(filter + '/');
  return {
    installed: m.installed,
    small: m.size < 550e6,
    code: m.use?.includes('برمجة'),
    multi: /متعدد|عرب/.test(m.use),
  }[filter];
}
function localRow(m) {
  const current = phone.active === m.id && m.installed;
  const ongoing = phone.transfer?.id === m.id && transferring();
  const suggest = !m.installed && m.id === starter() && !phone.active;
  const status = current
    ? badge('مُفعّل', 'ok')
    : m.installed
      ? badge('مثبّت', 'ok')
      : ongoing
        ? badge('جارٍ التنزيل')
        : m.partial
          ? badge(`${Math.floor((100 * m.partial) / m.size)}%`)
          : suggest
            ? badge('بداية مقترحة')
            : '';
  let cta = button(
    m.partial ? 'استئناف' : 'تنزيل',
    'ml-info',
    m.partial ? 'play' : 'download',
    m.id,
    suggest ? 'primary' : 'secondary',
    transferring(),
  );
  if (ongoing) cta = button('إيقاف مؤقت', 'ml-pause', 'pause', m.id);
  else if (m.installed)
    cta = current
      ? button('محادثة', 'ml-chat', 'message-square-text', m.id, 'primary')
      : button('تفعيل', 'ml-activate', 'check', m.id);
  const hint = phone.ram && phone.ram < m.ram * 0.86e9;
  return `<article class="ml-model ${current ? 'active' : suggest ? 'starter' : ''}" data-id="${m.id}">
    <header>${mark(m.name)}<div><h3 dir="ltr">${esc(m.name)}</h3><p>${esc(m.use)}</p></div>${ib('info', 'بيانات النموذج والترخيص', 'ml-info', `data-key="${m.id}"`, 17)}</header>
    <div class="ml-spec">${badge(`<bdi>${size(m.size)}</bdi>`, 'soft')}${badge(`<bdi>${m.ram} GB RAM</bdi>`, hint ? 'warn' : 'soft')}${status}</div>
    <footer>${cta}${m.installed || (m.partial && !ongoing) ? ib('trash-2', 'حذف الملف', 'ml-remove', `data-key="${m.id}"`, 17) : ''}<span></span><small dir="ltr">${esc(m.quant)} · GGUF</small></footer></article>`;
}
function serviceRow(m) {
  const cloud = tab === 'cloud';
  const vendor = cloud ? 'openai' : server;
  const active =
    (!cloud || S.providers.openai === ROUTER) &&
    S.preferences.provider === vendor &&
    S.preferences[vendor + '_model'] === m.id;
  const family = m.id.split('/')[0].replace(/^~/, '');
  const label = cloud ? family : vendor === 'ollama' ? 'Ollama' : 'OpenAI-compatible';
  const context = m.context ? `<bdi>${Math.round(m.context / 1000)}K</bdi> سياق` : '';
  return `<article class="ml-remote ${active ? 'active' : ''}" data-id="${esc(m.id)}">
    ${mark(m.id)}<div><h3 dir="ltr">${esc(m.id)}</h3><div class="ml-spec"><small dir="ltr">${esc(label)}</small>${context ? badge(context, 'soft') : ''}${m.id.endsWith(':free') ? badge(':free', 'ok') : ''}${active ? badge('محدّد') : ''}</div></div>
    ${button(active ? 'محدّد' : 'اختيار', 'ml-select', active ? 'check' : '', m.id, 'secondary')}
  </article>`;
}
function rows() {
  if (!open()) return;
  const isDevice = tab === 'device';
  const items = isDevice
    ? [...phone.items]
    : tab === 'cloud'
      ? directory.models.map(([id, context]) => ({ id, context }))
      : server === 'ollama'
        ? (S.models || []).map((id) => ({ id }))
        : discovered?.endpoint === S.providers.openai
          ? discovered.models.map(([id, context]) => ({ id, context }))
          : [];
  const score = (m) =>
    m.id === phone.active ? 0 : m.installed ? 1 : m.partial ? 2 : m.id === starter() ? 3 : 4;
  if (isDevice) items.sort((a, b) => score(a) - score(b));
  const shown = items.filter(matches);
  $('#ml-total').textContent = `${shown.length} ${isDevice ? 'نموذجًا' : 'معرّفًا'}`;
  $('#ml-filters').innerHTML = chips();
  $('#ml-results').innerHTML = shown.length
    ? shown
        .slice(0, count)
        .map(isDevice ? localRow : serviceRow)
        .join('')
    : empty(
        'search',
        items.length ? 'لا نتائج مطابقة' : 'لا توجد قائمة بعد',
        items.length
          ? 'جرّب كلمة أخرى أو غيّر التصفية.'
          : 'اضغط «جلب القائمة» من خادمك أو أدخل اسم النموذج يدويًا في الإعدادات.',
      );
  $('#ml-more').innerHTML =
    shown.length > count ? button(`عرض المزيد · ${shown.length - count}`, 'ml-more', 'chevron-down') : '';
}
function screen() {
  if (!open()) return;
  const holder = $('#model-library');
  holder.innerHTML = `<div class="ml-title"><h1>مكتبة النماذج</h1>${ib('sliders-horizontal', 'إعدادات النماذج و API', 'model-settings', '', 19)}</div>
    <div class="ml-tabs">${tabs()}</div>${feature()}<div id="ml-transfer" role="status"></div>
    <div class="ml-search"><div class="filter">${icon('search', 17)}<input id="ml-query" type="search" dir="auto" placeholder="ابحث باسم النموذج أو التخصّص" aria-label="بحث في النماذج" data-input="ml-query" value="${esc(query)}" autocomplete="off"></div>${tab === 'cloud' ? ib('refresh-cw', 'تحديث الدليل من OpenRouter', 'ml-discover', S.demo ? 'disabled' : '', 18) : ''}</div>
    <div id="ml-filters"></div><div class="ml-caption"><strong id="ml-total" role="status"></strong><small>${tab === 'device' ? 'الذاكرة المقترحة تقريبية' : tab === 'cloud' ? 'التكلفة حسب المزوّد' : 'من الخادم المحدّد'}</small></div>
    <div id="ml-results" class="${tab === 'device' ? 'ml-device' : 'ml-services'}"></div><div id="ml-more"></div>
    <p class="ml-foot">${tab === 'device' ? 'التنزيل من Hugging Face بعد إذنك فقط. الأوزان برخص أصحابها؛ تحقق من ملاءمة النموذج لهاتفك.' : 'لا نرسل المحادثات إلى هذه الخدمات إلا بعد موافقتك على كل طلب.'}</p>`;
  transfer();
  rows();
}
async function show() {
  const id = ++ticket;
  $('#surface').innerHTML =
    '<div class="page" id="model-library"><span class="loader" aria-label="تحميل المكتبة"></span></div>';
  tab = S.android ? 'device' : 'cloud';
  reset();
  const [catalog, device] = await Promise.all([
    directory || api('/providers/directory'),
    S.android ? api('/device/library') : null,
  ]);
  if (!open() || id !== ticket) return;
  directory = catalog;
  phone = device;
  screen();
  if (transferring()) watch();
}
async function updatePhone() {
  phone = await api('/device/library');
  await sync();
  topbar();
  if (open()) screen();
  else if (S.page === 'chat' && !S.cid) await render();
}
function watch() {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    if (!phone) return;
    try {
      const state = await api('/device/transfer');
      phone.transfer = state.transfer;
      if (transferring()) {
        transfer();
        watch();
        return;
      }
      await updatePhone();
      const t = phone.transfer;
      if (t?.phase === 'installed')
        notify(
          t.activated
            ? 'تم التحقّق والتفعيل. ابدأ المحادثة بلا مفتاح.'
            : 'اكتمل التثبيت. يمكنك تفعيل النموذج من المكتبة.',
        );
      if (t?.error) notify(msg(t.error), 'bad');
    } catch (e) {
      fail(e);
    }
  }, 1250);
}
function details(el) {
  const m = model(el.dataset.key);
  if (!m) return;
  const need = m.size - m.partial;
  const space = !phone.space || phone.space >= need + 52428800;
  const low = phone.ram && phone.ram < m.ram * 0.86e9;
  const action = m.installed
    ? phone.active === m.id
      ? button('المحادثة', 'ml-chat', 'message-square-text', '', 'primary')
      : button('تفعيل', 'ml-activate', 'check', m.id, 'primary')
    : button(
        m.partial ? 'استئناف وتفعيل' : 'تنزيل وتفعيل',
        'ml-download',
        'download',
        m.id,
        'primary',
        !space || transferring(),
      );
  dialog(
    'نموذج على الهاتف',
    `<div class="ml-detail">
    <header>${mark(m.name)}<div><h3 dir="ltr">${esc(m.name)}</h3><p>${esc(m.use)}</p></div></header>
    <div class="ml-spec">${badge(size(m.size), 'soft')}${badge(m.ram + ' GB RAM', 'soft')}${badge(m.license.toUpperCase())}</div>
    <p>${m.installed ? 'هذا النموذج مثبّت في مساحة التطبيق الخاصة.' : 'سيتم تنزيل الملف من Hugging Face بعد موافقتك. يُفضّل استخدام Wi-Fi وإبقاء التطبيق مفتوحًا. يستأنف التنزيل من الجزء المحفوظ.'}</p>
    ${!m.installed ? `<p>المتبقّي: <bdi>${size(need)}</bdi> · المتاح: <bdi>${size(phone.space)}</bdi></p>` : ''}
    ${!space && !m.installed ? `<p class="red">${msg('model_storage_low')}</p>` : ''}
    ${low ? '<p class="red">ذاكرة هاتفك أقلّ من المقترح. قد يتعذّر تشغيل النموذج، اختر حجمًا أصغر.</p>' : ''}
    <p>توليد النص يعمل محليًا بلا مفتاح. جودة الردود والسرعة تختلفان حسب اللغة والهاتف، وقد تخطئ الإجابات.</p>
    <details><summary>المصدر والبصمة</summary><code dir="ltr">${esc(m.repo)}<br>GGUF · ${esc(m.quant)}<br>SHA-256: ${m.sha256}</code></details>
    <footer>${action}${!m.installed ? button('تنزيل فقط', 'ml-download-only', '', m.id, 'secondary', !space || transferring()) : button('إغلاق', 'close', '')}</footer>
  </div>`,
  );
}
async function download(el) {
  if (changing) return;
  changing = true;
  try {
    const key = el.dataset.key;
    const transfer = await write(path(key) + '/download', 'POST', {
      activate: el.dataset.do === 'ml-download',
    });
    if ($('#modal').open) close();
    phone.transfer = transfer;
    screen();
    watch();
    $('#ml-transfer')?.scrollIntoView({ block: 'center' });
  } finally {
    changing = false;
  }
}
async function discover(el) {
  const cloud = tab === 'cloud';
  const destination = cloud ? ROUTER : S.providers[server];
  const suffix = !cloud && server === 'ollama' ? '/api/tags' : '/models';
  const secret =
    !cloud &&
    server === 'openai' &&
    destination !== ROUTER &&
    ['vault', 'environment'].includes(S.providers.key_source);
  if (
    !(await ask(
      'جلب معرّفات النماذج؟',
      `اتصال بـ ${destination}${suffix} من دون أي محادثة. ${secret ? 'يُستخدم مفتاح هذه الخدمة للمصادقة.' : 'لن يُرسل مفتاح.'}`,
      'جلب',
    ))
  )
    return;
  el.disabled = true;
  try {
    if (cloud) {
      const result = await write('/providers/discover?public=true', 'POST', {});
      if (!result.models?.length) {
        notify('القائمة فارغة. احتفظنا بالدليل الحالي.', 'bad');
        return;
      }
      directory = result;
    } else if (server === 'ollama') {
      S.models = (await api('/providers/ollama')).models;
    } else discovered = await write('/providers/discover', 'POST', {});
    if (!el.isConnected) return;
    reset();
    screen();
    notify('تم تحديث القائمة');
  } finally {
    el.disabled = false;
  }
}
async function choose(el) {
  const id = el.dataset.key;
  const cloud = tab === 'cloud';
  const vendor = cloud ? 'openai' : server;
  if (vendor === 'openai' && S.demo && !S.providers.keyless) {
    notify(msg('demo_restricted'), 'bad');
    return;
  }
  if (cloud && S.providers.openai !== ROUTER) {
    const canChange = S.android && S.providers.key_source === 'none';
    if (!canChange) {
      dialog(
        'إعداد OpenRouter',
        `<div class="ml-detail"><h3 dir="ltr">${esc(id)}</h3>
        <p>${S.android ? 'احذف مفتاح المزوّد السابق أولًا من الإعدادات إذا أردت تغيير العنوان.' : 'اضبط REM_OPENAI_BASE_URL في ملف إعدادات الخادم، ثم أعد تشغيله. احذف مفتاح الخدمة السابقة واضبط مفتاح OpenRouter فقط.'}</p>
        <code dir="ltr">${ROUTER}</code><footer>${button('نسخ المعرّف', 'ml-copy', 'copy', id)}${button('الإعدادات', 'model-settings', 'settings', '', 'primary')}</footer></div>`,
      );
      return;
    }
    if (
      !(await ask(
        'تغيير المزوّد إلى OpenRouter؟',
        `سيصبح عنوان الخدمة المتوافقة ${ROUTER} وسيُختار ${id}. ستحتاج إلى مفتاح OpenRouter حتى للمسارات المجانية. لن تُرسل أي رسالة الآن.`,
        'تغيير العنوان',
      ))
    )
      return;
    await write('/device/addresses', 'PUT', { ollama: S.providers.ollama, openai: ROUTER });
    await sync();
    discovered = null;
  } else if (
    vendor === 'openai' &&
    !(await ask(
      'اختيار النموذج؟',
      `${id} على ${S.providers.openai}. قد يتطلّب اشتراكًا أو رسومًا. لا يتم إرسال المحادثة الآن.`,
      'اختيار',
    ))
  )
    return;
  if (cloud && S.providers.openai !== ROUTER) return;
  await savePrefs({ provider: vendor, [vendor + '_model']: id });
  if (
    vendor === 'openai' &&
    !S.providers.keyless &&
    !['vault', 'environment'].includes(S.providers.key_source)
  ) {
    await call('model-settings');
    $('form[data-submit="save-key"]')?.scrollIntoView({ block: 'center' });
    notify('اختير النموذج. أضف مفتاح هذا المزوّد قبل الدردشة.');
    return;
  }
  await go('chat');
  notify('تم اختيار النموذج');
}

actions({
  'render-library': show,
  'ml-chat': () => go('chat'),
  'ml-tab': (el) => {
    tab = el.dataset.key;
    reset();
    screen();
  },
  'ml-server': (el) => {
    server = el.dataset.key;
    reset();
    screen();
  },
  'ml-query': (el) => {
    query = el.value;
    count = 15;
    rows();
  },
  'ml-filter': (el) => {
    filter = el.dataset.key;
    count = 15;
    rows();
  },
  'ml-more': () => {
    count += 30;
    rows();
  },
  'ml-info': details,
  'ml-download': download,
  'ml-download-only': download,
  'ml-pause': async (el) => {
    clearTimeout(timer);
    await write(path(el.dataset.key) + '/pause', 'POST', {});
    await updatePhone();
    notify('حُفظ الجزء المنزّل على الهاتف');
  },
  'ml-activate': async (el) => {
    Object.assign(S, await write(path(el.dataset.key) + '/activate', 'POST', {}));
    await go('chat');
    notify('المحادثة الآن على هاتفك، بلا مفتاح');
  },
  'ml-remove': async (el) => {
    const m = model(el.dataset.key);
    if (
      !(await ask(
        'حذف ملف النموذج؟',
        `${m.name} · ${size(m.installed ? m.size : m.partial)}. لن تُحذف رسائلك. ${m.id === phone.active ? 'ستعود إلى وضع الأدوات فقط.' : ''}`,
        'حذف',
        true,
      ))
    )
      return;
    await write(path(m.id), 'DELETE');
    await updatePhone();
    notify('حُذف ملف النموذج');
  },
  'ml-discover': discover,
  'ml-select': choose,
  'ml-copy': (el) => copy(el.dataset.key),
});
