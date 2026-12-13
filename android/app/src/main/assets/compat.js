// Use ES5 here so even an outdated WebView can show an actionable diagnostic.
(function () {
  try {
    if (localStorage.getItem('rem:theme') === 'dark') document.documentElement.dataset.theme = 'dark';
  } catch (e) {
    void e;
    /* Optional setting. */
  }
  window.setTimeout(function () {
    if (window.remBack) return;
    var caption = document.getElementById('launch-caption');
    if (caption)
      caption.textContent = 'تعذّر تشغيل الواجهة. حدّث Android System WebView أو Chrome ثم أعد فتح التطبيق.';
  }, 15000);
})();
