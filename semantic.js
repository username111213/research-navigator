// Multilingual MiniLM embeddings. Model files are downloaded, inference runs locally.
const model='Xenova/paraphrase-multilingual-MiniLM-L12-v2';
let encoderPromise;
async function encoder(){if(!encoderPromise)encoderPromise=import('https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.8.1').then(({pipeline})=>pipeline('feature-extraction',model,{dtype:'q8',device:'wasm'}));try{return await encoderPromise;}catch(err){encoderPromise=null;throw err;}}
const cache=new Map();
async function embedding(encode,text){if(cache.has(text))return cache.get(text);const result=await encode(text.slice(0,1600),{pooling:'mean',normalize:true});const array=Array.from(result.data);cache.set(text,array);if(cache.size>250){const first=cache.keys().next().value;cache.delete(first);}return array;}
function cosine(a,b){let n=0,da=0,db=0;for(let i=0;i<a.length;i++){n+=a[i]*b[i];da+=a[i]*a[i];db+=b[i]*b[i];}return n/(Math.sqrt(da*db)||1);}
export async function semanticRank(query,candidates,{threshold=.30,max=80}={}){const encode=await encoder();const q=await embedding(encode,query);const result=[];for(const c of candidates.slice(0,max)){const v=await embedding(encode,c.text);const score=cosine(q,v);if(score>=threshold)result.push({...c,score});}return result.sort((a,b)=>b.score-a.score);}
