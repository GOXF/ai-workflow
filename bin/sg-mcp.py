"""经密码库里存的 MCP 链接到一台服务器跑一条命令：sg-mcp.py '<命令>'。
条目名读私密配置 sg-mcp.vault_entry（见 bin/privconf.py；2026-12-29 从脚本里拆出），链接不打印。"""
import json,os,subprocess,urllib.request,ssl,sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import privconf
n=privconf.get("sg-mcp","vault_entry")
url=None
for f in ["password","uri","username"]:
    v=subprocess.run(["secret",n,f],capture_output=True,text=True).stdout.strip()
    if v.startswith("https://") and "/mcp" in v: url=v;break
if not url: print("no url"); sys.exit(1)
H={"Content-Type":"application/json","Accept":"application/json, text/event-stream"}
def rpc(m,p,i,sid=None):
    h=dict(H); 
    if sid: h["Mcp-Session-Id"]=sid
    r=urllib.request.urlopen(urllib.request.Request(url,data=json.dumps({"jsonrpc":"2.0","id":i,"method":m,"params":p}).encode(),headers=h),timeout=120)
    body=r.read().decode(); s=r.headers.get("Mcp-Session-Id") or sid
    for l in body.splitlines():
        if l.startswith("data:"): body=l[5:]
    return json.loads(body),s
res,sid=rpc("initialize",{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"hark","version":"1"}},1)
h=dict(H); h["Mcp-Session-Id"]=sid or ""
try: urllib.request.urlopen(urllib.request.Request(url,data=json.dumps({"jsonrpc":"2.0","method":"notifications/initialized"}).encode(),headers=h),timeout=30).read()
except Exception: pass
t,_=rpc("tools/list",{},2,sid); print("tools",[x["name"] for x in t["result"]["tools"]])
cmd=sys.argv[1]
r,_=rpc("tools/call",{"name":"run_command","arguments":{"command":cmd}},3,sid)
for c in r["result"]["content"]: print(c.get("text","")[:4000])
