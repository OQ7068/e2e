"""Short read-only N3 probe. Runs inside the Job without API access."""
import json, re, sys, time, urllib.request

client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
pattern = re.compile(r'^fivegs_ep_n3_gtp_(in|out)datavolumen3upf_seid\{seid="([^"]+)"\}\s+(\S+)')
targets = json.loads(sys.argv[1])
start = time.monotonic()
for seq in range(16):
    time.sleep(max(0, start + seq - time.monotonic()))
    for target in targets:
        before = time.time_ns()
        with client.open('http://' + target['ip'] + ':9090/metrics', timeout=2) as response:
            lines = response.read().decode().splitlines()
        after = time.time_ns()
        values = [m.groups() for line in lines if (m := pattern.match(line))]
        print(json.dumps(dict(target, seq=seq, start_ns=before, end_ns=after, counters=values)), flush=True)
        if not values:
            raise RuntimeError('No matching SEID counters')
