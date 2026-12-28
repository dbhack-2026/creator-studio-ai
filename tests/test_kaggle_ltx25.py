import json
import contextlib
import io
import sys
import os
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from PIL import Image
from creator_studio import kaggle_ltx25 as k, ltx25_story as ltx, generative_shot as g


class KaggleWorkerTests(unittest.TestCase):
    def test_budget_is_fail_closed(self):
        self.assertEqual(k.deadline_for(1000,1500,now=1200),1380)
        for started, remaining in ((1000,0),(1000,400),(-600,10000),(1300,10000),(float('nan'),10000)):
            with self.assertRaises(ValueError):
                k.deadline_for(started,remaining,now=1200)

    def test_cpu_inspect_cli_has_no_runtime_or_quota_dependency(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'CREATOR_CLOUD':'0'}):
            root=Path(tmp)
            direction={'version':1,'title':'Train arrives','format':'landscape','style':'neutral daylight',
                       'scenes':[{'scene_id':'one','narration':'A train arrives.','subject':'Train','action':'arrives','setting':'station',
                                  'intent':'process','visual_beat':'wide angle','motion_intent':'roll forward','seconds':2,'motion_required':True}]}
            anchor=root/'anchor.png';Image.new('RGB',ltx.SIZE,'blue').save(anchor)
            bundle=root/'bundle';job=ltx.package(direction,'one',bundle,keyframe=anchor)
            with patch.object(k,'_revision',return_value='a'*40), patch.object(k,'_check_t4',side_effect=AssertionError('GPU forbidden')), \
                 patch.object(k,'deadline_for',side_effect=AssertionError('quota forbidden')), \
                 patch.object(k,'_request',side_effect=AssertionError('runtime forbidden')):
                with patch.object(sys,'argv',['worker','inspect',str(bundle),'--code-sha','a'*40]),contextlib.redirect_stdout(io.StringIO()) as out:
                    k.main()
                evidence=json.loads(out.getvalue())
                self.assertEqual(evidence['job_sha256'],job['job_sha256'])
                self.assertEqual(evidence['code_sha'],'a'*40)
                self.assertNotIn('render_budget_seconds',evidence)
                self.assertNotIn('comfy_sha',evidence)
                (bundle/'graph.json').write_text('{}')
                with self.assertRaisesRegex(ValueError,'Graph changed'):
                    k.inspect_bundle(bundle,'a'*40)

    def test_notebook_template_is_disabled_and_empty(self):
        notebook=Path(k.REPO)/'notebooks/kaggle_ltx25_worker.ipynb'
        cells=json.loads(notebook.read_text())['cells']
        code=[''.join(c['source']) for c in cells if c['cell_type']=='code']
        for cell in code:
            compile(cell,'notebook-cell','exec')
        self.assertTrue(all(c['execution_count'] is None and not c['outputs'] for c in cells if c['cell_type']=='code'))
        with self.assertRaisesRegex(ValueError,'reviewed full GitHub commit'):
            exec(code[0],{})
        with contextlib.redirect_stdout(io.StringIO()) as out:
            exec(code[-1],{})
        self.assertIn('GPU execution disabled',out.getvalue())

    def test_git_checkout_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            subprocess.run(['git','init','-q',str(root)],check=True)
            (root/'file').write_text('approved')
            subprocess.run(['git','-C',str(root),'add','file'],check=True)
            subprocess.run(['git','-C',str(root),'-c','user.name=fixture','-c','user.email=fixture@example.invalid','commit','-qm','fixture'],check=True)
            head=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()
            self.assertEqual(k._revision(root,head),head)
            with self.assertRaises(ValueError): k._revision(root,'0'*40)
            (root/'file').write_text('changed')
            with self.assertRaises(ValueError): k._revision(root,head)

    def test_real_loopback_graph_handoff_and_native_output(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'CREATOR_CLOUD':'0'}):
            root=Path(tmp); comfy=root/'ComfyUI'; comfy.mkdir(); (comfy/'main.py').touch()
            for kind,name in ltx.WEIGHTS.items():
                path=comfy/'models'/k.MODEL_FOLDERS[kind]/name
                path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'fixture-not-weights')
            direction={'version':1,'title':'Train enters station','format':'landscape','style':'neutral daylight',
                       'scenes':[{'scene_id':'one','narration':'A train arrives.','subject':'Train','action':'arrives','setting':'station',
                                  'intent':'process','visual_beat':'wide angle','motion_intent':'roll forward','seconds':2,'motion_required':True}]}
            image=root/'anchor.png';Image.new('RGB',ltx.SIZE,'blue').save(image)
            bundle=root/'bundle';job=ltx.package(direction,'one',bundle,keyframe=image)
            output=root/'run';source=root/'fixture.mp4'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=blue:s=1280x768:r=24',
                            '-frames:v','49','-c:v','libx264','-threads','1',str(source)],check=True,timeout=30)
            captured=[]; pid=str(uuid4())
            class Handler(BaseHTTPRequestHandler):
                def respond(self,value):
                    data=json.dumps(value).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(data)
                def do_GET(self):
                    if self.path=='/api/system_stats': self.respond({})
                    elif self.path=='/api/history/'+pid: self.respond({pid:{'status':{'status_str':'success','completed':True}}})
                    else: self.send_error(404)
                def do_POST(self):
                    assert self.path=='/api/prompt'
                    captured.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                    (output/'output'/'fixture.mp4').write_bytes(source.read_bytes());self.respond({'prompt_id':pid,'node_errors':{}})
                def log_message(self,*args): pass
            httpd=HTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=httpd.serve_forever,daemon=True);thread.start()
            class FakeProc:
                stopped=False
                def poll(self): return 0 if self.stopped else None
                def terminate(self): self.stopped=True
                def wait(self,timeout): return 0
            proc=FakeProc()
            try:
                with patch.object(k,'PORT',httpd.server_port), patch.object(k,'_revision',return_value='a'*40), patch.object(k,'_check_t4',return_value='Tesla T4, 15360'), patch.object(k.subprocess,'Popen',return_value=proc) as launch:
                    # subprocess.run inside native frame verifier also uses Popen;
                    # use the real Popen except for the trusted runtime launch.
                    real_popen = self.real_popen
                    def popen(args,*a,**kw):
                        return proc if str(comfy/'main.py') in args else real_popen(args,*a,**kw)
                    launch.side_effect=popen
                    receipt=k.execute(bundle,comfy,output,code_sha='a'*40,model_revision=ltx.PROFILE['model_revision'],session_started=time.time()-10,remaining_seconds=1700)
                    command=launch.call_args_list[0].args[0]
                    self.assertTrue(all(flag in command for flag in ltx.PROFILE['flags']))
                    self.assertEqual(launch.call_args_list[0].kwargs['env']['CUDA_VISIBLE_DEVICES'],'0')
                    self.assertIn('--disable-auto-launch',command)
                    self.assertEqual(launch.call_args_list[0].kwargs['env']['PYTORCH_CUDA_ALLOC_CONF'],'expandable_segments:True')
                    with self.assertRaises(FileExistsError):
                        k.execute(bundle,comfy,output,code_sha='a'*40,model_revision=ltx.PROFILE['model_revision'],session_started=time.time()-10,remaining_seconds=1700)
                self.assertEqual(len(captured),1)
                self.assertEqual(captured[0]['prompt'],ltx.graph(job['prompt'],job['seed'],job['anchor_sha256']+'.png'))
                self.assertRegex(captured[0]['client_id'],r'^[0-9a-f-]{36}$')
                self.assertEqual(receipt['runtime_env'],k.BENCHMARK_ENV)
                self.assertEqual(receipt['source_sha256'],g._digest(source.read_bytes()))
                self.assertEqual((output/'clip.mp4').read_bytes(),source.read_bytes())
                self.assertEqual(k.verify_return(bundle,output,'a'*40),source.read_bytes())
                with self.assertRaisesRegex(ValueError,'pinned job'):
                    k.verify_return(bundle,output,'b'*40)
                (output/'clip.mp4').write_bytes(source.read_bytes()+b'changed')
                with self.assertRaisesRegex(ValueError,'hash mismatch'):
                    k.verify_return(bundle,output,'a'*40)
                self.assertTrue(proc.stopped);self.assertFalse(receipt['approved'])
                self.assertFalse(receipt['quota_debit_verified'])
                # Reusing an existing destination cannot trigger a new job.
                self.assertEqual(len(captured),1)
            finally:
                httpd.shutdown();httpd.server_close();thread.join(timeout=2)

    real_popen=staticmethod(subprocess.Popen)
