// AI Model Center, API Keys Manager, and AI Diagnostics pages.
import {
  $,
  S,
  actions,
  api,
  ask,
  close,
  dialog,
  empty,
  esc,
  fail,
  go,
  ib,
  icon,
  notify,
  savePrefs,
  write,
} from './ui.js';

const CAP_LABELS = {
  chat: 'محادثة',
  vision: 'صور',
  files: 'ملفات',
  audio: 'صوت',
  code: 'برمجة',
};
const KEY_STATUS = {
  valid: ['صالح', 'ok'],
  invalid: ['غير صالح', 'warn'],
  unverified: ['تعذّر التحقق / غير مفحوص', 'soft'],
};

let centerData = null;
let keysData = [];
let diagReport = null;
let councilReport = null;
let councilPrompt = '';
let selectedProvider = 'all';
let tierFilter = 'all';
let searchQ = '';

const badge = (label, cls = '') => `<span class="ml-badge ${cls}">${label}</span>`;

async function renderCenter() {
  const surface = $('#surface');
  surface.innerHTML = '<div class="page" id="ai-center"><span class="loader"></span></div>';
  try {
    centerData = await api('/models/center');
  } catch (e) {
    fail(e);
    return;
  }
  drawCenter();
}

function drawCenter() {
  const holder = $('#ai-center');
  if (!holder || !centerData) return;
  const providers = centerData.providers || [];
  const q = searchQ.trim().toLowerCase();
  const visibleProviders = providers.filter(
    (p) => selectedProvider === 'all' || p.id === selectedProvider,
  );
  const cards = [];
  const entries = [];
  for (const p of visibleProviders) {
    for (const m of p.models) {
      if (tierFilter === 'free' && !m.free) continue;
      if (tierFilter === 'paid' && m.free) continue;
      if (tierFilter === 'local' && !p.local) continue;
      if (
        q &&
        ![p.id, p.name, m.id, m.name, ...(m.capabilities || [])]
          .join(' ')
          .toLowerCase()
          .includes(q)
      )
        continue;
      entries.push([p, m]);
    }
  }
  // Free & keyless models always at the very top
  entries.sort(([pa, ma], [pb, mb]) => {
    const sa = !pa.needs_key && !pa.local ? 0 : ma.free ? 1 : pa.local ? 2 : 3;
    const sb = !pb.needs_key && !pb.local ? 0 : mb.free ? 1 : pb.local ? 2 : 3;
    return sa - sb;
  });
  for (const [p, m] of entries) {
      const isDefault = centerData.active_provider === p.id && centerData.active_model === m.id;
      const caps = (m.capabilities || []).map((c) => badge(CAP_LABELS[c] || c, 'soft')).join('');
      const tier = p.local ? badge('محلي · مجاني', 'ok') : m.free ? badge('مجاني', 'ok') : badge('مدفوع');
      const conn = p.has_key
        ? badge(p.local ? 'محلي' : 'مفتاح جاهز', 'ok')
        : badge('يحتاج مفتاح API', 'warn');
      cards.push(`<article class="ml-model ${isDefault ? 'active' : ''}" style="${m.disabled ? 'opacity:0.55' : ''}">
        <header>
          <div>
            <h3 dir="ltr">${esc(m.name)}</h3>
            <p><bdi>${esc(p.name)}</bdi> · <code dir="ltr">${esc(m.id)}</code></p>
          </div>
          ${isDefault ? badge('الافتراضي', 'ok') : ''}
        </header>
        <div class="ml-spec">${tier}${conn}${caps}</div>
        <footer>
          <button type="button" class="${isDefault ? 'primary' : 'secondary'}" data-do="mc-activate" data-provider="${esc(p.id)}" data-model="${esc(m.id)}" ${m.disabled ? 'disabled' : ''}>
            ${icon(isDefault ? 'check' : 'sparkles', 15)} ${isDefault ? 'مُفعّل' : 'اختيار كافتراضي'}
          </button>
          <button type="button" class="secondary" data-do="mc-toggle" data-provider="${esc(p.id)}" data-model="${esc(m.id)}" data-disabled="${!m.disabled}">
            ${m.disabled ? 'تفعيل' : 'تعطيل'}
          </button>
          ${m.custom ? ib('trash-2', 'حذف النموذج المخصّص', 'mc-del-custom', `data-provider="${esc(p.id)}" data-model="${esc(m.id)}"`, 16) : ''}
        </footer>
      </article>`);
  }

  holder.innerHTML = `
    <div class="ml-title">
      <h1>AI Model Center · مركز النماذج</h1>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" class="secondary" data-do="mc-add-modal">${icon('plus', 16)} إضافة نموذج يدويًا</button>
        <button type="button" class="secondary" data-do="go" data-page="keys">${icon('key-round', 16)} مفاتيح API</button>
        <button type="button" class="secondary" data-do="go" data-page="diagnostics">${icon('activity', 16)} التشخيص</button>
      </div>
    </div>
    <div class="ml-hero">
      <span class="ml-signal">${icon('layers-3', 15)} ${providers.length} مزوّدًا متكاملاً</span>
      <h2>النموذج الافتراضي: <bdi dir="ltr">${esc(centerData.active_provider)} / ${esc(centerData.active_model)}</bdi></h2>
      <p>اختر أي مزوّد ونموذج للمحادثة. النماذج المحلية تعمل بلا مفتاح، والنماذج السحابية تستخدم مفاتيحك المحفوظة بأمان في API Keys Manager.</p>
    </div>
    <div class="ml-search" style="margin-top:16px">
      <div class="filter">${icon('search', 17)}<input id="mc-search" type="search" dir="auto" placeholder="ابحث بالمزوّد أو النموذج أو القدرة (برمجة، صور...)" value="${esc(searchQ)}" data-input="mc-search"></div>
      <select data-change="mc-provider" aria-label="تصفية حسب المزوّد" style="min-height:44px;border-radius:12px;border:1px solid var(--border);padding:0 10px;background:var(--raised);color:var(--ink)">
        <option value="all" ${selectedProvider === 'all' ? 'selected' : ''}>كل المزوّدين (${providers.length})</option>
        ${providers.map((p) => `<option value="${esc(p.id)}" ${selectedProvider === p.id ? 'selected' : ''}>${esc(p.name)} (${p.models.length})</option>`).join('')}
      </select>
    </div>
    <div id="ml-filters">
      ${[
        ['all', 'الكل'],
        ['local', 'محلي'],
        ['free', 'مجاني'],
        ['paid', 'مدفوع'],
      ]
        .map(
          ([k, lbl]) =>
            `<button type="button" data-do="mc-tier" data-key="${k}" aria-pressed="${tierFilter === k}">${lbl}</button>`,
        )
        .join('')}
    </div>
    <div class="ml-caption"><strong>${cards.length} نموذجًا</strong><small>اضغط «اختيار كافتراضي» لتبديل النموذج فورًا</small></div>
    <div id="ml-results">${cards.length ? cards.join('') : empty('search', 'لا توجد نماذج مطابقة', 'غيّر التصفية أو أضف نموذجًا يدويًا.')}</div>
  `;
}

async function renderKeys() {
  const surface = $('#surface');
  surface.innerHTML = '<div class="page" id="api-keys"><span class="loader"></span></div>';
  try {
    const [k, c] = await Promise.all([api('/keys'), centerData || api('/models/center')]);
    keysData = k.keys || [];
    centerData = c;
  } catch (e) {
    fail(e);
    return;
  }
  drawKeys();
}

function drawKeys() {
  const holder = $('#api-keys');
  if (!holder) return;
  const providers = (centerData?.providers || []).filter((p) => p.needs_key);
  const rows = keysData.map((k) => {
    const [lbl, cls] = KEY_STATUS[k.status] || KEY_STATUS.unverified;
    return `<article class="ml-remote ${k.active ? 'active' : ''}">
      <div>
        <h3><bdi>${esc(k.label || k.provider)}</bdi> ${badge(k.provider, 'soft')} ${k.active ? badge('نشط', 'ok') : ''}</h3>
        <div class="ml-spec">
          <code dir="ltr">${esc(k.masked)}</code>
          ${badge(lbl, cls)}
        </div>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        <button type="button" class="secondary" data-do="key-test" data-id="${k.id}">${icon('activity', 15)} اختبار</button>
        ${!k.active ? `<button type="button" class="secondary" data-do="key-activate" data-id="${k.id}">تفعيل</button>` : ''}
        ${ib('trash-2', 'حذف المفتاح', 'key-delete', `data-id="${k.id}"`, 16)}
      </div>
    </article>`;
  });

  holder.innerHTML = `
    <div class="ml-title">
      <h1>API Keys Manager · إدارة مفاتيح API</h1>
      <button type="button" class="secondary" data-do="go" data-page="center">${icon('layers-3', 16)} مركز النماذج</button>
    </div>
    <div class="ml-server" style="margin-bottom:18px">
      <h3>إضافة مفتاح API جديد</h3>
      <p>تُحفظ المفاتيح مشفّرة في الخادم المحلي ولا تظهر كاملة بعد الحفظ أبدًا، ولا تُضمّن في شيفرة التطبيق أو ملف APK.</p>
      <form id="add-key-form" data-submit="key-add" style="display:grid;gap:10px;max-width:520px;margin-top:10px">
        <label>المزوّد
          <select name="provider" required style="width:100%;min-height:42px;border-radius:10px;border:1px solid var(--border);padding:0 10px;background:var(--raised);color:var(--ink)">
            ${providers.map((p) => `<option value="${esc(p.id)}">${esc(p.name)} (${esc(p.id)})</option>`).join('')}
          </select>
        </label>
        <label>اسم تعريفي (اختياري)
          <input name="label" type="text" placeholder="مثال: مفتاحي الأساسي" maxlength="60">
        </label>
        <label>مفتاح API
          <input name="key" type="password" dir="ltr" required minlength="6" autocomplete="off" placeholder="sk-...">
        </label>
        <div><button type="submit" class="primary">${icon('plus', 16)} حفظ المفتاح بأمان</button></div>
      </form>
    </div>
    <div class="ml-caption"><strong>المفاتيح المحفوظة (${keysData.length})</strong><small>يمكنك حفظ عدة مفاتيح لكل مزوّد واختبار كل مفتاح</small></div>
    <div id="ml-results" class="ml-services">${rows.length ? rows.join('') : empty('key-round', 'لا توجد مفاتيح محفوظة', 'أضف مفتاح API لأي مزوّد سحابي أعلاه، أو استخدم النماذج المحلية بلا مفتاح.')}</div>
  `;
}

async function renderDiagnostics() {
  const surface = $('#surface');
  surface.innerHTML = '<div class="page" id="ai-diag"></div>';
  drawDiagnostics();
}

function drawDiagnostics() {
  const holder = $('#ai-diag');
  if (!holder) return;
  const sum = diagReport?.summary;
  const rows = (diagReport?.results || []).map((r) => {
    const cls = r.status === 'pass' ? 'ok' : r.status === 'fail' ? 'warn' : 'soft';
    const lbl = r.status === 'pass' ? 'ناجح' : r.status === 'fail' ? 'فشل' : 'متجاوز';
    return `<article class="ml-remote ${r.status === 'pass' ? 'active' : ''}">
      <div>
        <h3>${esc(r.name)}</h3>
        <div class="ml-spec">${badge(lbl, cls)}${r.latency_ms ? badge(`${r.latency_ms} ms`, 'soft') : ''}</div>
        <p style="margin-top:6px;font-size:13px;color:var(--mid)">${esc(r.detail)}</p>
      </div>
    </article>`;
  });
  holder.innerHTML = `
    <div class="ml-title">
      <h1>AI Diagnostics · تشخيص الذكاء الاصطناعي</h1>
      <button type="button" class="primary" data-do="diag-run">${icon('play', 16)} تشغيل الاختبارات الفعلية (12)</button>
    </div>
    <div class="ml-hero ${sum && sum.failed === 0 ? 'is-active' : ''}" style="margin-bottom:16px">
      <span class="ml-signal">${icon('activity', 15)} فحص حقيقي بلا محاكاة</span>
      <h2>${sum ? `النتيجة: ${sum.passed} ناجح · ${sum.failed} فشل · ${sum.skipped} متجاوز` : 'جاهز للفحص الشامل'}</h2>
      <p>يختبر الاتصال بالمزوّدين، صحة المفاتيح، إرسال رسالة واستقبال إجابة حقيقية، السياق المتعدد، البث التدريجي Streaming، انقطاع الشبكة، وعدم تسريب المفاتيح.</p>
    </div>
    <div id="ml-results" class="ml-services">${rows.length ? rows.join('') : empty('activity', 'لم يُشغّل الفحص بعد', 'اضغط «تشغيل الاختبارات الفعلية (12)» أعلاه لبدء الفحص.')}</div>
  `;
}

async function renderCouncil() {
  const surface = $('#surface');
  surface.innerHTML = '<div class="page" id="ai-council"><span class="loader"></span></div>';
  try {
    if (!centerData) centerData = await api('/models/center');
  } catch (e) {
    fail(e);
    return;
  }
  drawCouncil();
}

function drawCouncil() {
  const holder = $('#ai-council');
  if (!holder) return;
  const providers = centerData?.providers || [];
  const options = [];
  for (const p of providers) {
    if (p.models.length) {
      options.push({
        provider: p.id,
        providerName: p.name,
        model: p.models[0].id,
        label: p.models[0].name,
        ready: p.has_key,
      });
    }
  }
  const results = (councilReport?.responses || [])
    .map((r) => {
      const ok = r.status === 'ok';
      return `<article class="ml-model ${ok ? 'active' : ''}">
        <header>
          <div>
            <h3 dir="ltr">${esc(r.provider)} · ${esc(r.model)}</h3>
            <p>${ok ? `${r.latency_ms} ms` : `خطأ: ${esc(r.error || 'failed')}`}</p>
          </div>
          ${badge(ok ? 'أجاب' : 'تعذّر', ok ? 'ok' : 'warn')}
        </header>
        <div dir="auto" style="white-space:pre-wrap;font-size:14px;line-height:1.75">${ok ? esc(r.answer) : 'تأكّد من المفتاح أو الاتصال لهذا المزوّد.'}</div>
      </article>`;
    })
    .join('');

  holder.innerHTML = `
    <div class="ml-title">
      <h1>الوكيل الموحّد · مجلس النماذج (Multi-AI)</h1>
      <button type="button" class="secondary" data-do="go" data-page="chat">${icon('message-square-text', 16)} الوكيل الرئيسي</button>
    </div>
    <div class="ml-hero" style="margin-bottom:16px">
      <span class="ml-signal">${icon('users', 15)} وكيل مستقل · يجتمع فيه كل النماذج</span>
      <h2>اسأل عدة نماذج ذكاء اصطناعي في نفس اللحظة</h2>
      <p>يعمل هذا الوكيل بشكل مستقل تمامًا دون المساس بالوكيل الرئيسي. اختر النماذج التي تريد استشارتها وأرسل سؤالك لتحصل على إجابات كل نموذج جنبًا إلى جنب.</p>
    </div>
    <form id="council-form" data-submit="council-send" class="ml-server" style="margin-bottom:18px;display:grid;gap:12px">
      <label>السؤال أو المهمة
        <textarea name="prompt" rows="3" dir="auto" required placeholder="اكتب سؤالك هنا لتجيبك كل النماذج المختارة معًا..." style="width:100%;border-radius:12px;border:1px solid var(--border);padding:10px;background:var(--raised);color:var(--ink)">${esc(councilPrompt)}</textarea>
      </label>
      <div>
        <strong style="display:block;margin-bottom:8px;font-size:13.5px">اختر النماذج المشاركة (حتى 12 نموذجًا):</strong>
        <div style="display:flex;flex-wrap:wrap;gap:8px">
          ${options
            .map(
              (o) => `<label style="display:inline-flex;align-items:center;gap:6px;padding:6px 10px;border:1px solid var(--line);border-radius:10px;background:var(--subtle);font-size:12.5px;cursor:pointer">
                <input type="checkbox" name="target" value="${esc(o.provider)}|${esc(o.model)}" ${o.ready ? 'checked' : ''}>
                <span>${esc(o.providerName)}</span>
              </label>`,
            )
            .join('')}
        </div>
      </div>
      <div><button type="submit" class="primary">${icon('send', 16)} إرسال إلى كل النماذج المختارة</button></div>
    </form>
    <div id="ml-results">${results || empty('users', 'جاهز للاستشارة الجماعية', 'اختر النماذج وأرسل سؤالك أعلاه لعرض إجابات كل نموذج هنا.')}</div>
  `;
}

actions({
  'render-center': renderCenter,
  'render-council': renderCouncil,
  'render-keys': renderKeys,
  'render-diagnostics': renderDiagnostics,
  'council-send': async (form) => {
    const fd = new FormData(form);
    councilPrompt = String(fd.get('prompt') || '').trim();
    const picked = fd.getAll('target').map((v) => {
      const [provider, model] = String(v).split('|');
      return { provider, model };
    });
    if (!picked.length) {
      notify('اختر نموذجًا واحدًا على الأقل', 'bad');
      return;
    }
    const btn = form.querySelector('button[type=submit]');
    btn.disabled = true;
    try {
      councilReport = await write('/council/ask', 'POST', { prompt: councilPrompt, targets: picked });
      drawCouncil();
      notify(`اكتمل الرد من ${councilReport.succeeded}/${councilReport.total} نموذجًا`);
    } finally {
      btn.disabled = false;
    }
  },
  'mc-search': (el) => {
    searchQ = el.value;
    drawCenter();
  },
  'mc-provider': (el) => {
    selectedProvider = el.value;
    drawCenter();
  },
  'mc-tier': (el) => {
    tierFilter = el.dataset.key;
    drawCenter();
  },
  'mc-activate': async (el) => {
    const prov = el.dataset.provider;
    const mod = el.dataset.model;
    const patch = { provider: prov };
    if (prov === 'ollama') patch.ollama_model = mod;
    else if (prov === 'openai') patch.openai_model = mod;
    else if (prov === 'device') patch.device_model = mod;
    else patch.provider_models = { ...(S.preferences.provider_models || {}), [prov]: mod };
    await savePrefs(patch);
    notify(`تم تفعيل ${mod} (${prov})`);
    await go('chat');
  },
  'mc-toggle': async (el) => {
    await write('/models/toggle', 'PUT', {
      provider: el.dataset.provider,
      model_id: el.dataset.model,
      disabled: el.dataset.disabled === 'true',
    });
    await renderCenter();
  },
  'mc-del-custom': async (el) => {
    if (!(await ask('حذف النموذج المخصّص؟', el.dataset.model, 'حذف', true))) return;
    await write(
      `/models/custom/${encodeURIComponent(el.dataset.provider)}/${encodeURIComponent(el.dataset.model)}`,
      'DELETE',
    );
    await renderCenter();
    notify('تم حذف النموذج');
  },
  'mc-add-modal': () => {
    const providers = centerData?.providers || [];
    dialog(
      'إضافة نموذج يدويًا',
      `<form data-submit="mc-add-submit" style="display:grid;gap:10px">
        <label>المزوّد
          <select name="provider" required>${providers.map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join('')}</select>
        </label>
        <label>معرّف النموذج (Model ID)
          <input name="model_id" dir="ltr" required placeholder="مثال: gpt-4.1-nano">
        </label>
        <label>الاسم المعروض
          <input name="name" placeholder="اسم اختياري">
        </label>
        <label style="display:flex;align-items:center;gap:8px"><input type="checkbox" name="free"> نموذج مجاني</label>
        <footer><button type="submit" class="primary">حفظ</button><button type="button" class="secondary" data-do="close">إلغاء</button></footer>
      </form>`,
    );
  },
  'mc-add-submit': async (form) => {
    const fd = new FormData(form);
    await write('/models/custom', 'POST', {
      provider: fd.get('provider'),
      model_id: fd.get('model_id'),
      name: fd.get('name') || '',
      free: fd.get('free') === 'on',
      capabilities: ['chat'],
    });
    close();
    await renderCenter();
    notify('تمت إضافة النموذج');
  },
  'key-add': async (form) => {
    const fd = new FormData(form);
    await write('/keys', 'POST', {
      provider: fd.get('provider'),
      label: fd.get('label') || '',
      key: fd.get('key'),
    });
    form.reset();
    await renderKeys();
    notify('تم حفظ المفتاح بأمان');
  },
  'key-activate': async (el) => {
    await write(`/keys/${el.dataset.id}`, 'PUT', { active: true });
    await renderKeys();
    notify('تم تفعيل المفتاح');
  },
  'key-delete': async (el) => {
    if (!(await ask('حذف مفتاح API؟', 'لن يتمكن المزوّد المرتبط من استخدامه بعد الحذف.', 'حذف', true))) return;
    await write(`/keys/${el.dataset.id}`, 'DELETE');
    await renderKeys();
    notify('تم حذف المفتاح');
  },
  'key-test': async (el) => {
    el.disabled = true;
    try {
      const res = await write(`/keys/${el.dataset.id}/test`, 'POST', {});
      await renderKeys();
      notify(res.status === 'valid' ? 'المفتاح صالح!' : `حالة المفتاح: ${res.status}`, res.status === 'valid' ? 'ok' : 'bad');
    } finally {
      el.disabled = false;
    }
  },
  'diag-run': async (el) => {
    el.disabled = true;
    try {
      diagReport = await write('/diagnostics/run', 'POST', {});
      drawDiagnostics();
      notify('اكتمل الفحص التشخيصي');
    } finally {
      el.disabled = false;
    }
  },
});
