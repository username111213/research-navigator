/* Research Navigator Admin Autofill v12.3.1
 * Additive upgrade, works with current /api/admin/preview response.
 * Does not send extra data or modify authorization.
 */
(() => {
'use strict';
const $ = id => document.getElementById(id);
const btn = $('metadata');
if (!btn || !$('publish')) return;
const status = $('status');
function note(text, bad=false) {
  status.hidden=false;
  status.className='status '+(bad?'error':'ok');
  status.textContent=text;
}
function write(id,value){const el=$(id);if(!el||!value||String(value).trim()==='')return false;if(el.value.trim())return false;el.value=String(value).trim();el.dispatchEvent(new Event('change',{bubbles:true}));return true;}
const months={january:1,february:2,march:3,april:4,may:5,june:6,july:7,august:8,september:9,october:10,november:11,december:12,января:1,февраля:2,марта:3,апреля:4,мая:5,июня:6,июля:7,августа:8,сентября:9,октября:10,ноября:11,декабря:12};
const iso=(y,m,d)=> {const dt=new Date(Date.UTC(+y,+m-1,+d));return dt.getUTCFullYear()===+y&&dt.getUTCMonth()===+m-1&&dt.getUTCDate()===+d?`${y}-${String(m).padStart(2,'0')}-${String(d).padStart(2,'0')}`:'';};
const dateFrom = str => {
 let m=str.match(/\b(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})\b/);if(m)return iso(m[1],m[2],m[3]);
 m=str.match(/\b(\d{1,2})[./](\d{1,2})[./](20\d{2})\b/);if(m)return iso(m[3],m[2],m[1]);
 m=str.match(/\b(\d{1,2})\s+(января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря|January|February|March|April|May|June|July|August|September|October|November|December)[,\s]+(20\d{2})\b/i);if(m)return iso(m[3],months[m[2].toLowerCase()],m[1]);
 m=str.match(/\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})(?:st|nd|rd|th)?[,]?\s+(20\d{2})\b/i);if(m)return iso(m[3],months[m[1].toLowerCase()],m[2]);
 return '';
};
const firstDate = t => {const p=/\b(?:20\d{2}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[./]\d{1,2}[./]20\d{2}|(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2}(?:st|nd|rd|th)?[,]?\s+20\d{2}|\d{1,2}\s+(?:января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря|January|February|March|April|May|June|July|August|September|October|November|December)[,\s]+20\d{2})\b/ig;for(const m of t.matchAll(p)){const d=dateFrom(m[0]);if(d)return d;}return '';};
function datesFromText(text){
 const lines=text.split(/[\n\r]+/).map(s=>s.trim()).filter(Boolean);
 let deadline='',start='',end='';
 for(let i=0;i<lines.length;i++){
  const line=lines[i]; const window=line+' '+(lines[i+1]||'');
  if(/(?:submission|paper|abstract|full.paper|call.for.papers|deadline|due.date|прием|приём|подач|дедлайн)/i.test(line)&&!/notification|acceptance|camera.ready/i.test(line))deadline ||= firstDate(window);
  if(/(?:conference time|conference dates|event dates|conference venue|даты проведения|дата проведения|дата конференции)/i.test(line))start ||= firstDate(window);
 }
 // Range e.g. March 19-21, 2027 or 19–21 марта 2027
 let m=text.match(/\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})\s*[-–—]\s*(\d{1,2})[,]?\s+(20\d{2})/i);
 if(m){start||=iso(m[4],months[m[1].toLowerCase()],m[2]);end ||=iso(m[4],months[m[1].toLowerCase()],m[3]);}
 m=text.match(/\b(\d{1,2})\s*[-–—]\s*(\d{1,2})\s+(января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)\s+(20\d{2})/i);
 if(m){start||=iso(m[4],months[m[3].toLowerCase()],m[1]);end||=iso(m[4],months[m[3].toLowerCase()],m[2]);}
 return {deadline,start,end};
}
const topics=[
 ['Machine Learning','machine learning|машинн(?:ое|ого) обучен'],
 ['Deep Learning','deep learning|глубок(?:ое|ого) обучен'],
 ['Natural Language Processing','natural language processing|\\bNLP\\b|обработк[аи] естественн'],
 ['Computer Vision','computer vision|компьютерн(?:ое|ого) зрени'],
 ['Big Data','big data|больших данных'],
 ['Artificial Intelligence','artificial intelligence|искусственн(?:ый|ого) интеллект'],
 ['Robotics','robotics|робототехник'],
 ['Cybersecurity','cybersecurity|кибербезопасност'],
 ['Data Mining','data mining|интеллектуальн(?:ый|ого) анализ данных'],
 ['Education','education|образовани'],
 ['Linguistics','linguistics|лингвистик'],
 ['Geophysics','geophysics|геофизик'],
 ['Social Network Analysis','social network analysis|анализ социальн'],
 ['Cognitive Computing','cognitive computing|когнитивн(?:ые|ых) вычислен']
];
function fillFromText(text, {title='',url=''}={}){
 const combined=[title,text].filter(Boolean).join('\n');let updated=[];
 if(write('official',url))updated.push('адрес');
 const nameLine=title||combined.split('\n').find(l=>/\bconference\b|\bsymposium\b|конференц/i.test(l)&&l.length>=12)||'';
 if(nameLine&&write('name',nameLine.slice(0,240)))updated.push('название');
 const d=datesFromText(combined);for(const [key,id] of [['deadline','deadline'],['start','start'],['end','end']])if(write(id,d[key]))updated.push(id==='deadline'?'дедлайн':id==='start'?'начало':'окончание');
 const places=[['Китай','China|Китай'],['Узбекистан','Uzbekistan|Узбекистан'],['Казахстан','Kazakhstan|Казахстан'],['Южная Корея','South Korea|Republic of Korea|Южная Корея'],['Азербайджан','Azerbaijan|Азербайджан'],['Кыргызстан','Kyrgyzstan|Кыргызстан'],['Армения','Armenia|Армения'],['Таджикистан','Tajikistan|Таджикистан'],['Туркменистан','Turkmenistan|Туркменистан']];
 for(const [country,rx] of places){if(new RegExp(rx,'i').test(combined)){if(write('country',country))updated.push('страна');break;}}
 const cities=[['Чунцин','Chongqing|Чунцин'],['Ташкент','Tashkent|Ташкент'],['Алматы','Almaty|Алматы'],['Астана','Astana|Астана'],['Баку','Baku|Баку'],['Бишкек','Bishkek|Бишкек'],['Ереван','Yerevan|Ереван'],['Душанбе','Dushanbe|Душанбе'],['Сеул','Seoul|Сеул'],['Самарканд','Samarkand|Самарканд']];
 for(const [city,rx] of cities){if(new RegExp(rx,'i').test(combined)){if(write('city',city))updated.push('город');break;}}
 const found=topics.filter(([,rx])=>new RegExp(rx,'i').test(combined)).map(([name])=>name);
 if(found.length&&write('topic',found.join(', ')))updated.push('тематика');
 if(/\bEnglish\b|английск/i.test(combined)){if(write('languages','Английский'))updated.push('язык');}
 if(text.trim().length>40&&write('description',text.slice(0,1000)))updated.push('описание');
 return updated;
}
// Decorate the existing preview handler so its private image state is preserved.
const originalPreview=btn.onclick;
btn.onclick=async()=>{
 const source=$('source').value.trim();if(!source)return note('Вставьте HTTPS-ссылку на конференцию.',true);
 if(typeof originalPreview!=='function')return note('Не загружен основной модуль админ-панели.',true);
 await originalPreview();
 const title=$('name').value;
 const desc=$('description').value;
 if(!title&&!desc)return; // Original handler already displayed a request error.
 const updated=fillFromText(desc,{title,url:$('official').value||source});
 note('Импорт завершен. Дополнительно заполнено: '+(updated.join(', ')||'новых полей нет')+'. Проверьте сроки, тематики и стоимость по Call for Papers. Полный анализ HTML требует доработки Worker.');
};
const extract=$('extract');extract.onclick=()=>{
 const text=$('rawText').value.trim();if(!text)return note('Сначала вставьте текст письма или распознайте изображение.',true);
 const updated=fillFromText(text);note('Из текста заполнено: '+(updated.join(', ')||'новых полей нет')+'. Проверьте название, даты, Topics и индексацию по первоисточнику.');
};
})();
