"""核对当前节点两次独立读价记录。只读本案文件，不提交剪映。"""
import json


def budget(q):
    estimate, limit = q.get('estimated_points'), q.get('max_points')
    if type(estimate) is not int or type(limit) is not int or not 0 <= estimate <= limit:
        raise ValueError('缺少剪映预计积分、上限无效或报价超限，暂停提交')


def verify(project, q, path, previous, file, digest):
    budget(q)
    if not isinstance(path, str) or not path.strip():
        raise ValueError('请先在剪映核对当前节点的预计积分，未报价不能提交')
    record = file(project, path)
    data = json.loads(record.read_text())
    if previous:
        for name, stamp in previous.items():
            if digest(file(project, name)) != stamp:
                raise ValueError('发卡时的报价证据已变化')
    if not isinstance(data, dict) or not isinstance(data.get('source'), str):
        raise ValueError('缺少剪映报价的原始截图或回执')
    source = file(project, data['source'])
    if source == record or source.suffix.lower() not in {'.png','.jpg','.jpeg','.webp','.json'}:
        raise ValueError('需另存本次报价截图或原始回执')
    if source.suffix.lower() == '.json':
        raw = json.loads(source.read_text())
        if not isinstance(raw,dict) or not raw:
            raise ValueError('报价回执为空')
    for key in ('kind', 'unit', 'model', 'spec', 'count', 'video_reference', 'estimated_points'):
        if type(data.get(key)) is not type(q[key]) or data[key] != q[key]:
            raise ValueError('剪映报价或参数不符，停止并重新确认')
    if q['kind'] == '视频' and data.get('seconds') != q['seconds']:
        raise ValueError('报价时长不符')
    if data.get('limit_enforceable') is not True:
        raise ValueError('未核实积分上限可以执行，暂停提交')
    result = {str(f.relative_to(project)):digest(f) for f in (record,source)}
    if previous and set(previous).intersection(result):
        raise ValueError('提交前请独立回读，保留原报价记录和来源')
    return result
