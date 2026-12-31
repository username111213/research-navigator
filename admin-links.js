/* Research Navigator v12.8 — prominent actions available on every tab. */
(()=>{
  if(document.getElementById('rnCommunityNav'))return;
  const nav=document.createElement('nav');
  nav.id='rnCommunityNav';nav.className='rn-community-actions';
  nav.setAttribute('aria-label','Управление и предложения конференций');
  const suggest=document.createElement('a');suggest.href='suggest.html';suggest.className='rn-community-btn rn-community-btn-primary';
  suggest.innerHTML='<span class="rn-action-symbol" aria-hidden="true">＋</span><span>Предложить конференцию</span>';
  const admin=document.createElement('a');admin.href='admin.html';admin.className='rn-community-btn rn-community-btn-admin';
  admin.innerHTML='<span class="rn-action-symbol" aria-hidden="true">♙</span><span>Вход администратора</span>';
  nav.append(suggest,admin);
  const tabs=document.querySelector('.tabs');
  if(tabs)tabs.before(nav);else(document.querySelector('main')||document.body).prepend(nav);
})();
