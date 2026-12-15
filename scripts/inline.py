"""Run one short live diagnostic. The stdout trace is local instrumentation."""
import json, re, sys, time, urllib.request

targets, cfg = json.loads(sys.argv[1]), json.loads(sys.argv[2])
client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
pattern = re.compile(r'^fivegs_ep_n3_gtp_(in|out)datavolumen3upf_seid\{seid="([^"]+)"\}\s+(\S+)')
streams = {}
origin = time.monotonic()
for seq in range(210):
    time.sleep(max(0, origin + seq * .2 - time.monotonic()))
    for target in targets:
        before = time.time_ns()
        mono = time.monotonic_ns()
        with client.open('http://' + target['ip'] + ':9090/metrics', timeout=1) as response:
            lines = response.read().decode().splitlines()
        now = time.time_ns()
        elapsed = time.monotonic_ns() - mono
        counters = [m.groups() for line in lines if (m := pattern.match(line))]
        decisions = []
        for direction, seid, raw in counters:
            key = (target['uid'], direction, seid)
            old = streams.get(key)
            count = int(raw)
            if not old or old[0] != seq-1 or count < old[1] or not 0 < mono-old[2] < 400000000:
                streams[key] = (seq,count,mono,0,(Full(),Guarded(cfg,5),TelSift(cfg)))
                decisions.append(dict(direction=direction,seid=seid,restart=True))
                continue
            _, prev, prior, index, policies = old
            rate = (count-prev)*1e9/(mono-prior)
            point = Point(index,before,rate)
            # One observation, three in-process comparisons. Serialize only for audit here.
            outputs = [policy.observe(point) for policy in policies]
            decisions.append(dict(direction=direction,seid=seid,point=point,outputs=outputs,
                                  commit=policies[2].commit,decision_ns=time.time_ns()))
            streams[key] = (seq,count,mono,index+1,policies)
        print(json.dumps(dict(target,seq=seq,start_ns=before,end_ns=now,duration_ns=elapsed,
                              counters=counters,decisions=decisions)),flush=True)
