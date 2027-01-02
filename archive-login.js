(()=>{'use strict';const $=id=>document.getElementById(id),cfg=window.RN_ADMIN_CONFIG||{};
 const token=sessionStorage.getItem('rn_admin_session')||'';
 function state(ok,msg=''){ $('archivePanel').hidden=!ok;$('login').hidden=ok;$('logout').hidden=!ok;$('identity').textContent=ok?'Вы вошли как администратор':(msg||'Вход не выполнен'); }
 $('login').onclick=()=>{sessionStorage.setItem('rn_archive_after_login','1');if(!cfg.api){$('identity').textContent='Адрес Worker отсутствует в config.js';return;}location.href=cfg.api+'/auth/login';};
 $('logout').onclick=()=>{sessionStorage.removeItem('rn_admin_session');state(false);location.reload();};
 if(!token){state(false);return;}
 fetch(cfg.api+'/api/admin/me',{headers:{Authorization:'Bearer '+token}}).then(async r=>{if(!r.ok)throw Error('Сеанс истек');state(true);$('archiveRefresh').click();}).catch(e=>{sessionStorage.removeItem('rn_admin_session');state(false,e.message);});
})();
