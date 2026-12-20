#!/usr/bin/env node
import { execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { copyFile, mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = fileURLToPath(new URL('.', import.meta.url));
const require = createRequire(import.meta.url);
const [share, out] = process.argv.slice(2);
if (!share || !out) throw new Error('用法：node douyin.mjs "<抖音分享口令>" "<新输出目录>"');
const normalized = share.replaceAll('\\:', ':').replaceAll('\\/', '/');
const url = normalized.match(/https?:\/\/[^\s<>"，。！）]+/g)?.map(value => {
  try { return new URL(value); } catch { return null; }
}).find(value => value && /(^|\.)(douyin\.com|iesdouyin\.com)$/.test(value.hostname));
if (!url) throw new Error('分享口令没有抖音链接');

let id = url.pathname.match(/\/video\/(\d{15,20})(?:\/|$)/)?.[1];
if (!id && url.hostname === 'v.douyin.com') {
  const resolved = new URL(execFileSync('curl', ['-fsSL', '--proto', '=https', '--proto-redir', '=https',
    '--max-time', '25', '--output', process.platform === 'win32' ? 'NUL' : '/dev/null', '--write-out', '%{url_effective}', url.href], { encoding: 'utf8' }));
  if (/(^|\.)(douyin\.com|iesdouyin\.com)$/.test(resolved.hostname)) {
    id = resolved.pathname.match(/\/video\/(\d{15,20})(?:\/|$)/)?.[1];
  }
}
if (!id) throw new Error('该链接没有解析为单条抖音视频');
const source = 'https://www.douyin.com/video/' + id;
const { chromium } = require('../vendor/playwright-core');
const browser = await chromium.launch({ channel: 'chrome', headless: true });
let item;
try {
  const page = await browser.newPage();
  const media = page.waitForResponse(async response => {
    const endpoint = new URL(response.url());
    if (endpoint.hostname !== 'www.douyin.com' || !endpoint.pathname.includes('/aweme/detail')) return false;
    const payload = await response.json().catch(() => null);
    const detail = payload?.aweme_detail;
    if (detail?.aweme_id !== id || !detail.video?.play_addr?.url_list?.length) return false;
    item = detail;
    return true;
  }, { timeout: 35000 });
  await Promise.all([media, page.goto(source, { waitUntil: 'domcontentloaded', timeout: 30000 })]);
} catch (error) {
  throw new Error('抖音访客页面未返回这条视频的播放信息。', { cause: error });
} finally {
  await browser.close();
}

const work = await mkdtemp(join(tmpdir(), 'douyin-transcript-'));
try {
  const title = item.desc?.split(/[\n#]/, 1)[0].trim() || '抖音视频 ' + id;
  const name = title.replace(/[/\\:\x00-\x1f]/g, '_').slice(0, 60);
  const video = join(work, 'video.mp4');
  const playback = item.video.play_addr.url_list.find(value => {
    const url = new URL(value);
    return url.protocol === 'https:' && /(^|\.)(douyinvod\.com|douyin\.com|bytecdn\.cn|amemv\.com)$/.test(url.hostname);
  });
  if (!playback) throw new Error('访客页面没有返回受支持的抖音播放地址');
  execFileSync('curl', ['-fsSL', '--proto', '=https', '--proto-redir', '=https',
    '--max-time', '180', '--referer', source, '-o', video, playback], { stdio: 'inherit' });
  const streams = JSON.parse(execFileSync('ffprobe', ['-v', 'error', '-show_streams', '-of', 'json', video], { encoding: 'utf8' })).streams;
  if (!streams.some(stream => stream.codec_type === 'video')) {
    throw new Error('播放文件缺少视频轨');
  }

  const folder = resolve(out);
  await mkdir(folder);
  const original = join(folder, name + '.mp4');
  await copyFile(video, original);
  await writeFile(join(folder, 'douyin-source.json'), JSON.stringify({ url: source, id, title, author: item.author?.nickname, video: original }, null, 2));
  if(!streams.some(stream=>stream.codec_type==='audio')){
    console.log('本片无音轨，已保存原片。无需语音转写，请按画面拆解。');
    process.exitCode=0;
  } else {
  execFileSync(process.execPath, [join(here, 'transcribe.mjs'), original, '--lang', 'zh', '--out', folder], { stdio: 'inherit' });
  }
  await mkdir(join(folder,'transcript'),{recursive:true});
  if (process.platform !== 'darwin') {
    throw new Error('已保存原片。Apple Vision 仅在 macOS 可用，请由具备视觉能力的 Agent 直接对照原片校对，未做 OCR。');
  }
  const frames = join(work, 'frames');
  await mkdir(frames);
  execFileSync('ffmpeg', ['-loglevel', 'error', '-i', original, '-vf', 'fps=2,scale=960:960:force_original_aspect_ratio=decrease',
    '-q:v', '3', join(frames, '%07d.jpg')], { stdio: 'inherit' });
  const ocr = execFileSync('swift', [join(here, 'subtitle-ocr.swift'), frames], { maxBuffer: 32 * 1024 * 1024 });
  await writeFile(join(folder, 'transcript', 'frame-text.jsonl'), ocr);
  console.log('转写和画面文字已生成。按 Skill 的核对步骤生成校对稿。');
} finally {
  await rm(work, { recursive: true, force: true });
}
