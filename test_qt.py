import os, tempfile
os.environ['QT_QPA_PLATFORM']='offscreen'
tmpdir = tempfile.mkdtemp()
print('tmpdir:', tmpdir, flush=True)
from main import run_app
result = run_app(data_dir=tmpdir)
print('result:', result, flush=True)