"""Check that this machine can run the toolkit: the drawing server, the context hook, the settings.

usage: python check.py [folder to keep the test drawing in]
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TEXT = 'Caf\u00e9 \u753b\u56fe \u4e0d'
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


def load(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8'))


def command_line(entry):
    program = shutil.which(entry['command'])
    if program is None:
        sys.exit(f'{entry["command"]} is not on the PATH, so Claude Code cannot start it.')

    return [program] + [a.replace('${CLAUDE_PLUGIN_ROOT}', str(ROOT)) for a in entry['args']]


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
            sys.exit('The drawing server stopped. Its error message is above.')

        return json.loads(reply)['result']

    def call(self, tool, **arguments):
        result = self.request('tools/call', name=tool, arguments=arguments)
        if result['isError']:
            sys.exit(result['content'][0]['text'])

        return result['content']


def check_drawing(folder):
    command = command_line(load('.mcp.json')['mcpServers']['excalidraw'])
    print('python  ', command[0])
    client = Client(command, {**os.environ, 'EXCALIDRAW_MCP_DRAW_DIR': str(folder)})
    client.request('initialize', protocolVersion='2025-06-18', capabilities={},
                   clientInfo={'name': 'check', 'version': '0'})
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


def ask_hook(command, used):
    row = {'type': 'assistant', 'message': {'content': TEXT, 'usage': {'input_tokens': used}}}
    env = {k: v for k, v in os.environ.items() if k != 'CLAUDE_CONTEXT_LIMIT'}
    with tempfile.TemporaryDirectory() as tmp:
        transcript = Path(tmp) / 'session.jsonl'
        transcript.write_text(json.dumps(row, ensure_ascii=False) + '\n', encoding='utf-8')
        payload = {'hook_event_name': 'UserPromptSubmit', 'session_id': f'check-{os.getpid()}',
                   'transcript_path': str(transcript), 'prompt': TEXT}
        done = subprocess.run(command, input=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
                              capture_output=True, env=env, timeout=60)

    if done.returncode or done.stderr:
        sys.exit(f'The context hook failed: {done.stderr.decode(errors="replace")[-400:]}')

    return json.loads(done.stdout)['hookSpecificOutput']['additionalContext'] if done.stdout.strip() else ''


def check_hook():
    command = command_line(load('hooks/hooks.json')['hooks']['UserPromptSubmit'][0]['hooks'][0])
    at_88, at_92, at_50 = (ask_hook(command, used) for used in (880_000, 920_000, 500_000))
    if '88.0%' not in at_88 or '/my-compact skill now' not in at_92 or at_50:
        sys.exit(f'The context hook answered wrongly:\n88%: {at_88!r}\n92%: {at_92!r}\n50%: {at_50!r}')

    print('hook     silent at 50%, reports at 88%, asks for /my-compact at 92%')


def full_window():
    path = Path.home() / '.claude' / 'settings.json'
    text = path.read_text(encoding='utf-8-sig') if path.exists() else ''
    found = re.findall(r'"(?:autoCompactWindow|CLAUDE_CODE_AUTO_COMPACT_WINDOW)"\s*:\s*"?(\w+)', text)
    if any(value.lower() in ('1000000', '1m') for value in found):
        print('window   sessions compact near 1M tokens')
        return True

    print(f'window   sessions compact near {", ".join(found) or "400K tokens, the default"}. The hook starts at 850K\n'
          f'         and never gets to speak. Add "autoCompactWindow": 1000000 to {path}')
    return False


def main():
    sys.stdout.reconfigure(errors='replace')
    check_drawing(Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()).absolute())
    check_hook()
    print('All checks passed.' if full_window() else 'Everything runs, but the window setting is missing.')


if __name__ == '__main__':
    main()
