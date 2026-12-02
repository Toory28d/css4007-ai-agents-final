import fs from 'node:fs';import path from 'node:path';
const read=(f)=>JSON.parse(fs.readFileSync(f,'utf8'));
export function createStore(root){fs.mkdirSync(root,{recursive:true});const base=path.resolve('data');for(const n of ['customers','kb','teams','tickets','outbox']){const f=path.join(root,n+'.json');if(!fs.existsSync(f))fs.copyFileSync(path.join(base,n+'.json'),f);}const file=n=>path.join(root,n+'.json');return {read:n=>read(file(n)),write:(n,data)=>{const temp=file(n)+'.tmp';fs.writeFileSync(temp,JSON.stringify(data,null,2));fs.renameSync(temp,file(n));},root};}
