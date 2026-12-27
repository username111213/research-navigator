/* Не изменяет существующие вкладки и скрипты каталога. */
(() => {
  if (document.getElementById('rnCommunityNav')) return;
  const nav = document.createElement('nav');nav.id='rnCommunityNav';nav.setAttribute('aria-label','Дополнительные возможности');
  nav.style.cssText='display:flex;gap:14px;align-items:center;flex-wrap:wrap;padding:12px 0;font:600 14px system-ui';
  const a=document.createElement('a');a.href='suggest.html';a.textContent='↗ Предложить конференцию';a.style.cssText='color:#14658a;text-decoration:underline;text-underline-offset:3px';
  const b=document.createElement('a');b.href='admin.html';b.textContent='Вход администратора';b.style.cssText='color:#607b8a;font-size:12px;text-decoration:underline;text-underline-offset:3px';
  nav.append(a,b);
  const target=document.querySelector('#panel-catalog .section-head')||document.querySelector('.tabs');
  if(target)target.insertAdjacentElement('afterend',nav);else document.querySelector('main')?.prepend(nav);
})();
