(() => {
  const origin = new URL('.',document.currentScript.src).href.slice(0,-1);
  const button = document.createElement('button');
  button.type = 'button';
  button.textContent = 'Написать нам';
  button.style.cssText = 'position:fixed;right:16px;bottom:16px;z-index:2147483646;border:0;background:#11675e;color:white;padding:14px 22px;border-radius:30px;font:600 16px system-ui;cursor:pointer;width:auto';
  const frame = document.createElement('iframe');
  frame.title = 'Поддержка';
  frame.style.cssText = 'display:none;position:fixed;right:16px;bottom:80px;width:min(380px,calc(100vw - 32px));height:min(580px,calc(100dvh - 100px));border:0;border-radius:18px;box-shadow:0 12px 56px #16273f33;background:white;z-index:2147483646';
  button.setAttribute('aria-expanded','false');
  button.onclick = () => {
    if (!frame.src) frame.src = origin + '/chat';
    const open = frame.style.display === 'none';
    frame.style.display = open ? 'block' : 'none';
    button.textContent = open ? 'Закрыть чат' : 'Написать нам';
    button.setAttribute('aria-expanded',String(open));
  };
  document.body.append(frame, button);
})();
