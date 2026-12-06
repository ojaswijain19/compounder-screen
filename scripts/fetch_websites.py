"""Official company websites from Wikidata (property P856), matched by the English Wikipedia article in profiles.json.
Writes websites.json {ticker: url}. Websites rarely change, so the file is committed and refreshed occasionally."""
import json, subprocess, urllib.parse, time, sys
P=json.load(open("profiles.json"))
pairs=[(t,p["wt"]) for t,p in P.items() if p.get("wt") and p.get("src")!="sec"]
try: _have=set(json.load(open("websites.json")))
except Exception: _have=set()
pairs=[x for x in pairs if x[0] not in _have]
out={}
try: out=json.load(open("websites.json"))
except Exception: pass
UA="CompounderScreen/1.0 (research tool; contact via github.com/ojaswijain19)"
for i in range(0,len(pairs),50):
    chunk=pairs[i:i+50]
    vals=" ".join("<https://en.wikipedia.org/wiki/%s>"%urllib.parse.quote(w.replace(" ","_"),safe="") for _,w in chunk)
    q="SELECT ?art ?site WHERE { VALUES ?art { %s } ?art schema:about ?item . ?item wdt:P856 ?site . }"%vals
    r=subprocess.run(["curl","-sS","-m","90","-A",UA,"-H","Accept: application/sparql-results+json","--data-urlencode","query="+q,"https://query.wikidata.org/sparql"],capture_output=True,text=True)
    try: rows=json.loads(r.stdout)["results"]["bindings"]
    except Exception: print("batch failed",i,r.stdout[:120],r.stderr[:120]); time.sleep(5); continue
    by={}
    for b in rows:
        art=urllib.parse.unquote(b["art"]["value"].rsplit("/",1)[1]).replace("_"," ")
        s=b["site"]["value"]
        # prefer https and the shortest (main) URL when several are listed
        if art not in by or (s.startswith("https")>by[art].startswith("https")) or (s.startswith("https")==by[art].startswith("https") and len(s)<len(by[art])): by[art]=s
    for t,w in chunk:
        if w in by: out[t]=by[w]
    time.sleep(3)
json.dump(out,open("websites.json","w"),indent=0,sort_keys=True)
print("websites for",len(out),"of",len(P))
