"""Start the server the way Claude Code does, draw something, and report what works.

usage: python check.py [folder to keep the test drawing in]
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEXT = 'Caf\u00e9 \u753b\u56fe'
SPEC = {
    'nodes': [
        {'id': 'client', 'text': 'Client', 'x': 0, 'y': 0},
        {'id': 'api', 'text': TEXT, 'x': 340, 'y': 0, 'w': 200, 'h': 90, 'color': 'blue'},
        {'id': 'db', 'text': 'Postgres', 'x': 680, 'y': 0, 'shape': 'ellipse', 'bg': 'yellow'},
        {'id': 'backend', 'around': ['api', 'db'], 'text': 'Backend', 'pad': 40, 'dashed': True},
    ],
    'edges': [
        {'from': 'client', 'to': 'api', 'label': 'POST /items'},
        {'from': 'api', 'to': 'db', 'dashed': True},
    ],
}


class Client:
    def __init__(self, command, env):
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
        self.sent = 0

    def request(self, method, **params):
        self.sent += 1
        message = {'jsonrpc': '2.0', 'id': self.sent, 'method': method, 'params': params}
        self.process.stdin.write(json.dumps(message).encode('ascii') + b'\n')
        self.process.stdin.flush()
        reply = self.process.stdout.readline()
        if not reply:
            sys.exit('The server stopped. Its error message is above.')

        return json.loads(reply)['result']

    def call(self, tool, **arguments):
        result = self.request('tools/call', name=tool, arguments=arguments)
        if result['isError']:
            sys.exit(result['content'][0]['text'])

        return result['content']


def main():
    sys.stdout.reconfigure(errors='replace')
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()).absolute()
    config = json.loads((ROOT / '.mcp.json').read_text(encoding='utf-8'))['mcpServers']['excalidraw']
    python = shutil.which(config['command'])
    if python is None:
        sys.exit(f'{config["command"]} is not on the PATH, so Claude Code cannot start the server.')

    args = [a.replace('${CLAUDE_PLUGIN_ROOT}', str(ROOT)) for a in config['args']]
    client = Client([python, *args], {**os.environ, 'EXCALIDRAW_MCP_DRAW_DIR': str(folder)})
    client.request('initialize', protocolVersion='2025-06-18', capabilities={},
                   clientInfo={'name': 'check', 'version': '0'})
    print('python  ', python)
    print('tools   ', ', '.join(t['name'] for t in client.request('tools/list')['tools']))

    content = client.call('excalidraw_draw', spec=SPEC, title='Check "A/B": done?', png=True)
    drawing = max(folder.glob('*.excalidraw'), key=lambda p: p.stat().st_mtime)
    print('drawing ', drawing)
    if TEXT not in client.call('excalidraw_read', path=str(drawing), full_text=True)[0]['text']:
        sys.exit('The text in the drawing changed on the way to the file and back.')

    has_png = any(c['type'] == 'image' for c in content)
    print('picture ', 'PNG' if has_png else 'SVG only, because no Chrome, Edge, Chromium or Brave was found')
    client.process.stdin.close()
    client.process.wait(timeout=10)
    print('All checks passed.')


if __name__ == '__main__':
    main()
