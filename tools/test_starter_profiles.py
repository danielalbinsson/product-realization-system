#!/usr/bin/env python3
"""Starter choice, approval and dependency-byte boundaries; no network installs."""
from __future__ import annotations
import copy
import contextlib
import io
import os
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.project_setup import FactoryStore
from delivery.project_starters import STARTERS, catalog, chosen, recommend
from delivery.work import WorkError

FIELDS={'name':'Starter fixture','slug':'starter-fixture','problem':'A local working tool','users':'QA fixture','feature':'Show a useful local result'}


def probe(ready=True, checked_at='first', version='26.13.0'):
    return {'starter_id':'react-ts-v1','checked_at':checked_at,'ready':ready,'message':'Fixture probe',
            'requirements':[{'id':'node','name':'Node.js','required':True,'minimum_version':'22.12.0',
                'status':'installed' if ready else 'missing','found_version':version if ready else None,
                'command':['/fixture/node'] if ready else None},
                {'id':'npm','name':'npm','required':True,'minimum_version':'10.0.0','status':'installed' if ready else 'missing',
                 'found_version':'11.20.0' if ready else None,'command':['/fixture/npm'] if ready else None}]}


class StarterChoiceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name).resolve();self.workspace=self.base/'projects';self.workspace.mkdir()
        self.store=FactoryStore(self.base/'control',self.workspace)

    def test_legacy_defaults_and_bytes_are_preserved(self):
        self.assertEqual(self.store.validate_fields(FIELDS),FIELDS)
        explicit=FIELDS|{'starter_id':'local-web-v1'}
        self.assertEqual(self.store._starter(FIELDS),self.store._starter(explicit))
        value=self.store.review(self.store.save(FIELDS)['id'])
        self.assertEqual(value['plan']['starter_id'],'local-web-v1')
        for key in ('requirements','toolchain','dependency_effects','dependency_hashes'):
            self.assertNotIn(key,value['plan'])
        self.assertNotIn('starter_id',value['fields'])
        self.assertEqual(value['chosen_starter']['selection'],'legacy')

    def test_transparent_recommendations_and_explicit_override(self):
        for text,expected in [('Rust terminal CLI','rust-cli-v1'),('Next.js full-stack','next-ts-v1'),('Server-rendered pages','next-ts-v1'),('Frontend application','react-ts-v1'),
                              ('JSON API endpoint','node-api-ts-v1'),('Interactive React dashboard','react-ts-v1'),
                              ('A small note pad','local-web-v1')]:
            fields=FIELDS|{'feature':text,'starter_id':''}
            self.assertEqual(chosen(fields)['id'],expected)
            self.assertEqual(recommend(fields)['method'],'rules')
            self.assertTrue(recommend(fields)['reason'])
        fields=FIELDS|{'feature':'React dashboard','starter_id':'rust-cli-v1'}
        self.assertEqual(chosen(fields)['id'],'rust-cli-v1')
        self.assertEqual(chosen(fields)['selection'],'explicit')
        with self.assertRaises(WorkError):self.store.save(FIELDS|{'starter_id':'shell-command'})

    def test_catalog_manifests_locks_and_dependency_effects(self):
        self.assertEqual(len(catalog()),5)
        self.assertEqual(self.store.configuration()['starter']['id'],'local-web-v1')
        for item in catalog():
            self.assertIn('prerequisites',item)
            meta,files,recipe=self.store._starter(FIELDS|{'starter_id':item['id']})
            self.assertTrue(recipe)
            self.assertEqual(set(files),set(meta['files']))
            if item['runtime']=='node':
                package=json.loads(files['package.json']);lock=json.loads(files['package-lock.json'])
                self.assertEqual(lock['lockfileVersion'],3)
                for name,version in (package.get('dependencies',{})|package.get('devDependencies',{})).items():
                    self.assertRegex(version,r'^\d+\.\d+\.\d+$')
                    self.assertEqual(lock['packages']['node_modules/'+name]['version'],version)
                self.assertTrue(any('npm ci --ignore-scripts' in effect for effect in item['dependency_effects']))
            elif item['runtime']=='rust':
                self.assertIn(b'edition = "2024"',files['Cargo.toml'])
                self.assertIn(b'rust-version = "1.85"',files['Cargo.toml'])

    def test_missing_tools_reviewable_but_cannot_authorize_creation(self):
        with patch('delivery.project_prerequisites.check_prerequisites',return_value=probe(False)):
            value=self.store.review(self.store.save(FIELDS|{'starter_id':'react-ts-v1'})['id'])
            self.assertFalse(value['prerequisites']['ready'])
            self.assertTrue(value['plan']['dependency_effects'])
            with self.assertRaisesRegex(WorkError,'tools are missing'):
                self.store.approve(value['id'],value['setup_hash'],'fixture-only')
        self.assertFalse(Path(value['plan']['destination']).exists())

    def test_probe_timestamp_does_not_change_frozen_setup(self):
        with patch('delivery.project_prerequisites.check_prerequisites',return_value=probe()):
            value=self.store.review(self.store.save(FIELDS|{'starter_id':'react-ts-v1'})['id'])
        self.assertNotIn('checked_at',value['plan']['toolchain'])
        with patch('delivery.project_prerequisites.check_prerequisites',return_value=probe(checked_at='later')):
            self.store.approve(value['id'],value['setup_hash'],'fixture-only')

    def test_toolchain_change_refuses_stale_approval(self):
        with patch('delivery.project_prerequisites.check_prerequisites',return_value=probe()):
            value=self.store.review(self.store.save(FIELDS|{'starter_id':'react-ts-v1'})['id'])
        with patch('delivery.project_prerequisites.check_prerequisites',return_value=probe(version='27.0.0')):
            with self.assertRaisesRegex(WorkError,'setup changed'):
                self.store.approve(value['id'],value['setup_hash'],'fixture-only')
        self.assertFalse(Path(value['plan']['destination']).exists())

    def test_readonly_views_do_not_probe_and_choice_change_invalidates_probe(self):
        with patch('delivery.project_prerequisites.check_prerequisites',return_value=probe()) as check:
            value=self.store.save(FIELDS|{'starter_id':'react-ts-v1'})
            value=self.store.check_prerequisites(value['id'])
            self.assertEqual(check.call_count,1)
            self.store.get(value['id']);self.store.list();self.store.configuration()
            self.assertEqual(check.call_count,1)
            same=self.store.save(FIELDS|{'name':'Edited name','starter_id':'react-ts-v1'},value['id'])
            self.assertIsNotNone(same['prerequisites'])
            changed=self.store.save(FIELDS|{'starter_id':'rust-cli-v1'},value['id'])
            self.assertIsNone(changed['prerequisites'])


class DependencyByteBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.target=Path(self.temp.name).resolve()/'fixture';self.target.mkdir()
        meta=self.target/'.git/delivery-starter';meta.mkdir(parents=True)
        recipe=meta/'recipe.py';recipe.write_bytes((ROOT/'starters/react-ts/recipe.py').read_bytes())
        package=b'{"name":"fixture","version":"1.0.0"}\n';lock=b'{"lockfileVersion":3,"packages":{}}\n'
        (self.target/'package.json').write_bytes(package);(self.target/'package-lock.json').write_bytes(lock)
        (meta/'manifest.json').write_text(json.dumps({'dependency_hashes':{'package.json':hashlib.sha256(package).hexdigest(),'package-lock.json':hashlib.sha256(lock).hexdigest()}}))
        self.modules=self.target/'node_modules';(self.modules/'pkg').mkdir(parents=True)
        (self.modules/'pkg/index.js').write_text('export const value = 42;\n')
        (self.modules/'.bin').mkdir();(self.modules/'.bin/fixture').symlink_to('../pkg/index.js')
        spec=importlib.util.spec_from_file_location('fixture_recipe',recipe);self.recipe=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.recipe)
        (meta/'dependencies.json').write_text(json.dumps(self.recipe.inventory()))

    def test_verified_copy_preserves_only_reviewed_bytes_and_contained_symlinks(self):
        output=self.target.parent/'copy'
        self.recipe.copy_dependencies(str(output))
        self.assertEqual((output/'pkg/index.js').read_bytes(),(self.modules/'pkg/index.js').read_bytes())
        self.assertEqual((output/'.bin/fixture').readlink(),Path('../pkg/index.js'))
        self.assertEqual((output/'pkg/index.js').stat().st_mode & 0o222,0)
        original=self.recipe.ROOT;self.recipe.ROOT=output.parent/'copied-project';self.recipe.ROOT.mkdir()
        try:
            output.rename(self.recipe.ROOT/'node_modules')
            self.assertEqual(self.recipe.inventory(),json.loads((original/'.git/delivery-starter/dependencies.json').read_text()))
        finally:self.recipe.ROOT=original

    def smoke_fixture(self):
        program=self.target/'smoke-fixture.py'
        program.write_text("""import http.server,json,os
class Handler(http.server.BaseHTTPRequestHandler):
 def do_GET(self):
  body=json.dumps({'status':'ok','smoke_token':os.environ.get('DELIVERY_SMOKE_TOKEN')}).encode() if self.path=='/health' else b'fixture body'
  self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
print(json.dumps({'port':server.server_address[1]}),flush=True)
server.serve_forever()
""")
        self.recipe.__file__=str(program)
        return {'toolchain':{'path':os.environ.get('PATH','')}}

    def test_smoke_cleanup_needs_no_process_table_inspection(self):
        meta=self.smoke_fixture();output=io.StringIO()
        with patch.object(self.recipe.subprocess,'run',side_effect=PermissionError('Process tables forbidden')), contextlib.redirect_stdout(output):
            self.recipe.smoke(meta)
        self.assertIn('Observed starter health nonce, body and bounded cleanup.',output.getvalue())

    def test_denied_group_cleanup_does_not_claim_success(self):
        meta=self.smoke_fixture();output=io.StringIO()
        with patch.object(self.recipe.os,'killpg',side_effect=PermissionError('Group termination denied')), contextlib.redirect_stdout(output):
            with self.assertRaisesRegex(ValueError,'process-group termination was denied'):
                self.recipe.smoke(meta)
        self.assertNotIn('bounded cleanup',output.getvalue())

    def test_dependency_changes_and_extra_code_are_rejected(self):
        (self.modules/'pkg/extra.js').write_text('unexpected')
        with self.assertRaisesRegex(ValueError,'bytes changed'):self.recipe.verify_dependencies()
        (self.modules/'pkg/extra.js').unlink();(self.modules/'pkg/index.js').write_text('changed')
        with self.assertRaisesRegex(ValueError,'bytes changed'):self.recipe.verify_dependencies()

    def test_escaping_symlink_and_changed_package_script_are_rejected(self):
        (self.modules/'outside').symlink_to(self.target/'package.json')
        with self.assertRaisesRegex(ValueError,'symlink escapes'):self.recipe.inventory()
        (self.modules/'outside').unlink()
        (self.target/'package.json').write_text('{"scripts":{"build":"unexpected command"}}')
        with self.assertRaisesRegex(ValueError,'manifest/lock changed'):self.recipe.verify_dependencies()


if __name__=='__main__':unittest.main()
