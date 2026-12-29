"""开发机 / 生产机 MCP 桥一次性调用：winbridge.py <dev|prod> tools | <工具名>（参数 JSON 走标准输入）。
桥域名与钥匙文件读私密配置 winbridge.hosts / winbridge.key_file_pattern（见 bin/privconf.py；2026-12-29 从脚本里拆出）。"""
import json,os,sys,urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import privconf
m=sys.argv[1]; K=open(privconf.get('winbridge','key_file_pattern')%m).read().strip()
host=privconf.get('winbridge','hosts')[m]
U='https://%s/mcp/'%host+K
sid=None
def post(b):
    global sid
    h={'Content-Type':'application/json','Accept':'application/json, text/event-stream'}
    if sid: h['Mcp-Session-Id']=sid
    r=urllib.request.urlopen(urllib.request.Request(U,json.dumps(b).encode(),h),timeout=300)
    t=r.read().decode('utf-8','replace'); s=r.headers.get('mcp-session-id')
    if s: sid=s
    i=t.find('{'); return json.loads(t[i:t.rfind('}')+1]) if i>=0 else None
post({'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'hark','version':'1'}}})
post({'jsonrpc':'2.0','method':'notifications/initialized'})
if sys.argv[2]=='tools':
    d=post({'jsonrpc':'2.0','id':2,'method':'tools/list'})
    for t in d['result']['tools']: print(t['name'],'|',json.dumps(t.get('inputSchema',{}).get('properties',{}))[:200])
else:
    args=json.loads(sys.stdin.read())
    d=post({'jsonrpc':'2.0','id':2,'method':'tools/call','params':{'name':sys.argv[2],'arguments':args}})
    if 'error' in d: print('ERR',d['error']); sys.exit(1)
    r=d['result']; print('\n'.join(c.get('text','') for c in r.get('content',[]))); 
    if r.get('isError'): sys.exit(2)
