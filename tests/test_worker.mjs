import fs from 'node:fs';import assert from 'node:assert/strict';
const raw=fs.readFileSync(new URL('../worker/index.js',import.meta.url),'utf8');
const mod=await import('data:text/javascript;base64,'+Buffer.from(raw).toString('base64'));
const env={SITE_URL:'https://username111213.github.io/research-navigator/',SESSION_KEY:'test-secret-with-long-entropy-123456',REPO_OWNER:'username111213',REPO_NAME:'research-navigator',GITHUB_PAT:'secret',OAUTH_CLIENT_ID:'client',OAUTH_CLIENT_SECRET:'secret',OWNER_GITHUB_ID:'42',TURNSTILE_SECRET:'turnstile',TURNSTILE_SITEKEY:'sitekey'};
const original=globalThis.fetch;
let issues=[],catalog={updated_at:'',conferences:[{id:'old',name:'Existing conference',url:'https://univ.edu/conf',start_date:'2027-01-01'}]},putCount=0,oauthId=42;
function fetchMock(input,opts={}){const u=String(input);if(u.includes('siteverify'))return Promise.resolve(new Response(JSON.stringify({success:true}),{status:200}));if(u.includes('/login/oauth/access_token'))return Promise.resolve(new Response(JSON.stringify({access_token:'oauth-token'})));if(u==='https://api.github.com/user')return Promise.resolve(new Response(JSON.stringify({id:oauthId,login:'username111213'})));
if(u.endsWith('/issues')&&opts.method==='POST'){const i={number:issues.length+1,title:JSON.parse(opts.body).title,body:JSON.parse(opts.body).body,html_url:'https://github.com/example/issues/1'};issues.push(i);return Promise.resolve(new Response(JSON.stringify(i)));}
if(u.includes('/issues?'))return Promise.resolve(new Response(JSON.stringify(issues)));
if(u.endsWith('/issues/1')){if(opts.method==='PATCH')return Promise.resolve(new Response(JSON.stringify({state:'closed'})));return Promise.resolve(new Response(JSON.stringify(issues[0])));}
if(u.includes('/contents/data/conferences.json')){if(opts.method==='PUT'){catalog=JSON.parse(Buffer.from(JSON.parse(opts.body).content,'base64').toString());putCount++;return Promise.resolve(new Response(JSON.stringify({content:{sha:'newsha'}})));}return Promise.resolve(new Response(JSON.stringify({sha:'s1',content:Buffer.from(JSON.stringify(catalog)).toString('base64')})));}
if(u==='https://univ.edu/new-conf')return Promise.resolve(new Response('<html><title>International Conference on Machine Learning 2027</title><meta property="og:image" content="https://univ.edu/banner.png"></html>',{headers:{'content-type':'text/html'}}));
throw Error('Unhandled fetch '+u);}
globalThis.fetch=fetchMock;
const base='https://rn-admin.example.workers.dev';
function req(path,{method='GET',body,token,origin=true}={}){const h={};if(token)h.Authorization='Bearer '+token;if(origin)h.Origin='https://username111213.github.io';if(body)h['Content-Type']='application/json';return new Request(base+path,{method,headers:h,...(body?{body:JSON.stringify(body)}:{})});}
let r=await mod.default.fetch(req('/api/suggest',{method:'POST',body:{url:'https://univ.edu/new-conf',turnstile:'test'}}),env);assert.equal(r.status,200);assert.equal(issues.length,1);
r=await mod.default.fetch(req('/api/admin/suggestions'),env);assert.equal(r.status,401);
r=await mod.default.fetch(req('/auth/login',{origin:false}),env);if(r.status!==302)console.log('login error',await r.clone().text());assert.equal(r.status,302);const state=new URL(r.headers.get('Location')).searchParams.get('state');assert.ok(state);
r=await mod.default.fetch(req('/auth/callback?code=abc&state='+encodeURIComponent(state),{origin:false}),env);assert.equal(r.status,302);const hash=r.headers.get('Location').split('#session=')[1];assert.ok(hash);
r=await mod.default.fetch(req('/api/admin/suggestions',{token:hash}),env);assert.equal(r.status,200);assert.equal((await r.json()).items.length,1);
r=await mod.default.fetch(req('/api/admin/preview',{method:'POST',token:hash,body:{url:'https://univ.edu/new-conf'}}),env);assert.equal((await r.json()).title,'International Conference on Machine Learning 2027');
const conf={name:'International Conference on Machine Learning 2027',url:'https://univ.edu/new-conf',country:'Казахстан',city:'Астана',start_date:'2027-03-19',end_date:'2027-03-21',deadline:'2027-02-10',topic:'Machine learning'};
r=await mod.default.fetch(req('/api/admin/publish',{method:'POST',token:hash,body:conf}),env);assert.equal(r.status,200);assert.equal(catalog.conferences.length,2);assert.equal(putCount,1);
r=await mod.default.fetch(req('/api/admin/publish',{method:'POST',token:hash,body:conf}),env);assert.equal(r.status,400);assert.equal(catalog.conferences.length,2);
oauthId=99;r=await mod.default.fetch(req('/auth/callback?code=abc&state='+encodeURIComponent(state),{origin:false}),env);assert.equal(r.status,403);
globalThis.fetch=original;console.log('Worker integration tests: 10 passed');
