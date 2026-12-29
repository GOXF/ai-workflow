#!/usr/bin/env python3
"""开发机 MCP 桥客户端（2026-12-08 Hark 加）。桥地址与钥匙文件读私密配置 devbridge.url_base / devbridge.key_file
（见 bin/privconf.py；2026-12-29 从脚本里拆出），钥匙不打印。"""
import json, os, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import privconf
K = privconf.read_file('devbridge', 'key_file')
U = privconf.get('devbridge', 'url_base') + K
class Bridge:
    def _post(self, body):
        h = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}
        if getattr(self, 'sid', None): h['Mcp-Session-Id'] = self.sid
        r = urllib.request.urlopen(urllib.request.Request(U, json.dumps(body).encode(), h), timeout=600)
        t = r.read().decode('utf-8', 'replace'); s = r.headers.get('mcp-session-id')
        if s: self.sid = s
        i = t.find('{'); return json.loads(t[i:t.rfind('}') + 1]) if i >= 0 else None
    def __init__(self):
        self.sid = None
        self._post({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-03-26', 'capabilities': {}, 'clientInfo': {'name': 'hark-backup', 'version': '1'}}})
        self._post({'jsonrpc': '2.0', 'method': 'notifications/initialized'})
    def call(self, tool, **args):
        d = self._post({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': tool, 'arguments': args}})
        if 'error' in d: raise RuntimeError(str(d['error'])[:300])
        res = d.get('result', {})
        txt = '\n'.join(c.get('text', '') for c in res.get('content', []))
        if res.get('isError'): raise RuntimeError(txt[:300])
        return txt
