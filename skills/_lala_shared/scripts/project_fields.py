"""项目记录和离线表单共用的字段定义。"""
import json
from pathlib import Path

SCHEMA = Path(__file__).resolve().parents[1] / 'assets/项目执行表字段.json'


def _tables(pairs):
    tables = dict(pairs)
    if len(tables) != len(pairs):
        raise ValueError('项目执行表字段.json 中的表名重复')
    return tables


def load_fields():
    columns = json.loads(SCHEMA.read_text(encoding='utf-8'), object_pairs_hook=_tables)
    if not isinstance(columns, dict) or len(columns) != 13:
        raise ValueError('项目执行表字段.json 应定义 13 张表')
    for table, names in columns.items():
        if (not table.strip() or not isinstance(names, list) or not names
                or any(not isinstance(name, str) or not name.strip() for name in names)
                or len(set(names)) != len(names)):
            raise ValueError(f'项目执行表字段.json 中的「{table}」表名或字段无效、缺失或重复')
    return columns
