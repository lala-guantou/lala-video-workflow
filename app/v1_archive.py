"""Write task artifacts to the fixed Feishu library."""
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import center


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def media_tool(name):
    local = Path.home() / ".local" / "bin" / name
    return str(local) if local.is_file() else name


def duration(path):
    result = subprocess.run(
        [media_tool("ffprobe"), "-v", "error", "-show_entries", "format=duration",
         "-of", "json", str(path)], check=True, capture_output=True, timeout=30,
    )
    return round(float(json.loads(result.stdout)["format"]["duration"]), 2)


def job_key(job):
    if job["msg"].startswith("sample-"):
        raise ValueError("样例禁止入库")
    return job["id"]


def result(table, key, record):
    return {"record": record, "url": center.url(table, key)}


def sync_reference(job, source, report):
    key = job_key(job)
    ideas = report["ideas"]
    if len(ideas) != 3 or any(not isinstance(x, str) or not x.strip() for x in ideas):
        raise ValueError("需要三个创意方向")
    fields = {
        "任务号": key, "进度": "待选择", "视频标题": report["title"],
        "抖音链接": {"link": job["url"], "text": "打开原视频"},
        "原片指纹": digest(source), "时长秒": duration(source),
        "叙事结构": report["analysis"],
    }
    for field in "开头钩子 叙事结构 镜头语言 情绪曲线 卖点呈现 转化逻辑 待核实".split():
        if field in report.get("analysis_fields", {}):
            fields[field] = report["analysis_fields"][field]
    with TemporaryDirectory(dir=Path(source).parent) as folder:
        cover = Path(folder) / "首帧.jpg"
        subprocess.run(
            [media_tool("ffmpeg"), "-loglevel", "error", "-i", str(source),
             "-frames:v", "1", "-q:v", "3", str(cover)], check=True, timeout=60,
        )
        files = {"原片": source, "封面": cover}
        reference = center.save(center.REF, key, fields, files)
        center.verify_bytes(center.REF, key, files)
    saved = {}
    for tag, idea in zip("ABC", ideas):
        saved[tag] = center.save(center.IDEA, key + tag, {
            "创意标题": idea.splitlines()[0][:80], "方向": tag, "选择结果": "备选",
            "创意大纲": idea, "任务号": key, "参考原片": [reference],
        })
    return {**result(center.REF, key, reference), "ideas": saved}


def sync_stage(job, stage):
    key = job_key(job)
    center.stage(key, stage)
    if center.read(center.REF, center.record(center.REF, key)).get("进度") != stage:
        raise ValueError("参考库进度回读不符")


def archive(job, video, cover, report):
    key = job_key(job)
    choice = report["choice"]
    if choice not in ("A", "B", "C"):
        raise ValueError("创意方向无效")
    version = report["version"]
    attempt = report.get("attempt", 0)
    local_hash = digest(video)
    if report["sha256"] != local_hash:
        raise ValueError("成片和验收指纹不符")
    ref = center.record(center.REF, key)
    idea_key = key + choice
    idea = center.record(center.IDEA, idea_key)
    idea_fields = center.read(center.IDEA, idea)
    files = {"视频": video, "封面": cover}
    film_key = f"{version}-{attempt}"
    saved = center.save(center.FILM, film_key, {
        "片名": report["title"], "任务号": key, "版本号": version,
        "参考原片": [ref], "采用创意": [idea], "用途": "正式待审",
        "质检结果": "通过", "返修轮次": attempt, "时长秒": duration(video),
        "问题与建议": report["review"], "制作费用": report["cost"],
        "实际脚本": report["script"], "文件指纹": local_hash,
    }, files)
    center.verify_bytes(center.FILM, film_key, files)
    center.save(center.IDEA, idea_key, {
        "任务号": key, "创意标题": idea_fields["创意标题"], "方向": choice,
        "选择结果": "已选", "创意大纲": idea_fields["创意大纲"],
        "参考原片": [ref], "分镜脚本": report["script"], "版本号": version,
    })
    final = center.FINAL
    release_key = key + "-" + local_hash
    attachments = {"成片":video, "封面":cover}
    verified = "终审通过 · 未发布"
    fields = {"任务":report["title"], "方向":choice, "分镜脚本":report["script"],
              "关联原片":[ref], "费用":report["cost"], "质检":report["review"],
              "参考来源":job["url"], "状态":"附件核验中 · 禁止投放"}
    rid = center.save(final, release_key, fields, attachments)
    center.verify_bytes(final, release_key, attachments)
    center.api("PUT", f"/tables/{final}/records/{rid}", {"fields":{"状态":verified}})
    if center.read(final,rid).get("状态")!=verified:
        raise ValueError("未能核实终审状态")
    center.api("PUT", f"/tables/{center.FILM}/records/{saved}", {"fields":{"用途":"终审通过"}})
    sync_stage(job, "已交付")
    return result(final,release_key,rid)


def preview(job, video, report):
    """Keep the preview in the internal review view of the fixed library."""
    key = job_key(job)
    choice = report["choice"]
    if choice not in ("A", "B", "C"):
        raise ValueError("创意方向无效")
    version = report["version"]
    attempt = report.get("attempt", 0)
    local_hash = digest(video)
    if report["sha256"] != local_hash:
        raise ValueError("预览指纹不符")
    record_key = f"{version}-{attempt}-preview"
    files = {"视频": video}
    fields = {
        "片名": report["title"], "任务号": key, "版本号": version,
        "参考原片": [center.record(center.REF, key)],
        "采用创意": [center.record(center.IDEA, key + choice)],
        "用途": "内部检查", "返修轮次": attempt, "时长秒": duration(video),
        "文件指纹": local_hash,
    }
    for field, name in (("问题与建议", "review"), ("制作费用", "cost"), ("实际脚本", "script")):
        if report.get(name):
            fields[field] = report[name]
    saved = center.save(center.FILM, record_key, fields, files)
    center.verify_bytes(center.FILM, record_key, files)
    sync_stage(job, "制作中")
    return result(center.FILM, record_key, saved)
