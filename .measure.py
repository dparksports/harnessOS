import json, sys
sys.path.insert(0, "src")
from protocol import canonicalize, record_hash

def deep_size(o):
    if isinstance(o, dict): return sys.getsizeof(o) + sum(deep_size(k)+deep_size(v) for k,v in o.items())
    if isinstance(o, list): return sys.getsizeof(o) + sum(deep_size(v) for v in o)
    return sys.getsizeof(o)

ctx = "[GOAL]\ngoal: summarize overnight sensor anomalies\n[CAPABILITIES]\n" + "c"*7800
rec = {"v":1,"seq":17,"ts":"2026-10-18T00:00:17+00:00","type":"model.turn",
       "payload":{"run_id":"edge-1","index":7,"response":{"kind":"intent","intent":{"kind":"write_file","path":"a.txt","content":"x"}},
                  "context":ctx,"usage":{"input_tokens":2000,"output_tokens":40}},
       "prev":"a"*64}
rec["hash"]=record_hash(rec)
line = json.dumps(rec, sort_keys=True, separators=(",",":"), ensure_ascii=False)
print(f"one model.turn record on disk : {len(line.encode()):>7} bytes")
print(f"  of which context text      : {len(ctx.encode()):>7} bytes")
parsed = json.loads(line)
print(f"parsed in RAM (deep sizeof)   : {deep_size(parsed):>7} bytes  ({deep_size(parsed)/len(line.encode()):.2f}x disk)")
print()
for turns in (10, 50, 200):
    journal = turns*len(line.encode()) + 40*250
    print(f"{turns:>3} turns -> journal ~{journal/1024:8.1f} KiB, resident ~{turns*deep_size(parsed)/1024/1024:6.2f} MiB, fsyncs ~{turns*3}")
print()
print(f"trigger.cursor at 1 tick/s  : {86400*180/1024/1024:.1f} MiB/day of cursor records (~180 B each), 86,400 fsyncs/day")
