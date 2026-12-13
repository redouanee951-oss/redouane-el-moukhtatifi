// Android is the only entry point which imports this module. No external origin
// gets a port, a key, API access or a direct Android JavascriptInterface.
import {
  $,
  S,
  APIError,
  device,
  messages,
  actions,
  ask,
  call,
  close,
  dialog,
  esc,
  fail,
  formFooter,
  go,
  hidePopup,
  notify,
  sync,
  topbar,
  write,
} from './ui.js';

if (window.top !== window || location.origin !== 'https://appassets.androidplatform.net') {
  throw new Error('Only the installed application may use this transport');
}
S.android = true;
Object.assign(messages, {
  document_error: 'تعذّر فتح الملف أو حفظه. جرّب اختيار مجلّد آخر.',
  remove_key_first: 'أزل مفتاح API المحفوظ قبل تغيير عنوان المزوّد السحابي.',
  mobile_engine: 'تعذّر بدء المحرّك المحلي على الهاتف. أغلق التطبيق وأعد فتحه.',
  network: 'انقطع الاتصال بالمحرّك المحلي. أغلق التطبيق وأعد فتحه.',
  model_required:
    'للدردشة بلا مفتاح، نزّل نموذجًا مرة واحدة من مكتبة النماذج ثم فعّله. تبقى الأدوات المحلية جاهزة.',
  sandbox_unavailable:
    'تشغيل شيفرة غير موثوقة غير متاح على Android. يمكنك استخدام مراجعة Python دون تشغيلها.',
});

let sequence = 0;
let activePort;
let incoming = '';
const pending = new Map();
let activate;
const connected = new Promise((resolve) => {
  activate = resolve;
});
const BLOCK = 32768;

function onReply(event) {
  const part = event.data;
  if (typeof part !== 'string' || !['.', '+'].includes(part[0]) || part.length > BLOCK + 1) return;
  incoming += part.slice(1);
  if (incoming.length > 12 * 1024 * 1024 + 16) {
    incoming = '';
    return;
  }
  if (part[0] === '+') return;
  const text = incoming;
  incoming = '';
  const index = text.indexOf(':');
  const id = text.slice(0, index);
  const task = pending.get(id);
  if (!task) return;
  clearTimeout(task.timer);
  pending.delete(id);
  try {
    const response = JSON.parse(text.slice(index + 1));
    if (response.error) task.reject(new APIError(response.error));
    else task.resolve(response.result);
  } catch {
    task.reject(new APIError('network'));
  }
}

window.addEventListener('message', (event) => {
  if (activePort || event.data !== 'rem:port' || event.ports.length !== 1) return;
  activePort = event.ports[0];
  activePort.onmessage = onReply;
  activePort.start();
  activate(activePort);
});

function rpc(action, data) {
  return new Promise((resolve, reject) => {
    const id = String(++sequence);
    const text = `${id}:${action}:${action === 'source' ? data : JSON.stringify(data)}`;
    if (text.length > 4 * 1024 * 1024 + 8192) return reject(new APIError('body_too_large'));
    const timer = setTimeout(
      () => {
        pending.delete(id);
        reject(new APIError('network'));
      },
      ['save', 'pick'].includes(action) ? 900000 : 165000,
    );
    pending.set(id, { resolve, reject, timer });
    connected.then((port) => {
      if (!pending.has(id)) return;
      try {
        for (let start = 0; start < text.length;) {
          let end = Math.min(start + BLOCK, text.length);
          if (end < text.length && /[\uD800-\uDBFF]/.test(text[end - 1])) end--;
          port.postMessage((end === text.length ? '.' : '+') + text.slice(start, end));
          start = end;
        }
      } catch {
        pending.delete(id);
        clearTimeout(timer);
        reject(new APIError('network'));
      }
    });
  });
}

device.request = (path, method, body, confirmed) => rpc('api', { path, method, body, confirmed });
device.save = async (filename, data) => {
  try {
    const content = typeof data === 'string' ? { content: data } : { ticket: data.ticket };
    if (await rpc('save', { filename, ...content })) notify('تم حفظ الملف');
  } catch (e) {
    fail(e);
  }
};

async function chooseFile(input) {
  const selected = await rpc('pick', { backup: input.id === 'backup-picker' });
  if (!selected || !input.isConnected) return;
  const raw = atob(selected.base64);
  const buf = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) buf[i] = raw.charCodeAt(i);
  const transfer = new DataTransfer();
  transfer.items.add(new File([buf], selected.name));
  input.files = transfer.files;
  input.dispatchEvent(new Event('change', { bubbles: true }));
}

document.addEventListener(
  'click',
  (e) => {
    const input = e.target.closest('input[type=file]');
    const link = e.target.closest('a[href]');
    if (input) {
      e.preventDefault();
      chooseFile(input).catch(fail);
    } else if (link) {
      e.preventDefault();
      if (/^https:\/\/(ar|es|en|fr)\.wikipedia\.org\/\?curid=\d+$/.test(link.href)) {
        ask('فتح المصدر خارج التطبيق؟', link.href, 'فتح').then((ok) => {
          if (ok) rpc('source', link.href).catch(fail);
        });
      }
    }
  },
  true,
);

new MutationObserver(() => {
  rpc('theme', document.documentElement.dataset.theme === 'dark').catch(() => {});
}).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

window.remBack = () => {
  if ($('#confirm').open) $('#confirm').close('no');
  else if ($('#modal').open) close();
  else if (!$('#popup').hidden) hidePopup();
  else if (document.body.classList.contains('drawer')) document.body.classList.remove('drawer');
  else if (S.page !== 'chat') go('chat');
  else if (S.cid) call('new');
  else return false;
  return true;
};

actions({
  'device-addresses': () =>
    dialog(
      'عناوين المزوّدين',
      `
    <form id="addresses" data-submit="set-addresses" autocomplete="off">
      <label>خدمة Ollama<input name="ollama" type="url" maxlength="240" dir="ltr" spellcheck="false" required value="${esc(S.providers.ollama)}"></label>
      <p>العنوان 127.0.0.1 يعني هذا الهاتف، وليس حاسوبك. لخادم آخر استعمل عنوان HTTPS موثوقًا.</p>
      <label>تعبئة عنوان الخدمة المتوافقة<select data-change="provider-preset" dir="ltr">
        <option value="">عنوان مخصّص</option>
        ${[
          ['OpenRouter', 'https://openrouter.ai/api/v1'],
          ['OpenAI', 'https://api.openai.com/v1'],
          ['Google Gemini', 'https://generativelanguage.googleapis.com/v1beta/openai'],
          ['Groq', 'https://api.groq.com/openai/v1'],
          ['DeepSeek', 'https://api.deepseek.com/v1'],
          ['Mistral AI', 'https://api.mistral.ai/v1'],
          ['Together AI', 'https://api.together.xyz/v1'],
          ['xAI', 'https://api.x.ai/v1'],
          ['Cerebras', 'https://api.cerebras.ai/v1'],
          ['NVIDIA', 'https://integrate.api.nvidia.com/v1'],
          ['Hugging Face Router', 'https://router.huggingface.co/v1'],
          ['Fireworks', 'https://api.fireworks.ai/inference/v1'],
        ]
          .map(
            ([name, address]) =>
              `<option value="${address}" ${address === S.providers.openai ? 'selected' : ''}>${name}</option>`,
          )
          .join('')}
      </select></label>
      <label>خدمة متوافقة مع OpenAI<input name="openai" type="url" maxlength="240" dir="ltr" spellcheck="false" required value="${esc(S.providers.openai)}"></label>
      <p>القائمة عناوين مسبقة لا ضمانًا للتوافق. ضع العنوان الأساسي فقط، مثل <bdi>https://api.openai.com/v1</bdi>. لا تكتب المفتاح هنا. أزِل المفتاح السابق قبل تغيير العنوان.</p>
      ${formFooter('مراجعة التغيير')}
    </form>`,
    ),
  'provider-preset': (el) => {
    if (el.value) $('#addresses [name=openai]').value = el.value;
  },
  'set-addresses': async (_form, values) => {
    const addresses = Object.fromEntries(values);
    if (
      !(await ask(
        'تأكيد عناوين الخدمة',
        `Ollama: ${addresses.ollama} · OpenAI: ${addresses.openai}. استخدم خدمات تثق بها فقط.`,
        'حفظ',
      ))
    )
      return;
    await write('/device/addresses', 'PUT', addresses);
    S.models = undefined;
    await sync();
    close();
    topbar();
    await go('settings');
    notify('حُفظت العناوين على هذا الهاتف');
  },
});
