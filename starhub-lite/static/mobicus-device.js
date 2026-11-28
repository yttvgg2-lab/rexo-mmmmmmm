/* Mobicus device capability adapter.
 * Web fallback is deliberately limited. Native actions require the iOS host app
 * to install WKScriptMessageHandlerWithReply as "mobicusBridge".
 */
(function () {
  'use strict';
  const pending = new Map();
  let permissionCache = null;
  const permissionKey = {location:'location',haptics:'haptics',microphone:'microphone',notifications:'notifications',audio:'audio',bluetooth:'bluetooth',alarm:'alarm',app_usage:'app_usage',screen_state:'screen_state'};
  async function loadPermissions(force) {
    if (permissionCache && !force) return permissionCache;
    const response = await fetch('/api/device-permissions', {credentials:'same-origin',cache:'no-store'});
    if (!response.ok) throw new Error('無法讀取 Mobicus 裝置授權設定');
    const data = await response.json();
    permissionCache = data.permissions || {};
    return permissionCache;
  }
  async function authorize(capability, args) {
    const key = permissionKey[capability];
    if (!key) throw new Error('未登記的裝置能力');
    const policy = await loadPermissions();
    const mode = policy[key] || 'ask';
    if (mode === 'never') throw new Error('你已設定「永不允許」：' + capability);
    if (mode === 'ask') {
      const detail = args && args.reason ? String(args.reason).slice(0,180) : 'AI 希望使用手機功能：' + capability;
      if (!window.confirm(detail + '\\n\\n只批准這一次？')) throw new Error('你拒絕了這次裝置操作');
    }
    return mode;
  }
  const nativeHandler = () => window.webkit && window.webkit.messageHandlers &&
    window.webkit.messageHandlers.mobicusBridge;
  const makeId = () => (window.crypto && crypto.randomUUID)
    ? crypto.randomUUID() : 'mio-' + Date.now() + '-' + Math.random().toString(36).slice(2);
  function nativeRequest(capability, args) {
    const handler = nativeHandler();
    if (!handler) return Promise.reject(new Error('尚未連接 Mobicus iOS 原生 App'));
    const id = makeId();
    return new Promise((resolve, reject) => {
      const timeout = setTimeout(() => {
        pending.delete(id);
        reject(new Error('原生裝置操作逾時'));
      }, 60000);
      pending.set(id, {resolve, reject, timeout});
      try {
        handler.postMessage({id, type: 'mobicus.device.request', capability, args: args || {}});
      } catch (error) {
        clearTimeout(timeout); pending.delete(id); reject(error);
      }
    });
  }
  window.MobicusNativeReply = function (id, result) {
    const item = pending.get(String(id));
    if (!item) return;
    clearTimeout(item.timeout); pending.delete(String(id));
    if (result && result.ok) item.resolve(result.value);
    else item.reject(new Error((result && result.error) || '原生操作被拒絕'));
  };
  window.MobicusDevice = {
    capabilities() {
      const native = !!nativeHandler();
      return {
        native,
        geolocation: !!navigator.geolocation,
        vibration: typeof navigator.vibrate === 'function',
        notifications: 'Notification' in window,
        serviceWorker: 'serviceWorker' in navigator,
        webBluetooth: !!navigator.bluetooth,
        standalone: matchMedia('(display-mode: standalone)').matches || navigator.standalone === true,
        nativeCapabilities: native ? ['location', 'haptics', 'alarmkit', 'local_audio', 'bluetooth'] : []
      };
    },
    async refreshPermissions() { permissionCache = null; return loadPermissions(true); },
    async request(capability, args) {
      const mode = await authorize(capability, args || {});
      const nativeOnly = ['microphone','notifications','audio','bluetooth','alarm','app_usage','screen_state'];
      if (nativeOnly.includes(capability)) {
        if (nativeHandler()) return nativeRequest(capability, Object.assign({}, args || {}, {authorization_mode:mode}));
        return Promise.reject(new Error('此能力需要 Mobicus 原生 App 或對應系統整合：' + capability));
      }
      if (nativeHandler()) return nativeRequest(capability, Object.assign({}, args || {}, {authorization_mode:mode}));
      if (capability === 'location') return new Promise((resolve, reject) => {
        if (!navigator.geolocation) return reject(new Error('此瀏覽器不支援定位'));
        navigator.geolocation.getCurrentPosition(
          p => resolve({latitude: p.coords.latitude, longitude: p.coords.longitude, accuracy: p.coords.accuracy}),
          e => reject(new Error(e.message)),
          {enableHighAccuracy: false, timeout: 12000, maximumAge: 60000}
        );
      });
      if (capability === 'haptics') {
        if (!navigator.vibrate) return Promise.reject(new Error('此 iPhone 瀏覽器不支援震動，請使用原生 App'));
        navigator.vibrate(args && Array.isArray(args.pattern) ? args.pattern : [70]);
        return Promise.resolve({performed: true, mode: 'web-vibration'});
      }
      return Promise.reject(new Error('此能力需要 Mobicus iOS 原生 App：' + capability));
    }
  };
})();
