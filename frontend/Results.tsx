import { diffArrays } from "diff";
import { useState, useEffect, useRef } from "react";
import {
  Check,
  ChevronDown,
  TriangleAlert,
  CircleAlert,
  Info,
  ArrowDownToLine,
  ListFilter,
  LoaderCircle,
  ScanLine,
  CheckCheck,
  WandSparkles,
  FileDiff,
  Clock3,
  Undo2,
  Sparkles,
  ArrowLeft,
} from "lucide-react";
import {
  delta,
  levels,
  patchFile,
  download,
  markdown,
  displayFlags,
  type Report,
  type Doc,
  type Issue,
  type Level,
} from "./data";
const icons = { high: CircleAlert, medium: TriangleAlert, low: Info };
function Finding({
  issue: i,
  open,
  choose,
  apply,
}: {
  issue: Issue;
  open: boolean;
  choose: () => void;
  apply: () => void;
}) {
  const Icon = icons[i.severity],
    p = i.patch;
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    if (open && ref.current) {
      const a = ref.current.getBoundingClientRect(),
        parent = ref.current.parentElement!,
        b = parent.getBoundingClientRect();
      if (a.top < b.top || a.bottom > b.bottom)
        parent.scrollTop += a.top - b.top - 14;
    }
  }, [open]);
  return (
    <article
      ref={ref}
      className={"finding " + i.severity + (open ? " open" : "")}
    >
      <button className="summary" aria-expanded={open} onClick={choose}>
        <Icon className="level" size={18} />
        <span className="title">{i.title}</span>
        <span className="lineTag">L{i.line}</span>
        <ChevronDown size={15} className="chev" />
      </button>
      {open && (
        <div className="body">
          <div className="meta">
            <b className="level">{i.severity}</b>
            <i />
            {i.category}
            <i />
            <code>{i.rule}</code>
          </div>
          <p>{i.detail}</p>
          {p ? (
            <>
              <div className="patch" aria-label="Proposed change">
                {diffArrays(p.before, p.after).map((part, n) =>
                  part.value.map((line, j) => (
                    <div
                      key={n + "-" + j}
                      className={
                        part.added ? "plus" : part.removed ? "minus" : ""
                      }
                    >
                      <b>{part.added ? "+" : part.removed ? "−" : " "}</b>
                      {line || " "}
                    </div>
                  )),
                )}
              </div>
              <button className="fix" onClick={apply}>
                <WandSparkles size={14} />
                Apply fix
              </button>
            </>
          ) : (
            <p className="advice">
              <strong>Suggestion</strong> {i.advice}
            </p>
          )}
        </div>
      )}
    </article>
  );
}
function Changes({
  file,
  report,
  reset,
}: {
  file: Doc;
  report?: Report;
  reset: () => void;
}) {
  const base = file.base;
  if (!base || base.code === file.code)
    return (
      <div className="empty">
        <FileDiff /> <strong>No changes yet</strong>
        <span>
          Review the original file, then make an edit or apply a fix to see the
          diff.
        </span>
      </div>
    );
  const diff = patchFile(file).split("\n").slice(2);
  const local = (items: Issue[]) => items.filter((i) => i.rule !== "AI");
  const stats =
    report && delta(local(base.report.issues), local(report.issues));
  return (
    <div className="inner">
      {stats && (
        <>
          <h3>
            {stats.resolved.length} resolved · {stats.added.length} new
          </h3>
          {stats.resolved.map((i, j) => (
            <p key={j} className="resolved">
              <CheckCheck size={16} /> {i.title}
            </p>
          ))}
          {stats.added.map((i, j) => (
            <p key={j}>+ {i.title}</p>
          ))}
        </>
      )}
      <p>
        {file.origin
          ? "Local findings compared with the original snapshot."
          : "Local findings compared with the first review of this file."}
      </p>
      <div className="patch">
        {diff.map((s, j) => (
          <div
            key={j}
            className={
              s.startsWith("+") ? "plus" : s.startsWith("-") ? "minus" : ""
            }
          >
            {s}
          </div>
        ))}
      </div>
      <button className="secondary" onClick={reset}>
        <Undo2 />
        Restore original
      </button>
    </div>
  );
}
type Props = {
  backToSource?: () => void;
  solutionPanel?: React.ReactNode;
  retry: () => void;
  goTo: (line: number) => void;
  file: Doc;
  report?: Report;
  selected?: Issue;
  busy: boolean;
  select: (i?: Issue) => void;
  apply: (i: Issue) => void;
  reset: () => void;
  undo: () => void;
  tab: string;
  setTab: (s: string) => void;
};
export default function Results({
  solutionPanel,
  backToSource,
  retry,
  goTo,
  file,
  report: r,
  selected,
  busy,
  select,
  apply,
  reset,
  undo,
  tab,
  setTab,
}: Props) {
  const [filter, setFilter] = useState<Level | "all">("all");
  const [menu, show] = useState("");
  useEffect(() => {
    setFilter("all");
  }, [r]);
  useEffect(() => {
    if (selected) setFilter("all");
  }, [selected]);
  const issues = r?.issues || [];
  const filtered = issues.filter(
    (i) => filter === "all" || i.severity === filter,
  );
  const origin = file.origin?.text === file.code ? file.origin : undefined;
  const unscoped = r?.engine === "hybrid" && r.hasProblem === false;
  const flagCount = !!r && r.score !== null && (!!origin || displayFlags(r));
  const base = file.base;
  const changed = base && file.code !== base.code;
  const diff =
    changed &&
    r &&
    r.score !== null &&
    base.report.score !== null &&
    r.engine === base.report.engine
      ? r.score - base.report.score
      : 0;
  function heading() {
    if (!r)
      return busy
        ? "Reviewing…"
        : file.latest
          ? "Code changed"
          : "Ready to review";
    if (r.score === null) return "Check syntax";
    if (origin?.solution) return "Solution checks";
    if (unscoped) return "Code observations";
    if (!issues.length) return "No issues flagged";
    if (flagCount)
      return r.engine === "local" ? "Local checks" : "Review findings";
    return issues.some((i) => i.severity === "high")
      ? "High priority"
      : "Review score";
  }
  const color =
    r &&
    (r.score === null ||
      r.score < 50 ||
      issues.some((i) => i.severity === "high"))
      ? "var(--red)"
      : r && r.score !== null && r.score < 70
        ? "var(--amber)"
        : "var(--accent)";
  return (
    <section className="panel results" aria-label="Review results">
      <div className="overview" aria-live="polite">
        <div className="ring">
          <svg viewBox="0 0 88 88" aria-hidden>
            <circle
              cx="44"
              cy="44"
              r="39"
              stroke="var(--line)"
              strokeWidth="6"
              fill="none"
            />
            <circle
              cx="44"
              cy="44"
              r="39"
              fill="none"
              stroke={flagCount && !issues.length ? "var(--line)" : color}
              strokeWidth="6"
              pathLength="100"
              strokeDasharray={(flagCount ? 100 : r?.score || 0) + " 100"}
              strokeLinecap="round"
              transform="rotate(-90 44 44)"
            />
          </svg>
          <strong>{flagCount ? issues.length : (r?.score ?? "–")}</strong>
          <small>
            {flagCount
              ? issues.length === 1
                ? "flag"
                : "flags"
              : r?.score === null
                ? "unscored"
                : "/ 100"}
          </small>
        </div>
        <div className="reportInfo">
          <div className="heading">
            {heading()}
            {r && !flagCount && (
              <span
                className="scoreHint"
                tabIndex={0}
                aria-label="Scoring method"
              >
                <Info size={14} />
                <span>
                  Start at 100. Each high finding costs 10 points, medium 5 and
                  low 2. This heuristic only covers detected issues.
                </span>
              </span>
            )}
            {!flagCount && diff !== 0 && (
              <small className={diff > 0 ? "good" : "bad"}>
                {diff > 0 ? "+" : ""}
                {diff}
              </small>
            )}
          </div>
          {r && (
            <div className="scope">
              {unscoped
                ? "Local flags · Gemini notes are unscored"
                : (r.engine === "hybrid" ? "Local + Gemini" : "Local checks") +
                  " · correctness unverified"}
            </div>
          )}
          {r ? (
            <div className="levels">
              {levels.map((l) => (
                <button
                  className={l + " " + (filter === l ? "active" : "")}
                  key={l}
                  onClick={() => {
                    setTab("Findings");
                    setFilter(filter === l ? "all" : l);
                  }}
                >
                  <i />
                  {issues.filter((i) => i.severity === l).length} {l}
                </button>
              ))}
            </div>
          ) : (
            <span className="muted">
              {busy ? "Checking your source…" : "Run a review to see findings."}
            </span>
          )}
        </div>
        <div className="pop">
          <button
            className="icon export"
            title="Export results"
            aria-label="Export results"
            onClick={() => show("export")}
          >
            <ArrowDownToLine />
          </button>
          {menu === "export" && (
            <>
              <button
                className="cover"
                aria-label="Dismiss"
                onClick={() => show("")}
              />
              <div className="menu">
                {r && (
                  <>
                    {file.latest?.solution?.code && (
                      <button
                        onClick={() => {
                          download(
                            "fix-" + file.name,
                            file.latest!.solution!.code,
                          );
                          show("");
                        }}
                      >
                        Download solution
                      </button>
                    )}
                    <button
                      onClick={() => {
                        download(file.name + ".md", markdown(file, r));
                        show("");
                      }}
                    >
                      Markdown report
                    </button>
                    <button
                      onClick={() => {
                        download(
                          file.name + ".json",
                          JSON.stringify(r, null, 2),
                        );
                        show("");
                      }}
                    >
                      JSON report
                    </button>
                  </>
                )}
                {changed && (
                  <button
                    onClick={() => {
                      download(file.name + ".patch", patchFile(file));
                      show("");
                    }}
                  >
                    Unified diff
                  </button>
                )}
                <button
                  onClick={() => {
                    download(file.name, file.code);
                    show("");
                  }}
                >
                  Source file
                </button>
              </div>
            </>
          )}
        </div>
      </div>
      <div className="tabs">
        {["Findings", "Metrics", "Changes"].map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={tab === t ? "current" : ""}
          >
            {t}
            {t === "Findings" && r && <b>{issues.length}</b>}
            {t === "Changes" && changed && <i />}
          </button>
        ))}
        <div className="spacer" />
        {tab === "Findings" && (
          <div className="pop">
            <button
              className={"icon " + (filter === "all" ? "" : "on")}
              title="Filter findings"
              aria-label="Filter findings"
              onClick={() => show("filter")}
            >
              <ListFilter />
            </button>
            {menu === "filter" && (
              <>
                <button
                  className="cover"
                  aria-label="Dismiss"
                  onClick={() => show("")}
                />
                <div className="menu">
                  {(["all", ...levels] as const).map((l) => (
                    <button
                      key={l}
                      onClick={() => {
                        setFilter(l);
                        show("");
                      }}
                    >
                      {l === "all" ? "All severities" : l}
                      {filter === l && <Check />}
                    </button>
                  ))}
                </div>
              </>
            )}
          </div>
        )}
      </div>
      {r?.notice && (
        <div className="notice" role="status">
          {r.notice}{" "}
          {r.aiStatus &&
            [
              "timeout",
              "network",
              "connection",
              "service",
              "format",
              "quota",
            ].includes(r.aiStatus) && (
              <button disabled={busy} onClick={retry}>
                Retry review
              </button>
            )}
        </div>
      )}
      {busy && r?.aiStatus === "pending" && (
        <div className="waiting" role="status">
          <LoaderCircle size={14} className="spin" />
          Local review ready · Waiting for Gemini…
        </div>
      )}
      {r?.truncated && (
        <div className="notice">Showing a maximum of 100 findings.</div>
      )}
      <div className="scroll" key={file.id + tab + filter + (r?.engine || "")}>
        {tab === "Findings" && origin && (
          <div className="originCard">
            <strong>
              <Sparkles size={16} />
              {origin.solution ? "Suggested solution" : "Formatted copy"}
            </strong>
            <p>
              {origin.solution?.explanation ||
                "CodeLens adjusted spacing and line breaks. The source tokens match the original."}
            </p>
            {origin.solution && (
              <>
                <dl>
                  <div>
                    <dt>Time</dt>
                    <dd>{origin.solution.time}</dd>
                  </div>
                  <div>
                    <dt>Space</dt>
                    <dd>{origin.solution.space}</dd>
                  </div>
                </dl>
                <h3>Test to try</h3>
                <p>{origin.solution.test}</p>
                <small>Suggested by Gemini. This test has not been run.</small>
              </>
            )}
            <div className="originActions">
              {backToSource && (
                <button onClick={backToSource} title={origin.name}>
                  <ArrowLeft size={14} />
                  Back to original
                </button>
              )}
              {changed && (
                <button onClick={() => setTab("Changes")}>
                  <FileDiff size={14} />
                  Compare changes
                </button>
              )}
            </div>
          </div>
        )}
        {tab === "Findings" && solutionPanel}
        {tab === "Findings" && r?.summary && (
          <div className="interpretation">
            <strong>{unscoped ? "Gemini notes" : "Gemini analysis"}</strong>
            {unscoped && (
              <div className="contextNote">
                No problem was supplied for this review. Check any assumptions
                before using these notes.
              </div>
            )}
            <p>{r.summary}</p>
            <p>{r.complexity}</p>
            {!!r.observations?.length && (
              <details>
                <summary>Points to check ({r.observations.length})</summary>
                {r.observations.map((item, j) => (
                  <div key={j}>
                    <button
                      className="noteLine"
                      onClick={() => goTo(item.line)}
                    >
                      L{item.line} · {item.title}
                    </button>
                    <p>{item.detail}</p>
                  </div>
                ))}
              </details>
            )}
            {!!r.tests?.length && (
              <details>
                <summary>
                  Suggested tests · {r.tests.length} · not executed
                </summary>
                {r.tests.map((t, i) => (
                  <div key={i}>
                    <code>
                      {t.input} → {t.expected}
                    </code>
                    <p>{t.trace}</p>
                  </div>
                ))}
              </details>
            )}
          </div>
        )}
        {busy && !r ? (
          <div className="empty">
            <LoaderCircle className="spin" />
            Checking {file.name}…
          </div>
        ) : tab === "Changes" ? (
          <Changes file={file} report={r} reset={reset} />
        ) : !r ? (
          <div className="empty">
            <ScanLine />
            <strong>
              {file.latest ? "Review your changes" : "Ready for code"}
            </strong>
            Use Review code or Ctrl + Enter.
          </div>
        ) : tab === "Metrics" ? (
          <div className="inner">
            <h3>File structure</h3>
            {Object.entries(r.metrics).map(([k, v]) => (
              <div className="metric" key={k}>
                <span>{k === "depth" ? "Max control nesting" : k}</span>
                <code>{v}</code>
              </div>
            ))}
            <p>
              Counts come from the syntax tree. Branches include loops. Nesting
              resets at a function boundary.
            </p>
            {r.functions.length > 0 && (
              <>
                <h3>Function breakdown</h3>
                <p>
                  Up to 20 functions ranked by branch count. Select one to jump
                  to its definition.
                </p>
                {r.functions.map((f, i) => (
                  <button
                    key={i}
                    className="functionRow"
                    onClick={() => goTo(f.line)}
                  >
                    <code>{f.name}</code>
                    <span className="lineTag">L{f.line}</span>
                    <div className="spacer" />
                    <small>
                      {f.branches} {f.branches === 1 ? "branch" : "branches"} ·
                      depth {f.depth}
                    </small>
                  </button>
                ))}
              </>
            )}
            {r.summary && (
              <>
                <h3>Gemini review</h3>
                <p>{r.summary}</p>
                <h3>Complexity estimate</h3>
                <p>{r.complexity}</p>
              </>
            )}
          </div>
        ) : filtered.length ? (
          filtered.map((i, j) => (
            <Finding
              key={i.rule + "-" + j}
              issue={i}
              open={selected === i}
              choose={() => select(selected === i ? undefined : i)}
              apply={() => apply(i)}
            />
          ))
        ) : !issues.length && (origin || unscoped || !!r.summary) ? (
          <div className="checkSummary">
            <CheckCheck size={18} />{" "}
            {r.engine === "hybrid" && !unscoped
              ? "No scored findings."
              : "No local flags."}{" "}
            Verify behavior with tests.
          </div>
        ) : (
          <div className="empty">
            <CheckCheck />
            <strong>
              {issues.length ? "No matching findings" : "No findings"}
            </strong>
            {issues.length ? (
              <button className="secondary" onClick={() => setFilter("all")}>
                Clear filter
              </button>
            ) : (
              "No enabled checks flagged this file. Run your tests to verify its behavior."
            )}
          </div>
        )}
      </div>
      <div className="foot">
        {r && (
          <>
            <Clock3 size={13} />
            {r.duration} ms <i />{" "}
            {r.engine === "local" ? "Local analysis" : "Local + Gemini"}
          </>
        )}
        <div className="spacer" />
        {changed && (
          <button onClick={undo}>
            <Undo2 size={14} />
            Undo
          </button>
        )}
      </div>
    </section>
  );
}
