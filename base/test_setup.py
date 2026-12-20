"""Offline Feishu schema tests. Never open a live connection."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('workflow_base', Path(__file__).with_name('setup.py'))
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class Fake:
    def __init__(self):
        self.tables = []
        self.fields = {}
        self.rules = {}
        self.writes = 0

    def __call__(self, method, path, data=None, params=None):
        if method == 'POST':
            self.writes += 1
            if path.endswith('/tables'):
                t = data['table']
                tid = str(len(self.tables))
                self.tables.append(dict(name=t['name'],table_id=tid))
                self.fields[tid] = t['fields']
                return {'table_id':tid}
            if path.endswith('/fields'):
                self.fields[path.split('/')[-2]].append(data)
                return {}
            if path.endswith('/records'):
                rid = str(len(self.rules))
                self.rules[rid] = data
                return {'record':{'record_id':rid}}
        if method == 'GET':
            if path.endswith('/tables'):
                return {'items':self.tables}
            if path.endswith('/fields'):
                return {'items':self.fields[path.split('/')[-2]]}
            if path.endswith('/records'):
                return {'items':list(self.rules.values())}
            if '/records/' in path:
                return {'record':self.rules[path.split('/')[-1]]}
        raise AssertionError(method)


class Offline(unittest.TestCase):
    key='exampleBase123'

    def setUp(self):
        self.fake = Fake()
        p = patch.object(s,'api',self.fake)
        p.start()
        self.addCleanup(p.stop)

    def test_bind(self):
        with self.assertRaises(ValueError):s.provision(self.key)
        self.assertEqual(0,self.fake.writes)
        c = s.provision(self.key,True)
        self.assertEqual(4,len(self.fake.tables))
        n = self.fake.writes
        self.assertEqual(c,s.provision(self.key,True))
        self.assertEqual(n,self.fake.writes)

    def test_integrity(self):
        c = s.provision(self.key,True)
        fields = self.fake.fields[c['IDEA']]
        fields[-1]['property']['table_id']='wrong'
        with self.assertRaises(ValueError):s.provision(self.key)

    def test_only_workflow_tables(self):
        self.assertEqual(set(s.provision(self.key,True)), {'BASE','REF','IDEA','FILM','FINAL'})
        self.assertFalse(self.fake.rules)


if __name__=='__main__':unittest.main()
