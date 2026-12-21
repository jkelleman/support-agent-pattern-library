"""Run the sample conversations against a local Rasa server (rasa run --enable-api --credentials credentials.yml) and save transcripts.

Usage: python scripts/capture_transcripts.py scripts/conversations.json transcripts/transcripts.json
"""
import json, sys, uuid, urllib.request
URL = "http://localhost:5005/webhooks/rest/webhook"
def send(sender, text):
    req = urllib.request.Request(URL, data=json.dumps({"sender": sender, "message": text}).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())
convos = json.load(open(sys.argv[1]))
out = []
for c in convos:
    sid = "demo-" + uuid.uuid4().hex[:8]
    turns = []
    for msg in c["turns"]:
        turns.append({"who": "member", "text": msg})
        for r in send(sid, msg):
            if "text" in r:
                t = {"who": "bot", "text": r["text"]}
                if r.get("buttons"): t["buttons"] = [b["title"] for b in r["buttons"]]
                turns.append(t)
            if "custom" in r:
                turns.append({"who": "handoff", "summary": r["custom"].get("handoff_summary")})
    out.append({"id": c["id"], "title": c["title"], "turns": turns})
json.dump(out, open(sys.argv[2], "w"), indent=2)
for c in out:
    print("==", c["title"])
    for t in c["turns"]:
        print(f"  {t['who']}: {t.get('text') or json.dumps(t.get('summary'))}" + (f"  {t['buttons']}" if t.get('buttons') else ""))
