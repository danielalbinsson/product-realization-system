#!/usr/bin/env python3
"""Dependency authority/transaction tests with isolated npm fixture operations."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from delivery.dependency_updates import DependencyUpdates,assert_dependency_consistent,graph,requests_valid,PATHS
from delivery.work import Coordinator,WorkError,atomic_json,digest,source_fingerprint

REQUEST={'name':'uplot','version':'1.6.32','kind':'runtime','reason':'Render a chart'}


def inventory(root):
    return [{'path':str(p.relative_to(root/'node_modules')),'type':'file','bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'mode':0o444} for p in sorted((root/'node_modules').rglob('*')) if p.is_file()]


class DependenciesTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.base=Path(self.temp.name).resolve();self.target=self.base/'project';self.target.mkdir()
        subprocess.run(['git','init','-q',str(self.target)],check=True)
        (self.target/'.gitignore').write_text('node_modules/\n.local/\n')
        (self.target/'README.md').write_text('Preserve unrelated source\n')
        self.package={'name':'fixture','version':'1.0.0','scripts':{'postinstall':'touch MUST_NOT_RUN'},'dependencies':{'existing':'1.0.0'}}
        self.lock={'name':'fixture','version':'1.0.0','lockfileVersion':3,'packages':{'':{'name':'fixture','version':'1.0.0','dependencies':{'existing':'1.0.0'}},'node_modules/existing':{'version':'1.0.0','resolved':'https://registry.npmjs.org/existing/-/existing-1.0.0.tgz','integrity':'sha512-fixture'}}}
        (self.target/'package.json').write_text(json.dumps(self.package));(self.target/'package-lock.json').write_text(json.dumps(self.lock))
        module=self.target/'node_modules/existing';module.mkdir(parents=True);(module/'index.js').write_text('original dependency bytes')
        self.metadata=self.target/'.git/delivery-starter';self.metadata.mkdir(parents=True)
        (self.metadata/'recipe.py').write_text('trusted fixture recipe')
        self.manifest={'starter_id':'react-ts-v1','recipe_hash':hashlib.sha256(b'trusted fixture recipe').hexdigest(),'dependency_hashes':{name:hashlib.sha256((self.target/name).read_bytes()).hexdigest() for name in ('package.json','package-lock.json')}}
        (self.metadata/'manifest.json').write_text(json.dumps(self.manifest));(self.metadata/'dependencies.json').write_text(json.dumps(inventory(self.target)))
        self.work=Coordinator(self.target,'feature-fixture');self.work.directory.mkdir(parents=True)
        definition={'request':'Chart fixture','checks':[[sys.executable,'-c','pass']],'fix_limit':1,'max_invocations':5,'timeout_seconds':900}
        proposal={'summary':'Fixture scope','scope':'Render chart','brief':'Fixture','implementation_plan':'Use declared chart dependency','acceptance_criteria':['Chart works'],'execution_prerequisites':[],'dependency_changes':[REQUEST.copy()]}
        state={'schema_version':1,'target':str(self.target),'run_id':self.work.run_id,'definition':definition,'definition_digest':digest(definition),'expected_fingerprint':source_fingerprint(self.target),'phase':'engineer','status':'ready','inflight':None,'proposal':proposal,'approval':{'actor':'fixture-only','proposal_digest':digest(proposal),'definition_digest':digest(definition)},'attempts':[],'events':[],'reports':{},'fix_rounds':0}
        state['approval']['scope_hash']=self.work.scope_digest(state);atomic_json(self.work.state_path,state)
        self.runtime={'starter_id':'react-ts-v1','kind':'web','git_dir':str(self.target/'.git'),'tools':{'node':{'sha256':'a'},'npm':{'sha256':'b'}},'files':{'recipe.py':b'trusted fixture recipe'.hex(),'manifest.json':(self.metadata/'manifest.json').read_bytes().hex(),'dependencies.json':(self.metadata/'dependencies.json').read_bytes().hex()}}
        self.patch=mock.patch('delivery.dependency_updates.runtime_snapshot',return_value=self.runtime);self.patch.start();self.addCleanup(self.patch.stop)
        self.service=DependencyUpdates(self.work);self.operations=[]
        self.helper=mock.patch.object(self.service,'_helper',side_effect=self.fake);self.helper.start();self.addCleanup(self.helper.stop)

    def fake(self,operation,target,runtime,metadata=None):
        target=Path(target);self.operations.append(operation)
        if operation=='verify':
            expected=json.loads((Path(metadata)/'dependencies.json').read_text())
            if inventory(target)!=expected:raise WorkError('Fixture dependency byte drift')
            return {}
        if operation=='resolve':
            package=json.loads((target/'package.json').read_text());lock=json.loads((target/'package-lock.json').read_text())
            for key in ('dependencies','devDependencies'):
                if key in package:lock['packages'][''][key]=package[key].copy()
                for name,version in package.get(key,{}).items():
                    if 'node_modules/'+name not in lock['packages']:lock['packages']['node_modules/'+name]={'version':version,'resolved':'https://registry.npmjs.org/'+name+'/-/'+name+'-'+version+'.tgz','integrity':'sha512-fixture'}
            (target/'package-lock.json').write_text(json.dumps(lock));return {}
        if operation=='install':
            package=json.loads((target/'package.json').read_text())
            for name in [*package.get('dependencies',{}),*package.get('devDependencies',{})]:
                path=target/'node_modules'/name;path.mkdir(parents=True);(path/'index.js').write_text('original dependency bytes' if name=='existing' else 'new dependency bytes')
            return {}
        if operation=='inventory':return {'inventory':inventory(target)}
        raise AssertionError(operation)

    def prepare(self):
        with self.work.locked():return self.service.prepare([REQUEST.copy()])

    def approved(self):
        review=self.prepare()
        with self.work.locked():self.service.approve(review['review_hash'],'fixture-only')
        return review['review_hash']

    def test_exact_review_preserves_source_custom_scripts_and_index(self):
        before=source_fingerprint(self.target);review=self.prepare()
        self.assertEqual(source_fingerprint(self.target),before);self.assertEqual(review['review']['requests'],[REQUEST]);self.assertEqual(self.operations,['verify','resolve'])
        self.assertEqual(json.loads((self.target/'package.json').read_text())['scripts'],self.package['scripts'])
        self.assertFalse((self.target/'MUST_NOT_RUN').exists())
        with self.assertRaises(WorkError):self.service.approve('stale','fixture')
        with self.assertRaises(WorkError):self.service.apply(review['review_hash'])

    def test_apply_receipt_and_global_marker_are_exact_and_idempotent(self):
        review_hash=self.approved();before=source_fingerprint(self.target)
        with self.work.locked():receipt=self.service.apply(review_hash)
        self.assertEqual(receipt['source_before'],before);self.assertNotEqual(receipt['source_after'],before);self.assertEqual(source_fingerprint(self.target),receipt['source_after'])
        assert_dependency_consistent(self.target)
        calls=self.operations.count('install')
        with self.work.locked():again=self.service.apply(review_hash)
        self.assertEqual(again,receipt);self.assertEqual(self.operations.count('install'),calls)
        self.assertEqual(json.loads((self.target/'package.json').read_text())['scripts'],self.package['scripts'])
        self.assertFalse((self.target/'MUST_NOT_RUN').exists());self.assertEqual((self.target/'README.md').read_text(),'Preserve unrelated source\n')
        self.assertFalse((self.target/'.git/index').exists())

    def test_resolution_cannot_mutate_existing_graph_or_undeclared_names(self):
        with self.assertRaises(WorkError):self.service.prepare([dict(REQUEST,name='unrelated')])
        original=self.fake
        def changed(operation,target,*args):
            result=original(operation,target,*args)
            if operation=='resolve':
                p=Path(target)/'package-lock.json';v=json.loads(p.read_text());v['packages']['node_modules/existing']['version']='9.0.0';p.write_text(json.dumps(v))
            return result
        self.service._helper.side_effect=changed
        with self.assertRaises(WorkError):self.prepare()
        self.assertEqual(json.loads((self.target/'package-lock.json').read_text()),self.lock)
        for item in (dict(REQUEST,version='latest'),dict(REQUEST,name='https://evil.example/x'),dict(REQUEST,version='^1.0.0')):
            with self.assertRaises(WorkError):requests_valid([item])

    def test_failed_install_keeps_every_original_byte(self):
        review_hash=self.approved();before=source_fingerprint(self.target);old=(self.metadata/'dependencies.json').read_bytes();original=self.fake
        def failed(operation,*args):
            if operation=='install':raise WorkError('Fixture npm install failure')
            return original(operation,*args)
        self.service._helper.side_effect=failed
        with self.assertRaises(WorkError):
            with self.work.locked():self.service.apply(review_hash)
        self.assertEqual(source_fingerprint(self.target),before);self.assertEqual((self.metadata/'dependencies.json').read_bytes(),old);self.assertEqual(self.service.status()['transaction']['status'],'rolled_back')

    def test_partial_promotion_rolls_back_and_unknown_user_edits_are_preserved(self):
        review_hash=self.approved();before=source_fingerprint(self.target);original=self.service._save;failed=False
        def fault(path,value):
            nonlocal failed
            original(path,value)
            if path==self.service.intent_path and value.get('progress')==['backup:package','install:package'] and not failed:
                failed=True;(self.target/'package.json').write_text('USER CHANGED DURING PROMOTION');raise RuntimeError('Fixture cut')
        with mock.patch.object(self.service,'_save',side_effect=fault),self.assertRaises(WorkError):
            with self.work.locked():self.service.apply(review_hash)
        self.assertEqual((self.target/'package.json').read_text(),'USER CHANGED DURING PROMOTION')
        with self.assertRaises(WorkError):assert_dependency_consistent(self.target)
        value=self.service._review(review_hash);(self.target/'package.json').write_bytes(__import__('base64').b64decode(value['binding']['after']['package']))
        with self.work.locked():self.service.recover(review_hash,'fixture-inspection')
        self.assertEqual(source_fingerprint(self.target),before);assert_dependency_consistent(self.target)

    def test_interrupted_promotion_is_recoverable_without_automatic_replay(self):
        review_hash=self.approved();before=source_fingerprint(self.target);original=self.service._save
        def fault(path,value):
            original(path,value)
            if path==self.service.intent_path and value.get('progress')==['backup:package']:raise SystemExit('Simulated controller death')
        with mock.patch.object(self.service,'_save',side_effect=fault),self.assertRaises(SystemExit):
            with self.work.locked():self.service.apply(review_hash)
        with self.assertRaises(WorkError):assert_dependency_consistent(self.target)
        with self.work.locked():self.service.recover(review_hash,'fixture-inspection')
        self.assertEqual(source_fingerprint(self.target),before);assert_dependency_consistent(self.target)
        self.assertEqual(self.operations.count('install'),1)

    def test_durable_receipt_recovery_finishes_without_reinstall_or_rollback(self):
        review_hash=self.approved();original=self.service._save
        def fault(path,value):
            original(path,value)
            if path==self.service.receipt_path:raise SystemExit('Simulated lost apply response')
        with mock.patch.object(self.service,'_save',side_effect=fault),self.assertRaises(SystemExit):
            with self.work.locked():self.service.apply(review_hash)
        with self.assertRaises(WorkError):assert_dependency_consistent(self.target)
        with self.work.locked():receipt=self.service.recover(review_hash,'fixture-inspection')
        self.assertEqual(source_fingerprint(self.target),receipt['source_after'])
        self.assertEqual(self.operations.count('install'),1)
        self.assertEqual(self.service.status()['status'],'applied')
        assert_dependency_consistent(self.target)

    def test_source_index_and_runtime_drift_refuse_before_install(self):
        review=self.prepare();(self.target/'README.md').write_text('Manual change')
        with self.assertRaises(WorkError):self.service.approve(review['review_hash'],'fixture')
        self.assertNotIn('install',self.operations)


if __name__=='__main__':unittest.main()
