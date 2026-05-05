import os
import subprocess
import sys

os.environ['STREAMLIT_BROWSER_GATHER_USAGE_STATS'] = 'false'
os.chdir('e:\\workspace\\ai\\quant_ai')

process = subprocess.Popen(
    [sys.executable, '-m', 'streamlit', 'run', 'app.py', '--server.port', '8504', '--server.address', '0.0.0.0'],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True
)

process.stdin.write('\n')
process.stdin.flush()

while True:
    line = process.stdout.readline()
    if not line:
        break
    print(line, end='')