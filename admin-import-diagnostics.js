/* Research Navigator import diagnostics v12.14.1: diagnostic panel is visible immediately.
 * Does not log request bodies, bearer tokens, cookies, or OAuth data. */
(() => {
  'use strict';
  const VERSION = '12.15';
  const API_PATH = '/api/admin/preview';
  const state = {requestCount: 0, lastData: null, lastError: null};
  const escapeText = v => String(v === undefined || v === null ? '' : v);
  function panel() {
    let el = document.getElementById('rn-import-diagnostics');
    if (el) return el;
    const form = document.getElementById('publish');
    if (!form) return null;
    el = document.createElement('section');
    el.id = 'rn-import-diagnostics';
    el.className = 'card';
    el.style.marginTop = '16px';
    el.setAttribute('aria-live', 'polite');
    form.closest('.card')?.before(el);
    return el;
  }
  function line(parent, tag, content) {
    const node = document.createElement(tag);
    node.textContent = content;
    parent.append(node);
    return node;
  }
  function draw() {
    const root = panel();
    if (!root) return;
    root.replaceChildren();
    line(root, 'h2', 'Отчет об импорте · диагностика v' + VERSION);
    if (!state.requestCount) {
      line(root, 'p', 'Диагностика подключена. Нажмите «Получить сведения с сайта», чтобы увидеть ответ Worker.');
      return;
    }
    if (state.lastError) {
      line(root, 'p', 'Запрос №' + state.requestCount + ': ' + state.lastError);
      return;
    }
    const d = state.lastData;
    if (!d) { line(root, 'p', 'Запрос выполняется…'); return; }
    line(root, 'p', 'Запрос №' + state.requestCount + '. Версия Worker: ' + escapeText(d.metadata_version || 'не указана'));
    const rows = [
      ['Название', d.title], ['Страна', d.country], ['Город', d.city],
      ['Дедлайн', d.deadline], ['Начало', d.start_date], ['Окончание', d.end_date],
      ['Тематики', Array.isArray(d.sections) ? d.sections.length + ' пунктов' : escapeText(d.sections)],
      ['Направления', Array.isArray(d.section_groups) ? d.section_groups.length + ' групп' : (Array.isArray(d.topics) ? d.topics.length + ' терминов' : '—')],
      ['Языки проведения', (d.event_languages || d.languages || []).join?.(', ') || 'Не подтверждены'],
      ['Языки статей', (d.submission_languages || []).join?.(', ') || 'Не указаны'],
      ['Call for Papers', d.cfp_url || 'не обнаружен'],
      ['HTML / динамическое содержимое', Array.isArray(d.page_diagnostics) ? d.page_diagnostics.map(p=>`${p.url}: HTML ${p.html_bytes} символов, видимый текст ${p.visible_characters}, встроенные данные ${p.embedded_characters}`).join('; ') : 'Нет данных'],
      ['Точность проверки', d.cfp_found && !(d.sections||[]).length && !d.deadline ? 'CFP открыта, но пригодные для извлечения сведения не найдены. Возможно, контент загружается JavaScript.' : 'Полноту и источники следует проверить вручную']
    ];
    const table = document.createElement('table');
    table.style.cssText = 'width:100%;border-collapse:collapse;font-size:14px';
    for (const [label, value] of rows) {
      const tr = document.createElement('tr');
      for (const item of [label, escapeText(value || '—')]) {
        const cell = document.createElement('td');
        cell.style.cssText = 'padding:7px 8px;border-bottom:1px solid #dce4eb;overflow-wrap:anywhere';
        cell.textContent = item;
        tr.append(cell);
      }
      table.append(tr);
    }
    root.append(table);
    const details = document.createElement('details');
    const summary = document.createElement('summary');
    summary.textContent = 'Прочитанные страницы, ошибки и проверка ответа';
    details.append(summary);
    const ul = document.createElement('ul');
    for (const url of d.pages_checked || []) line(ul, 'li', 'Прочитана: ' + url);
    for (const item of d.fetch_failures || []) line(ul, 'li', 'Ошибка: ' + escapeText(item.url) + ' — ' + escapeText(item.error));
    if (!ul.children.length) line(ul, 'li', 'Worker не передал перечень прочитанных страниц.');
    details.append(ul);
    root.append(details);
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = 'Скопировать безопасный диагностический отчет';
    button.style.marginTop = '12px';
    button.onclick = async () => {
      const safe = {
        diagnostic_version: VERSION, metadata_version: d.metadata_version || null,
        deadline: d.deadline || null, start_date: d.start_date || null, end_date: d.end_date || null,
        sections_count: Array.isArray(d.sections) ? d.sections.length : 0,
        topics_count: Array.isArray(d.topics) ? d.topics.length : 0,
        cfp_found: Boolean(d.cfp_found), cfp_url: d.cfp_url || null,
        pages_checked: d.pages_checked || [], fetch_failures: d.fetch_failures || [],
        field_diagnostics: d.field_diagnostics || {}, page_diagnostics: d.page_diagnostics || []
      };
      try { await navigator.clipboard.writeText(JSON.stringify(safe, null, 2)); button.textContent = 'Отчет скопирован'; }
      catch { button.textContent = 'Не удалось скопировать'; }
    };
    root.append(button);
  }
  // Install intercept immediately, before admin.js and admin-preview-v12.10.js.
  const originalFetch = window.fetch.bind(window);
  window.fetch = async function(...args) {
    const raw = args[0];
    const url = typeof raw === 'string' ? raw : (raw && raw.url) || '';
    const isPreview = url.includes(API_PATH);
    if (isPreview) { state.requestCount++; state.lastData = null; state.lastError = null; draw(); }
    try {
      const response = await originalFetch(...args);
      if (isPreview) {
        try {
          const d = await response.clone().json();
          if (response.ok) { state.lastData = d; }
          else { state.lastError = 'HTTP ' + response.status + ': ' + escapeText(d.error || 'Ошибка Worker'); }
        } catch (err) { state.lastError = 'Worker вернул не-JSON ответ: ' + err.message; }
        draw();
      }
      return response;
    } catch (err) {
      if (isPreview) { state.lastError = 'Сетевая ошибка: ' + err.message; draw(); }
      throw err;
    }
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', draw, {once:true});
  else draw();
})();
