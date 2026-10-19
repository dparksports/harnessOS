import ast, os, json, collections
root = "src"
mods = {}
for f in sorted(os.listdir(root)):
    if not f.endswith(".py"): continue
    name = f[:-3]
    src = open(os.path.join(root,f), encoding="utf-8").read()
    tree = ast.parse(src)
    imports = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names: imports.add(a.name.split(".")[0])
        elif isinstance(n, ast.ImportFrom):
            if n.level == 0 and n.module: imports.add(n.module.split(".")[0])
    local = sorted(i for i in imports if os.path.exists(os.path.join(root,i+".py")))
    classes = [n.name for n in tree.body if isinstance(n, ast.ClassDef)]
    funcs = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    loc = sum(1 for _ in open(os.path.join(root,f), encoding="utf-8"))
    mods[name] = dict(loc=loc, imports=local, classes=classes, funcs=funcs)

indeg = collections.Counter()
for m,d in mods.items():
    for i in d["imports"]: indeg[i]+=1
print(f"{'module':22} {'loc':>5} {'#imports':>8} {'#deps_on_it':>11}  classes")
for m,d in sorted(mods.items(), key=lambda kv:-kv[1]["loc"]):
    print(f"{m:22} {d['loc']:5} {len(d['imports']):8} {indeg[m]:11}  {','.join(d['classes'])[:60]}")

# cycle detection
graph = {m:set(d["imports"]) for m,d in mods.items()}
def dfs(node, stack, seen):
    if node in stack: return None
    if node in seen: return None
    seen.add(node)
    for nxt in graph.get(node,()):
        r = dfs(nxt, stack+[node], seen)
        if r: return r
    return None
print("\n=== leaf modules (import nothing local) ===")
print(", ".join(m for m,d in mods.items() if not d["imports"]))
print("\n=== hubs (most depended on) ===")
print(", ".join(f"{m}({c})" for m,c in indeg.most_common(12)))
json.dump({m:d["imports"] for m,d in mods.items()}, open(".arch_graph.json","w"), indent=1)
