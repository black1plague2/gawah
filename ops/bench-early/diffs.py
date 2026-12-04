import json,sys,re,difflib
sys.path.insert(0,r"C:\Users\GARV BANSAL\Documents\bolo-gemini")
from server.domain import parser
R=json.load(open("results_voice.json",encoding="utf-8"))["items"]
for it in R:
    a=parser.tokenize(it["text"]); b=parser.tokenize(it["model_output"]["roman"])
    d=[(x,y) for x,y in [(" ".join(a[i1:i2])," ".join(b[j1:j2])) for t,i1,i2,j1,j2 in difflib.SequenceMatcher(None,a,b).get_opcodes() if t!="equal"]]
    if d: print(it["set"],it["id"],d)
