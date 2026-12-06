// A small, deterministic "codebase": functions grouped by file, joined by calls.
// The repair story always happens to pages.paginate (the same example the site uses).

export type GNode = {
  p: [number, number, number];
  from: [number, number, number]; // where it flies in from
  cluster: number;
  file: string;
  fn: string;
  r: number;
  delay: number;
};

export type Graph = {
  nodes: GNode[];
  edges: [number, number][];
  bug: number;
  ranked: number[]; // retrieval top-5, bug first
  scores: number[];
};

const FILES: { file: string; fns: string[] }[] = [
  { file: "pages.py", fns: ["paginate", "page_count", "slice_page", "clamp_page", "has_next", "next_page", "prev_page", "page_range", "page_links", "offset_for", "last_page", "first_page", "per_page", "Page.__init__", "Page.items", "Page.total"] },
  { file: "views.py", fns: ["list_items", "show_item", "search_view", "render_list", "render_page", "export_csv", "item_detail", "filter_items", "sort_items", "breadcrumbs", "context", "not_found", "redirect_home", "View.dispatch", "View.get"] },
  { file: "utils.py", fns: ["chunked", "flatten", "slugify", "to_int", "clamp", "first", "unique", "group_by", "retry", "timed", "memoize", "parse_bool", "safe_div", "pairwise"] },
  { file: "models.py", fns: ["Item.save", "Item.delete", "Item.to_dict", "Item.from_row", "Query.where", "Query.order_by", "Query.limit", "Query.count", "Query.all", "Query.first", "Session.commit", "Session.rollback", "connect", "migrate"] },
  { file: "parser.py", fns: ["parse_range", "parse_query", "tokenize", "read_number", "read_word", "expect", "peek", "Parser.parse", "Parser.error", "parse_date", "parse_sort", "split_terms", "normalize"] },
  { file: "cache.py", fns: ["get", "put", "evict", "touch", "Cache.__init__", "Cache.size", "lru_key", "expire", "warm", "invalidate", "stats", "clear"] },
  { file: "auth.py", fns: ["login", "logout", "hash_password", "check_password", "issue_token", "verify_token", "require_user", "rate_limit", "Session.user", "csrf_token"] },
];

function rng(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function gauss(r: () => number) {
  return Math.sqrt(-2 * Math.log(r() + 1e-9)) * Math.cos(2 * Math.PI * r());
}

const dist = (a: number[], b: number[]) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

export function buildGraph(opts: { perFile?: number; seed?: number } = {}): Graph {
  const r = rng(opts.seed ?? 11);
  const perFile = opts.perFile ?? 99;
  const n = FILES.length;
  // Cluster centres on a fibonacci sphere.
  const centres = FILES.map((_, i) => {
    const y = 1 - ((i + 0.5) / n) * 2;
    const rad = Math.sqrt(1 - y * y);
    const th = i * 2.399963;
    return [Math.cos(th) * rad * 1.6, y * 1.3, Math.sin(th) * rad * 1.6];
  });
  const nodes: GNode[] = [];
  FILES.forEach((f, ci) => {
    f.fns.slice(0, perFile).forEach((fn, k) => {
      const c = centres[ci];
      const p: [number, number, number] = [c[0] + gauss(r) * 0.42, c[1] + gauss(r) * 0.38, c[2] + gauss(r) * 0.42];
      const dir = [r() - 0.5, r() - 0.5, r() - 0.5];
      const len = Math.hypot(dir[0], dir[1], dir[2]) || 1;
      const far = 7 + r() * 5;
      nodes.push({
        p,
        from: [(dir[0] / len) * far, (dir[1] / len) * far, (dir[2] / len) * far],
        cluster: ci,
        file: f.file,
        fn,
        r: k === 0 ? 0.062 : 0.026 + r() * 0.022,
        delay: r() * 0.45,
      });
    });
  });
  // Relax so nodes do not overlap.
  for (let it = 0; it < 30; it++) {
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        const a = nodes[i].p;
        const b = nodes[j].p;
        const d = dist(a, b);
        const min = 0.24;
        if (d < min && d > 1e-6) {
          const push = ((min - d) / d) * 0.5;
          for (let k = 0; k < 3; k++) {
            const delta = (a[k] - b[k]) * push;
            a[k] += delta;
            b[k] -= delta;
          }
        }
      }
    }
  }
  const edges: [number, number][] = [];
  const key = new Set<string>();
  const add = (a: number, b: number) => {
    if (a === b) return;
    const k = a < b ? `${a}-${b}` : `${b}-${a}`;
    if (key.has(k)) return;
    key.add(k);
    edges.push([a, b]);
  };
  // Within a file: each function calls its two nearest neighbours.
  nodes.forEach((nd, i) => {
    const near = nodes
      .map((m, j) => ({ j, d: m.cluster === nd.cluster && j !== i ? dist(nd.p, m.p) : Infinity }))
      .sort((x, y) => x.d - y.d)
      .slice(0, 2);
    near.forEach(({ j, d }) => d < Infinity && add(i, j));
  });
  // Across files: a few calls between close functions.
  for (let t = 0; t < 26; t++) {
    const i = Math.floor(r() * nodes.length);
    let best = -1;
    let bd = Infinity;
    nodes.forEach((m, j) => {
      if (m.cluster === nodes[i].cluster) return;
      const d = dist(nodes[i].p, m.p) * (0.7 + r() * 0.6);
      if (d < bd) {
        bd = d;
        best = j;
      }
    });
    if (best >= 0) add(i, best);
  }
  const find = (file: string, fn: string) => nodes.findIndex((x) => x.file === file && x.fn === fn);
  const bug = find("pages.py", "paginate");
  const ranked = [bug, find("pages.py", "page_count"), find("views.py", "list_items"), find("pages.py", "slice_page"), find("utils.py", "chunked")];
  ranked.slice(1).forEach((j) => add(bug, j));
  return { nodes, edges, bug, ranked, scores: [0.93, 0.71, 0.58, 0.44, 0.31] };
}

export const label = (n: GNode) => `${n.file.replace(".py", "")}.${n.fn}()`;
