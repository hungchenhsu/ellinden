"""Compare three ellinden images under concurrent requests (throwaway)."""
import json, os, statistics, subprocess, sys, time, urllib.request

SECONDS, ROUNDS = 3, 3
CONNECTIONS = [1, 64]
VARIANTS = ["base", "once", "trips"]

def sh(*a, env=None):
    return subprocess.run(a, check=True, text=True, stdout=subprocess.PIPE,
                          env={**os.environ, **(env or {})}).stdout.strip()

def compose(variant, *a):
    return sh("docker", "compose", "-f", "compose.yaml", "-f", f"bench/{variant}.yaml", *a)

def container(service, variant):
    return compose(variant, "ps", "-q", service)

def usage(cid):
    stat = dict(l.split() for l in open(
        f"/sys/fs/cgroup/system.slice/docker-{cid}.scope/cpu.stat"))
    return int(stat["usage_usec"])

def memory(cid):
    pid = sh("docker", "inspect", "-f", "{{.State.Pid}}", cid)
    s = dict(l.split(":", 1) for l in sh("sudo", "cat", f"/proc/{pid}/status").splitlines())
    return [int(s[k].split()[0]) // 1024 for k in ("VmRSS", "VmHWM")]

def post(base, path, token, body):
    r = urllib.request.Request(base + path, json.dumps(body).encode(), {
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
        "Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(r, timeout=60) as f:
        return json.loads(f.read())

def start(variant):
    compose(variant, "up", "-d", "--wait", "--no-build")
    cid = container("ellinden", variant)
    ip = sh("docker", "inspect", "-f",
            "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", cid)
    return cid, container("enroute", variant), f"http://{ip}:8080"

def main():
    # An earlier version of this benchmark compared a program with itself.
    ids = {sh("docker", "image", "inspect", "-f", "{{.Id}}", f"bench-{v}") for v in VARIANTS}
    assert len(ids) == len(VARIANTS), ids
    _, _, base = start("base")
    token = json.loads(compose("base", "exec", "-T", "ellinden", "ellinden", "--json",
        "admin", "bootstrap", "--tenant-slug", "bench", "--human-name", "Bench"))["token"]
    op = lambda name, body: post(base, "/v1/operations/" + name, token, body)
    repo = op("create_repository", {"name": "bench"})["repository_id"]
    op("write_changeset", {"repository_id": repo, "message": "seed", "changes":
        [{"action": "put", "path": f"d{i // 50}/f{i}.txt", "contents": f"{i}\n"} for i in range(1000)]
        + [{"action": "put", "path": "big.txt", "contents": ("x" * 79 + "\n") * 819}]})
    for i in range(30):
        op("write_changeset", {"repository_id": repo, "message": f"commit {i}",
           "changes": [{"action": "put", "path": "n.txt", "contents": f"{i}\n"}]})
    r = {"repository_id": repo}
    call = lambda name, arguments: ("/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                            "params": {"name": name, "arguments": arguments}})
    work = {
        "HTTP get_repository": ("/v1/operations/get_repository", r),
        "MCP get_repository": call("get_repository", r),
        "MCP tools/list": ("/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}),
    }
    for name, (path, body) in work.items():
        print(name, len(json.dumps(post(base, path, token, body))), "bytes", flush=True)
    rows, mem = {}, {}
    for round_ in range(ROUNDS):
        for variant in (VARIANTS[round_ % 3:] + VARIANTS[:round_ % 3]):
            cid, backend, base = start(variant)
            image = sh("docker", "inspect", "-f", "{{.Config.Image}}", cid)
            assert image == f"bench-{variant}", image
            mem.setdefault((variant, "start"), []).append(memory(cid))
            for name, (path, body) in work.items():
                for c in CONNECTIONS:
                    env = {"BENCH_PATH": path, "BENCH_BODY": json.dumps(body), "BENCH_TOKEN": token}
                    cmd = ["wrk", "-t", str(min(c, 2)), "-c", str(c), "--timeout", "10s",
                           "-s", "bench/op.lua", base]
                    sh(*cmd[:-1], "-d", "1s", base, env=env)
                    u, b = usage(cid), usage(backend)
                    out = sh(*cmd[:-1], "-d", f"{SECONDS}s", base, env=env)
                    u, b = usage(cid) - u, usage(backend) - b
                    v = [int(x) for x in next(l for l in out.splitlines()
                         if l.startswith("RESULT")).split()[1:]]
                    n = max(v[0], 1)
                    rows.setdefault((name, c, variant), []).append(
                        (v[0] / v[1] * 1e6, v[2] / 1000, v[3] / 1000, u / n, b / n, v[4], v[5], v[6]))
            mem.setdefault((variant, "after"), []).append(memory(cid))
    out = ["| workload | conns | variant | req/s (each round) | p50 ms | p99 ms | server CPU us/req | Enroute CPU us/req | bad status / timeouts / socket errors |",
           "|---|---|---|---|---|---|---|---|---|"]
    for name in work:
        for c in CONNECTIONS:
            for variant in VARIANTS:
                x = rows[name, c, variant]
                m = [statistics.median(col) for col in zip(*x)]
                out.append(f"| {name} | {c} | {variant} | {m[0]:.0f} ({', '.join(f'{q[0]:.0f}' for q in x)}) | "
                           f"{m[1]:.2f} | {m[2]:.2f} | {m[3]:.0f} | {m[4]:.0f} | "
                           + " / ".join(str(sum(q[i] for q in x)) for i in (5, 6, 7)) + " |")
    out += ["", "| variant | when | RSS / peak MiB per round |", "|---|---|---|"]
    out += [f"| {v} | {w} | {x} |" for (v, w), x in mem.items()]
    print("\n".join(out))
    open(os.environ["GITHUB_STEP_SUMMARY"], "a").write("\n".join(out) + "\n")

main()
