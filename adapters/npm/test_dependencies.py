"""Finite npm worker contracts using a transparent CLI fixture, not registry/sandbox proof."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

CORE=Path(__file__).resolve().parents[2]


class NpmWorkerTests(unittest.TestCase):
    def test_fixed_registry_policy_and_clean_package_environment(self):
        with tempfile.TemporaryDirectory() as name:
            base=Path(name).resolve();stage=base/'stage';stage.mkdir();(stage/'.git').mkdir();result=base/'result.json'
            fake=base/'npm-fixture';fake.write_text('#!'+sys.executable+'\nimport json,os,sys\nprint(json.dumps({"args":sys.argv[1:],"secret_absent":not any(k in os.environ for k in ("OPENAI_API_KEY","NPM_TOKEN","NODE_OPTIONS","PYTHONPATH")),"home":os.environ["HOME"],"ignore":os.environ["NPM_CONFIG_IGNORE_SCRIPTS"]}))\n');fake.chmod(0o700)
            execute=base/'exec-fixture.py';execute.write_text('import subprocess,sys\np=sys.argv[1];assert \'domains={"registry.npmjs.org"="allow"}\' in p;assert "allow_local_binding=false" in p;assert "allow_upstream_proxy=false" in p\nr=subprocess.run(sys.argv[sys.argv.index("--")+1:]);raise SystemExit(r.returncode)\n')
            wrapper=base/'worker-fixture.py';wrapper.write_text('import runpy,sys\nfrom pathlib import Path\nsys.path.insert(0,'+repr(str(CORE))+')\nfrom adapters.codex.executor import CodexExecutor\ndef fixture(self,argv,target,marker,**kw):\n marker.touch();return [sys.executable,'+repr(str(execute))+',"permissions.delivery-checks={}","--",*argv]\nCodexExecutor.check_command=fixture\nrunpy.run_path('+repr(str(CORE/'adapters/npm/dependencies.py'))+',run_name="__main__")\n')
            recipe=CORE/'starters/react-ts/recipe.py';spec=base/'spec.json';spec.write_text(json.dumps({'core':str(CORE),'target':str(stage),'metadata':str(base),'operation':'resolve','starter_id':'react-ts-v1','recipe_hash':hashlib.sha256(recipe.read_bytes()).hexdigest(),'result':str(result),'original':str(base/'original'),'original_git':str(base/'original/.git'),'npm':str(fake),'node':str(Path(sys.executable).resolve()),'tool_hashes':{'npm':hashlib.sha256(fake.read_bytes()).hexdigest(),'node':hashlib.sha256(Path(sys.executable).resolve().read_bytes()).hexdigest()},'path':os.environ.get('PATH','')}))
            env=dict(os.environ,OPENAI_API_KEY='FAKE_ONLY',NPM_TOKEN='FAKE_ONLY',NODE_OPTIONS='FAKE_ONLY',PYTHONPATH='FAKE_ONLY')
            process=subprocess.Popen([sys.executable,'-I',str(wrapper),'--spec',str(spec)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,start_new_session=True)
            try:
                process.wait(timeout=15)
                self.assertEqual(process.returncode,0,process.stderr.read().decode())
                observed=json.loads(result.read_text());self.assertEqual(observed['returncode'],0);self.assertTrue(observed['guest_started'])
                facts=json.loads(observed['stdout']);self.assertTrue(facts['secret_absent']);self.assertEqual(facts['ignore'],'true');self.assertEqual(facts['home'],str(stage/'.factory-home'))
                for flag in ('--ignore-scripts','--package-lock-only','--no-audit','--no-fund','--registry=https://registry.npmjs.org/'):
                    self.assertIn(flag,facts['args'])
                self.assertEqual((stage/'.factory-home/user.npmrc').read_bytes(),b'');self.assertEqual((stage/'.factory-home/global.npmrc').read_bytes(),b'')
            finally:
                process.stdin.close();process.stdout.close();process.stderr.close()
                if process.poll() is None:process.kill();process.wait(timeout=3)


if __name__=='__main__':unittest.main()
