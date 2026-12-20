import {spawnSync} from 'node:child_process';
import {detectVoice} from './lib/video/voice.mjs';
import {createRequire} from 'node:module';
const {chromium}=createRequire(import.meta.url)('../vendor/playwright-core');
const has=(name,flag='--version')=>spawnSync(name,[flag],{timeout:10000}).status===0;
const checks={node22:Number(process.versions.node.split('.')[0])>=22,ffmpeg:has('ffmpeg','-version'),ffprobe:has('ffprobe','-version'),curl:has('curl'),'yt-dlp':has('yt-dlp'),playwright:chromium.name()==='chromium',swiftVision:process.platform==='darwin'&&has('swift')};
const result=detectVoice();
checks.whisper=!!result.whisper;
if(!checks.whisper) checks.asrReason=result.reason;
if(process.argv.includes('--browser')){
 try {const b=await chromium.launch({channel:'chrome',headless:true});await b.close();checks.chrome=true}
 catch(e){checks.chrome=false}
}
console.log(JSON.stringify({'video-input':checks},null,2));
