import fs from 'node:fs';
import path from 'node:path';
import { parseArgs } from 'node:util';
import { detectVideoInput } from './lib/media/transcript.mjs';
import { fetchVideo } from './lib/media/source.mjs';

const { values: opt, positionals } = parseArgs({
  allowPositionals: true,
  options: {
    out: { type: 'string' },
    lang: { type: 'string', default: 'auto' },
    terms: { type: 'string' },
    prompt: { type: 'string' },
    'cookies-from-browser': { type: 'string' },
    'keep-video': { type: 'boolean', default: false },
    force: { type: 'boolean', default: false },
    title: { type: 'string' },
    author: { type: 'string' },
    kind: { type: 'string' },
    help: { type: 'boolean', short: 'h' },
  },
});

const CLI = 'transcribe.mjs';
if (opt.help || !positionals[0]) {
  console.error([
    '',
    '视频（转成逐字稿文章）：抖音、YouTube、B 站链接，本地视频 / 音频，.srt / .vtt 字幕',
    '  --lang auto|zh|en              语音识别语言（抖音、B 站默认 zh）',
    '  --terms 词表.txt               识别后替换：每行 错词=>正词',
    '  --prompt "人名 术语"           提示 Whisper 的专有名词',
    '  --cookies-from-browser chrome  复用本机浏览器登录态（只在用户同意时用）',
    '  --keep-video                   保留下载的 MP4（截图用）',
    '  --force                        重新下载、重新识别',
    '  --title "标题" --author "作者"  覆盖标题和作者（本地视频只能从文件名取标题时用）',
  ].join('\n'));
  process.exit(opt.help ? 0 : 2);
}

const input = positionals[0];
const log = (...a) => console.error('[fetch]', ...a);

const yamlStr = (v) => JSON.stringify(String(v ?? ''));

try {
  let result, outDir;
  const video = detectVideoInput(input, { isFile: fs.existsSync(input) });
  if (!video) throw new Error('需要支持的音视频、字幕文件或视频链接');
  if (video.kind === 'douyin') throw new Error('抖音请使用 douyin.mjs 访客模式');
  if (video) {
    if (opt.terms && !fs.existsSync(opt.terms)) throw new Error(`词表文件不存在：${opt.terms}`);
    const r = await fetchVideo(video, { out: opt.out, lang: opt.lang, terms: opt.terms, prompt: opt.prompt, cookies: opt['cookies-from-browser'], keepVideo: opt['keep-video'], force: opt.force, log });
    result = { meta: r.meta, body: r.body };
    outDir = r.outDir;
  }
  const { meta, body } = result;
  if (opt.title) meta.title = opt.title;
  if (opt.author) meta.author = opt.author;
  meta.fetched_at = new Date().toISOString();
  meta.chars = body.replace(/\s/g, '').length;
  meta.words = (body.match(/[A-Za-z0-9’'-]+/g) || []).length;
  meta.cjk = (body.match(/[一-鿿]/g) || []).length;
  fs.mkdirSync(outDir, { recursive: true });
  const fmKeys = ['title', 'author', 'handle', 'platform', 'date', 'url', 'cover', 'duration', 'transcript', 'fetcher'];
  const fmVal = (k) => (k === 'duration' ? `${Math.floor(meta.duration / 60)}:${String(meta.duration % 60).padStart(2, '0')}` : meta[k]);
  const fm = fmKeys.filter((k) => meta[k]).map((k) => `${k}: ${yamlStr(fmVal(k))}`).join('\n');
  const md = `---\n${fm}\n---\n\n${meta.title ? `# ${meta.title}\n\n` : ''}${body.trim()}\n`;
  fs.writeFileSync(path.join(outDir, 'article.md'), md);
  fs.writeFileSync(path.join(outDir, 'meta.json'), JSON.stringify(meta, null, 2));
  console.log(JSON.stringify({
    ok: true,
    out: outDir,
    article: path.join(outDir, 'article.md'),
    title: meta.title,
    author: meta.author,
    platform: meta.platform,
    date: meta.date,
    fetcher: meta.fetcher,
    ...(meta.transcript ? { transcript: meta.transcript, segments: meta.segments, timeline: path.join(outDir, 'transcript', 'segments.md') } : {}),
    words: meta.words,
    cjk_chars: meta.cjk,

  }, null, 2));
} catch (e) {
  console.error('[fetch] 失败：' + e.message);
  process.exit(1);
}