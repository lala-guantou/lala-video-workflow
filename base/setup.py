"""Initialize a dedicated Feishu Base or validate one by name, type and links."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urlparse

ROOT = '/open-apis/bitable/v1/apps'
NAMES = dict(REF='01｜参考视频库', IDEA='02｜创意与分镜', FILM='03｜成片与返修记录',
             FINAL='终审通过成片库')
def schema(spec):
    fields = []
    for item in spec.split():
        name, _, typ = item.partition(':')
        field = dict(field_name=name, type=1)
        if typ.isdigit():
            field['type'] = int(typ)
        elif typ.startswith('@'):
            target, back = typ[1:].split(',')
            field.update(type=21, property=dict(table_id=target, back_field_name=back, multiple=True))
        elif typ:
            field.update(type=3, property=dict(options=[dict(name=v) for v in typ.split(',')]))
        fields.append(field)
    return fields


TABLES = {
    'REF': schema('视频标题 进度:待选择,已有分镜,制作中,已交付 封面:17 原片:17 抖音链接:15 时长秒:2 开头钩子 叙事结构 镜头语言 情绪曲线 卖点呈现 转化逻辑 待核实 任务号 原片指纹'),
    'IDEA': schema('创意标题 方向:A,B,C 选择结果:备选,已选 创意大纲 分镜脚本 版本号 任务号 参考原片:@REF,三版创意'),
    'FILM': schema('片名 封面:17 视频:17 用途:内部检查,正式待审,终审通过 质检结果:通过,未通过,待核对 返修轮次:2 时长秒:2 问题与建议 制作费用 任务号 版本号 文件指纹 实际脚本 采用创意:@IDEA,成片版本 参考原片:@REF,导出版本'),
    'FINAL': schema('任务 封面:17 成片:17 状态 方向 分镜脚本 质检 费用 参考来源 关联原片:@REF,正式成片')
}


def api(method, path, data=None, params=None):
    cmd = ['lark-cli', 'api', method, ROOT + path, '--as', 'user']
    for flag, value in (('--data', data), ('--params', params)):
        if value:
            cmd += [flag, json.dumps(value, ensure_ascii=False)]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    reply = json.loads(res.stdout or '{}')
    if res.returncode or reply.get('code', 0) or reply.get('ok') is False or not reply:
        code = reply.get('code') or (reply.get('error') or {}).get('code', '未知')
        raise ValueError(f'飞书请求失败（{method}，错误码 {code}），请核对登录、用户权限和表格编辑权。')
    return reply.get('data', reply)


def items(path):
    params = {'page_size': 100}
    while True:
        page = api('GET', path, params=params)
        yield from page.get('items') or []
        if not page.get('has_more'):
            return
        if not page.get('page_token') or page['page_token'] == params.get('page_token'):
            raise ValueError('分页异常，已停止')
        params['page_token'] = page['page_token']


def token(value):
    if value.startswith('https://'):
        u = urlparse(value)
        if not u.hostname or not u.hostname.endswith('.feishu.cn') or not re.fullmatch('/base/[a-zA-Z0-9]+/?', u.path):
            raise ValueError('请用飞书多维表格的 /base/ 直链')
        value = u.path.strip('/').split('/')[-1]
    if not re.fullmatch('[a-zA-Z0-9]{10,64}', value):
        raise ValueError('多维表格标识不正确')
    return value


def provision(base, initialize=False):
    path = '/' + token(base) + '/tables'
    tables = list(items(path))
    cfg = {'BASE': base}
    for key, name in NAMES.items():
        matches = [t['table_id'] for t in tables if t['name'] == name]
        if len(matches) > 1:
            raise ValueError('同名表不唯一：' + name)
        if not matches:
            if not initialize:
                raise ValueError('缺少表：' + name)
            table = dict(name=name, fields=[f for f in TABLES[key] if f['type'] != 21])
            matches.append(api('POST', path, {'table': table})['table_id'])
        cfg[key] = matches[0]
        fields_path = path + '/' + cfg[key] + '/fields'
        current = {f['field_name']: f for f in items(fields_path)}
        for field in TABLES[key]:
            col, typ = field['field_name'], field['type']
            label = name + ' / ' + col
            if typ == 21:
                prop = field['property']
                field = dict(field, property=dict(prop, table_id=cfg[prop['table_id']]))
            if col not in current:
                if not initialize:
                    raise ValueError('缺少字段：' + label)
                api('POST', fields_path, field)
                continue
            f = current[col]
            if f['type'] != typ:
                raise ValueError('字段类型不匹配：' + label)
            prop = f.get('property') or {}
            if typ == 21 and prop.get('table_id') != field['property']['table_id']:
                raise ValueError('关联目标不匹配：' + label)
            if typ == 3:
                missing = {o['name'] for o in field['property']['options']} - {o['name'] for o in prop.get('options', [])}
                if missing:
                    raise ValueError(label + ' 缺少选项：' + '、'.join(sorted(missing)))
    return provision(base) if initialize else cfg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    op = parser.add_mutually_exclusive_group(required=True)
    op.add_argument('--create', action='store_true')
    op.add_argument('--bind')
    parser.add_argument('--initialize', action='store_true', help='为已有 Base 补建缺表和缺列')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    out = args.output
    if args.initialize and not args.bind:
        parser.error('--initialize 仅与 --bind 一起使用')
    prior = json.loads(out.read_text()) if out.exists() else None
    if args.create:
        if out.exists():
            raise ValueError('已有配置，不能重复建库。')
        base = token(api('POST', '', {'name':'千川｜带货视频制作中心'})['app']['app_token'])
        print('已建库。如后续步骤中断，请用 --bind 以下链接 --initialize 继续：', flush=True)
        print('https://my.feishu.cn/base/'+base, flush=True)
    else:
        base = token(args.bind)
    if prior is not None and prior.get('BASE') != base:
        raise ValueError('已有配置绑定其他库，请独立部署。')
    cfg = provision(base, args.initialize or args.create)
    if prior is not None and prior != cfg:
        raise ValueError('已有数据表标识变化，禁止覆盖配置。')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=out.parent, delete=False) as f:
        json.dump(cfg,f,indent=2)
    os.replace(f.name,out)
    print('已回读并绑定四张表。商品资料和 Skill 保留在本机。')


if __name__ == '__main__':
    try:
        main()
    except (OSError, KeyError, ValueError, subprocess.TimeoutExpired) as e:
        raise SystemExit(str(e)) from None
