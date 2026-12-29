import { createTwoFilesPatch } from "diff";
export type Level = "high" | "medium" | "low";
export type Rule = {
  severity: Level;
  category: string;
  title: string;
  detail: string;
  advice: string;
};
export type Patch = { start: number; before: string[]; after: string[] };
export type Issue = Rule & {
  rule: string;
  line: number;
  patch: Patch | null;
  evidence: string;
};
export type Report = {
  score: number | null;
  aiStatus?: string;
  hasProblem?: boolean;
  observations?: { line: number; title: string; detail: string }[];
  tests?: { input: string; expected: string; trace: string }[];
  duration: number;
  engine: "local" | "hybrid";
  issues: Issue[];
  functions: {
    name: string;
    line: number;
    lines: number;
    branches: number;
    depth: number;
  }[];
  metrics: {
    lines: number;
    functions: number;
    branches: number;
    loops: number;
    depth: number;
  };
  summary?: string;
  complexity?: string;
  notice?: string;
  truncated: boolean;
};
export type Config = {
  languages: Record<string, [string, string]>;
  ai: boolean;
  rules: Record<string, Rule>;
  weights: Record<Level, number>;
};
export type Solution = {
  code: string;
  explanation: string;
  time: string;
  space: string;
  test: string;
};
export type Snapshot = { code: string; report: Report; solution?: Solution };
export type Doc = {
  id: number;
  name: string;
  lang: string;
  code: string;
  problem?: string;
  origin?: { id: number; name: string; solution?: Solution; text: string };
  auto?: boolean;
  base?: Snapshot;
  latest?: Snapshot;
};
export const levels: Level[] = ["high", "medium", "low"];
let id = 0;
export function doc(name: string, lang: string, code = ""): Doc {
  return { id: ++id, name, lang, code };
}
export const examples = [
  doc(
    "orders.py",
    "python",
    `import json
from datetime import datetime


def process_order(items, discounts=[]):
    if items == None:
        return None

    subtotal = sum([item["price"] for item in items])

    # Apply a discount on larger orders
    if subtotal >= 100:
        discounts.append(0.10)

    total = subtotal * (1 - sum(discounts))
    return {
        "total": round(total, 2),
        "created_at": datetime.now().isoformat()
    }


def load_orders(path):
    try:
        with open(path) as file:
            return json.load(file)
    except:
        return []`,
  ),
  doc(
    "validate.js",
    "javascript",
    `export function validateOrder(order) {
  var errors = [];

  if (order.status == "draft") {
    errors.push("Order is still a draft");
  }

  if (order.total = 0) {
    errors.push("Missing total");
  }

  debugger;
  return errors;
}`,
  ),
  doc(
    "inventory.cpp",
    "cpp",
    `#include <vector>
#include <numeric>

double averageStock(const std::vector<int>& stock) {
    int total = std::accumulate(stock.begin(), stock.end(), 0);
    return total / 0;
    return total / stock.size();
}

bool isAvailable(int quantity) {
    if (quantity = 0) {
        return false;
    }
    return true;
}`,
  ),
];
export function updated(code: string, p: Patch) {
  const lines = code.split("\n");
  if (p.before.some((s, i) => s !== lines[p.start - 1 + i]))
    throw Error("Source has changed. Review it again.");
  lines.splice(p.start - 1, p.before.length, ...p.after);
  return lines.join("\n");
}
export function delta(before: Issue[], after: Issue[]) {
  const remaining = before.slice(),
    added: Issue[] = [];
  for (const i of after) {
    const n = remaining.findIndex(
      (b) => b.rule === i.rule && b.evidence.trim() === i.evidence.trim(),
    );
    if (n < 0) added.push(i);
    else remaining.splice(n, 1);
  }
  return { resolved: remaining, added };
}
export function patchFile(d: Doc) {
  return createTwoFilesPatch(
    "a/" + d.name,
    "b/" + d.name,
    d.base!.code,
    d.code,
    undefined,
    undefined,
    { context: 3 },
  );
}
// A clean static scan does not verify that the program solves its task.
export function displayFlags(r: Report) {
  return (
    r.score !== null &&
    (r.issues.length === 0 ||
      (r.engine === "hybrid" && r.hasProblem === false) ||
      (r.engine === "local" && !!r.aiStatus))
  );
}
export function reviewLabel(r: Report) {
  if (r.score === null) return "Syntax error";
  if (displayFlags(r))
    return r.issues.length + (r.issues.length === 1 ? " flag" : " flags");
  return r.score + "/100";
}
export function download(name: string, text: string) {
  const url = URL.createObjectURL(
    new Blob([text], { type: "text/plain;charset=utf-8" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}
export function markdown(d: Doc, r: Report) {
  const safe = (s: string) =>
    s.replace(/[\\\x60*_[\]<>!#|~]/g, "\\$&").replace(/[\n\r]/g, " ");
  return [
    "# CodeLens review · " + safe(d.name),
    (r.score === null || displayFlags(r)
      ? reviewLabel(r)
      : "Static review score " + reviewLabel(r)) +
      " · " +
      r.engine +
      " · " +
      r.metrics.lines +
      " lines · No tests executed",
    ...(r.tests || []).map(
      (t) =>
        "Proposed case (unexecuted) — " +
        safe(t.input) +
        " → " +
        safe(t.expected) +
        " · " +
        safe(t.trace),
    ),
    ...(r.observations || []).map(
      (o) =>
        "Unscored note at line " +
        o.line +
        " · " +
        safe(o.title) +
        " — " +
        safe(o.detail),
    ),
    r.notice || "",
    r.truncated ? "Only the first 100 findings are shown." : "",
    safe(r.summary || ""),
    safe(r.complexity || ""),
    ...r.issues.flatMap((i) => [
      `## ` +
        i.severity +
        " · " +
        i.rule +
        " · L" +
        i.line +
        " · " +
        safe(i.title),
      safe(i.detail),
      safe(i.advice),
    ]),
  ]
    .filter(Boolean)
    .join("\n\n");
}
export async function requestReview(
  d: Doc,
  ai: boolean,
  signal: AbortSignal,
): Promise<Report> {
  const response = await fetch("/api/review", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      language: d.lang,
      filename: d.name,
      code: d.code,
      ai,
      problem: ai ? d.problem || "" : "",
    }),
    signal,
  });
  if (!response.ok)
    throw Error((await response.json()).detail || "Review failed.");
  return response.json();
}
