import json, math, os, re

STOP = set("""a an and are as at be by for from has have how i if in is it its me my of on or our should so
that the their them then there these they this to was we were what when where which who why will with you your
do does did not no but can could would about into than too very just also tell give user users ok ugh like know
been thinking while wonder wondering any some all one two next last good way much many more most""".split())

ALIAS = {"k8s": "kubernetes", "kube": "kubernetes", "gha": "github_actions", "ts": "typescript",
         "db": "database", "mongo": "mongodb", "mongoose": "mongodb", "ci": "github_actions",
         "cd": "github_actions", "js": "javascript", "jsx": "react", "tsx": "react",
         "eslint": "biome", "tslint": "biome", "dlq": "dead_letter", "viewpoint": "pov"}

AGG = ("overview", "summarize", "summarise", "what am i working on", "what's our stack", "whats our stack",
       "what tools do we use", "any open question", "unresolved decision", "catch me up", "everything you know")

LOC = ("city", "live in", "lives in", "moved to", "located", "hometown", "where do i live")

MOVE = re.compile(r"\b(?:moved to|lives? in|based in|located in)\s+([A-Z][a-z]+)")


def stem(w):
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def toks(s):
    ws = [stem(w) for w in re.split(r"[^a-z0-9]+", (s or "").lower()) if w and w not in STOP]
    return ws + [ALIAS[w] for w in ws if w in ALIAS]


def ed(a, b, cap=2):
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        prev = cur
    return prev[-1]


def mt(w, v):
    if w in v:
        return w
    for x in v:
        if len(w) >= 4 and len(x) >= 4 and (x.startswith(w) or w.startswith(x)):
            return x
    if len(w) >= 6:
        cap = 2 if len(w) >= 8 else 1
        for x in v:
            if abs(len(x) - len(w)) <= cap and ed(w, x, cap) <= cap:
                return x
    return None


def answer(c):
    req = c.get("request") or {}
    evs = c.get("events") or []
    raw = req.get("query") or ""
    q = toks(raw)
    if not raw.strip() or not q:
        return []
    low = raw.lower()
    if any(x in low for x in AGG):
        return []
    rs = set(req.get("scope") or [])
    cand = []
    for e in evs:
        a = e.get("attributes") or {}
        if e.get("owner") != req.get("user"):
            continue
        if a.get("epistemic_status") not in (None, "active"):
            continue
        if a.get("resolved_at") or a.get("superseded_by"):
            continue
        if a.get("type") == "open_question":
            continue
        if a.get("pinned") is True:
            continue
        sc = set(a.get("scope") or [])
        if rs and sc and not (sc & rs):
            continue
        cand.append(e)
    if not cand:
        return []
    docs = []
    for e in cand:
        a = e.get("attributes") or {}
        docs.append(toks(e.get("content", "")) + 2 * toks(a.get("canonical_name") or "")
                    + 2 * toks(" ".join(a.get("aliases") or [])))
    n = len(docs)
    df = {}
    for d in docs:
        for w in set(d):
            df[w] = df.get(w, 0) + 1
    avg = sum(len(d) for d in docs) / n or 1
    vocab = set()
    for d in docs:
        vocab |= set(d)
    qs = set(q)
    scored = []
    for k, e in enumerate(cand):
        d = docs[k]
        tf = {}
        for w in d:
            tf[w] = tf.get(w, 0) + 1
        bm = 0.0
        for w in qs:
            m = mt(w, vocab)
            if m and m in tf:
                idf = math.log(1 + (n - df.get(m, 0) + 0.5) / (df.get(m, 0) + 0.5))
                bm += idf * tf[m] * 2.2 / (tf[m] + 1.2 * (0.25 + 0.75 * len(d) / avg))
        a = e.get("attributes") or {}
        concept = sum(1 for w in qs if mt(w, set(toks(a.get("canonical_name") or ""))))
        for al in (a.get("aliases") or []):
            at = toks(al)
            if not at:
                continue
            digits = [t for t in at if t.isdigit()]
            if digits:
                if any(t in qs for t in digits) and any(mt(w, set(at)) for w in qs):
                    concept += 1
            elif any(mt(w, set(at)) for w in qs):
                concept += 1
        scored.append((bm, concept, e.get("id")))
    scored.sort(key=lambda x: (-x[0], -x[1]))
    if scored[0][1] > 0 and scored[0][0] >= 1.0:
        return [x[2] for x in scored[:10]]
    if any(x in low for x in LOC):
        hits = [e.get("id") for e in cand if MOVE.search(e.get("content") or "")]
        if hits:
            return hits[:10]
    return []


def main():
    ind = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    outd = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    for f in sorted(os.listdir(ind)):
        if not f.endswith(".in"):
            continue
        cid = f[:-3]
        with open(os.path.join(ind, f), "r", encoding="utf-8") as fh:
            case = json.load(fh)
        with open(os.path.join(outd, cid + ".out"), "w", encoding="utf-8") as fh:
            json.dump(answer(case), fh)


main()