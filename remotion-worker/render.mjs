import {bundle} from '@remotion/bundler';
import {selectComposition,renderMedia} from '@remotion/renderer';
import {execFileSync} from 'node:child_process';
import {mkdtemp,copyFile,rm,stat,realpath} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';

const [input,output,title='Documentary']=process.argv.slice(2);
if(process.env.CREATOR_CLOUD==='1'||process.env.CREATOR_REMOTION_FREE_LICENSE!=='1'){
  throw new Error('Local opt-in only. Confirm free-license eligibility before running.');
}
if(!input||!output||title.length>160)throw new Error('Usage: node render.mjs INPUT.mp4 NEW_OUTPUT.mp4 TITLE');
const source=await realpath(input);
const target=resolve(output);
if(!target.endsWith('.mp4')||!(await stat(source)).isFile()||(await stat(source)).size>250*1024*1024)throw new Error('Invalid input or output');
const probe=p=>JSON.parse(execFileSync('ffprobe',['-v','error','-show_streams','-show_format','-of','json',p],{encoding:'utf8',timeout:30000}));
const info=probe(source);
const video=info.streams.find(s=>s.codec_type==='video');
const audio=info.streams.find(s=>s.codec_type==='audio');
const seconds=Number(info.format.duration);
if(!video||!audio||!Number.isFinite(seconds)||seconds<1||seconds>120||![[1080,1920],[1920,1080],[720,1280],[1280,720]].some(([w,h])=>video.width===w&&video.height===h))throw new Error('Expected supported HD video with audio, 1–120 seconds');
const temp=await mkdtemp(join(tmpdir(),'creator-remotion-'));
let serveUrl;
try{
  await copyFile(source,join(temp,'source.mp4'));
  serveUrl=await bundle({entryPoint:join(dirname(fileURLToPath(import.meta.url)),'src/index.jsx'),publicDir:temp,enableCaching:false});
  const inputProps={title,width:video.width,height:video.height,frames:Math.max(1,Math.floor(seconds*30))};
  const composition=await selectComposition({serveUrl,id:'Documentary',inputProps});
  const rendered=join(temp,'rendered.mp4');
  await renderMedia({composition,serveUrl,inputProps,codec:'h264',audioCodec:'aac',outputLocation:rendered,concurrency:1,licenseKey:'free-license',logLevel:'warn'});
  const check=probe(rendered);
  if(!check.streams.some(s=>s.codec_name==='h264'&&s.width===video.width&&s.height===video.height)||!check.streams.some(s=>s.codec_name==='aac')||Math.abs(Number(check.format.duration)-seconds)>.25)throw new Error('Output validation failed: '+JSON.stringify({expected:{width:video.width,height:video.height,seconds},actual:{duration:check.format.duration,streams:check.streams.map(({codec_type,codec_name,width,height,duration})=>({codec_type,codec_name,width,height,duration}))}}));
  // Exclusive create: never overwrite a source or prior export.
  await copyFile(rendered,target,1);
  console.log('Verified local output:',target);
}finally{
  if(serveUrl&&serveUrl.startsWith(tmpdir())&&serveUrl!==tmpdir())await rm(serveUrl,{recursive:true,force:true});
  await rm(temp,{recursive:true,force:true});
}
