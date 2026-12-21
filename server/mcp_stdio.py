"""A minimal MCP server over stdio, standard library only.

It covers what a server with nothing but tools needs: initialize, ping, tools/list and tools/call,
as newline-delimited JSON-RPC 2.0. A tool is a plain function. Its signature becomes the input schema
and its docstring the description.
"""

import base64
import inspect
import json
import sys

PROTOCOL_VERSIONS = ('2025-11-25', '2025-06-18', '2024-11-05')
JSON_TYPES = {str: 'string', bool: 'boolean', int: 'integer', float: 'number',
              dict: 'object', list: 'array'}


class Image:
    def __init__(self, data, format='png'):
        self.data = data
        self.format = format


class RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class StdioServer:
    def __init__(self, name, version='0.1.0'):
        self.name = name
        self.version = version
        self.tools = {}

    def tool(self):
        def register(fn):
            self.tools[fn.__name__] = fn

            return fn

        return register

    def run(self):
        out = sys.stdout.buffer
        sys.stdout = sys.stderr  # stdout carries the protocol; a stray print would corrupt it
        for line in sys.stdin.buffer:
            reply = self.handle(line) if line.strip() else None
            if reply is not None:
                out.write(json.dumps(reply).encode('ascii') + b'\n')
                out.flush()

    def handle(self, line):
        try:
            msg = json.loads(line)
        except ValueError:
            return _error(None, -32700, 'Parse error')

        if not isinstance(msg, dict) or 'method' not in msg or 'id' not in msg:
            return None

        try:
            result = self._dispatch(msg['method'], msg.get('params') or {})
        except RpcError as e:
            return _error(msg['id'], e.code, str(e))

        return {'jsonrpc': '2.0', 'id': msg['id'], 'result': result}

    def _dispatch(self, method, params):
        if method == 'initialize':
            asked = params.get('protocolVersion')

            return {'protocolVersion': asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                    'capabilities': {'tools': {}},
                    'serverInfo': {'name': self.name, 'version': self.version}}

        if method == 'ping':
            return {}

        if method == 'tools/list':
            return {'tools': [_describe(fn) for fn in self.tools.values()]}

        if method == 'tools/call':
            return self._call(params.get('name'), params.get('arguments') or {})

        raise RpcError(-32601, f'Method not found: {method}')

    def _call(self, name, given):
        fn = self.tools.get(name)
        if fn is None:
            raise RpcError(-32602, f'Unknown tool: {name}')

        try:
            result = fn(**_arguments(fn, given))
        except Exception as e:  # noqa: BLE001
            return {'content': [_content(f'Error executing tool {name}: {e}')], 'isError': True}

        parts = result if isinstance(result, list) else [result]

        return {'content': [_content(p) for p in parts], 'isError': False}


def _describe(fn):
    properties, required = {}, []
    for p in inspect.signature(fn).parameters.values():
        properties[p.name] = {'type': JSON_TYPES[p.annotation]}
        if p.default is p.empty:
            required.append(p.name)
        else:
            properties[p.name]['default'] = p.default

    return {'name': fn.__name__, 'description': inspect.getdoc(fn) or '',
            'inputSchema': {'type': 'object', 'properties': properties, 'required': required}}


def _arguments(fn, given):
    args = {}
    for p in inspect.signature(fn).parameters.values():
        value = given.get(p.name)
        if value is None:
            if p.default is p.empty:
                raise ValueError(f'{p.name} is required')

            continue

        if isinstance(value, str) and p.annotation is not str:
            # models sometimes send an object, a number or a boolean as a JSON string
            try:
                value = json.loads(value)
            except ValueError:
                pass

        accepted = (int, float) if p.annotation is float else p.annotation
        if not isinstance(value, accepted) or (isinstance(value, bool) and p.annotation is not bool):
            raise ValueError(f'{p.name} must be of type {JSON_TYPES[p.annotation]}')

        args[p.name] = value

    return args


def _content(part):
    if isinstance(part, Image):
        return {'type': 'image', 'data': base64.b64encode(part.data).decode('ascii'),
                'mimeType': f'image/{part.format}'}

    return {'type': 'text', 'text': str(part)}


def _error(msg_id, code, message):
    return {'jsonrpc': '2.0', 'id': msg_id, 'error': {'code': code, 'message': message}}
