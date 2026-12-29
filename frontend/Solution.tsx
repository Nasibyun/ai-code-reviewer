import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  Check,
  ChevronDown,
  Copy,
  FilePlus2,
  LoaderCircle,
  Sparkles,
} from "lucide-react";
import { ReadOnlyCode } from "./Editor";
import type { Doc, Snapshot, Solution } from "./data";

type RequestState = {
  snapshot: Snapshot;
  goal: string;
  error?: string;
  controller?: AbortController;
};

type SaveSolution = (
  file: Doc,
  snapshot: Snapshot,
  solution: Solution,
  goal: string,
) => void;

// Requests belong to a reviewed file, even when its results panel is unmounted.
export function useSolutionRequests(
  files: Doc[],
  enabled: boolean,
  save: SaveSolution,
) {
  const active = useRef(new Map<number, RequestState>());
  const [, refresh] = useState(0);

  useEffect(() => {
    const requests = active.current;
    return () => {
      for (const job of requests.values()) job.controller?.abort();
      requests.clear();
    };
  }, []);

  useLayoutEffect(() => {
    for (const [id, job] of active.current) {
      if (
        !enabled ||
        !files.some(
          (f) =>
            f.id === id &&
            f.latest === job.snapshot &&
            f.code === job.snapshot.code,
        )
      ) {
        job.controller?.abort();
        active.current.delete(id);
      }
    }
  }, [files, enabled]);

  function set(id: number, job?: RequestState) {
    if (job) active.current.set(id, job);
    else active.current.delete(id);
    refresh((v) => v + 1);
  }

  function cancel(id: number) {
    const job = active.current.get(id);
    if (!job) return;
    job.controller?.abort();
    set(id, { snapshot: job.snapshot, goal: job.goal });
  }

  async function ask(file: Doc, snapshot: Snapshot, goal: string) {
    const { id } = file;
    if (!enabled || !goal || active.current.get(id)?.controller) return;
    const controller = new AbortController();
    set(id, { snapshot, goal, controller });
    const { report } = snapshot;
    const review =
      report.engine === "local"
        ? "Only local checks ran. Check the original code independently against the supplied goal."
        : report.hasProblem === false || goal !== file.problem
          ? "Re-evaluate the source independently against the newly supplied goal."
          : [
              report.summary,
              report.complexity,
              ...report.issues
                .slice(0, 8)
                .map(
                  (i) => "Line " + i.line + " " + i.title + " — " + i.advice,
                ),
            ]
              .join("\n")
              .trim()
              .slice(0, 5000) || "Assess the source against the supplied goal.";
    const timeout = window.setTimeout(() => {
      if (controller.signal.aborted) return;
      controller.abort();
      set(id, {
        snapshot,
        goal,
        error:
          "The solution request timed out. Try again or submit a smaller function.",
      });
    }, 55000);
    try {
      const response = await fetch("/api/solution", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ai: true,
          language: file.lang,
          filename: file.name,
          problem: goal,
          code: snapshot.code,
          review,
        }),
        signal: controller.signal,
      });
      const body = await response.json().catch(() => null);
      if (controller.signal.aborted) return;
      if (!response.ok || typeof body?.code !== "string") {
        set(id, {
          snapshot,
          goal,
          error:
            typeof body?.detail === "string"
              ? body.detail
              : "Could not generate a solution (HTTP " + response.status + ").",
        });
      } else if (
        !body.code.trim() ||
        body.code.trim() === snapshot.code.trim()
      ) {
        set(id, {
          snapshot,
          goal,
          error:
            "No different implementation was returned. " +
            (typeof body.explanation === "string"
              ? body.explanation
              : "Try a more specific goal."),
        });
      } else {
        set(id);
        save(file, snapshot, body, goal);
      }
    } catch {
      if (!controller.signal.aborted)
        set(id, {
          snapshot,
          goal,
          error:
            "The solution request was interrupted. Your review is still available.",
        });
    } finally {
      window.clearTimeout(timeout);
    }
  }

  return {
    ask,
    cancel,
    state(file: Doc) {
      const job = active.current.get(file.id);
      return job?.snapshot === file.latest ? job : undefined;
    },
  };
}

type Props = {
  file: Doc;
  snapshot: Snapshot;
  requests: ReturnType<typeof useSolutionRequests>;
  open: (code: string) => void;
};

export default function SolutionPanel({
  file,
  snapshot,
  requests,
  open,
}: Props) {
  const job = requests.state(file);
  const [clarify, setClarify] = useState(false);
  const [goal, setGoal] = useState(job?.goal || file.problem || "");
  const [expanded, setExpanded] = useState(true);
  const [copyStatus, setCopyStatus] = useState("");
  const { solution } = snapshot;
  const card = useRef<HTMLElement>(null);
  const loading = !!job?.controller;
  const error = job?.error;
  const wasLoading = useRef(loading);
  useEffect(() => {
    if (solution && wasLoading.current)
      card.current?.scrollIntoView({ block: "start" });
    wasLoading.current = loading;
  }, [solution, loading]);

  function ask() {
    if (!goal.trim()) {
      setClarify(true);
      return;
    }
    setClarify(false);
    void requests.ask(file, snapshot, goal.trim());
  }

  if (!solution?.code)
    return (
      <div className="askSolution">
        {loading ? (
          <div className="solutionRow">
            <span role="status">
              <LoaderCircle size={15} className="spin" />
              Generating solution…
            </span>
            <button onClick={() => requests.cancel(file.id)}>Cancel</button>
          </div>
        ) : clarify ? (
          <div className="clarify">
            <label htmlFor="goal">What should this code do?</label>
            <p>
              Include any required constants and a sample input with its
              expected output.
            </p>
            <textarea
              autoFocus
              id="goal"
              maxLength={5000}
              rows={4}
              value={goal}
              placeholder="Describe the task, constraints or a failing test…"
              onChange={(e) => setGoal(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
                  e.stopPropagation();
                  e.preventDefault();
                  ask();
                }
              }}
            />
            <div className="solutionRow">
              <button className="primary" disabled={!goal.trim()} onClick={ask}>
                <Sparkles size={15} />
                Generate solution
              </button>
              <button
                onClick={() => {
                  setClarify(false);
                  setGoal(job?.goal || file.problem || "");
                }}
              >
                Cancel
              </button>
            </div>
            <small>Sends your code and goal to Gemini.</small>
          </div>
        ) : (
          <>
            {error && <p role="alert">{error}</p>}
            <div className="solutionRow">
              <button className="solutionButton" onClick={ask}>
                <Sparkles size={15} />
                {error ? "Retry solution" : "Show better solution"}
              </button>
              {!!goal && (
                <button className="editGoal" onClick={() => setClarify(true)}>
                  Edit goal
                </button>
              )}
            </div>
            <small>
              {goal
                ? "Sends your code and goal to Gemini."
                : "Add the goal in the next step so Gemini can target your problem."}
            </small>
          </>
        )}
      </div>
    );

  async function copy(code: string) {
    try {
      await navigator.clipboard.writeText(code);
      setCopyStatus("Copied");
    } catch {
      setCopyStatus("Select the code and copy it manually.");
    }
  }
  return (
    <section
      ref={card}
      className="solutionCard"
      aria-label="Suggested solution"
    >
      <button
        className="solutionTitle"
        aria-expanded={expanded}
        onClick={() => setExpanded(!expanded)}
      >
        <Sparkles size={16} />
        Suggested solution
        <div className="spacer" />
        <ChevronDown size={16} />
      </button>
      {expanded && (
        <>
          <p>{solution.explanation}</p>
          <dl>
            {[
              ["Time", solution.time],
              ["Space", solution.space],
            ].map(([title, value]) => (
              <div key={title}>
                <dt>{title}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          <div className="solutionBar">
            <button onClick={() => open(solution.code)}>
              <FilePlus2 size={14} />
              Open in new tab
            </button>
            <button
              aria-label="Copy suggested code"
              onClick={() => copy(solution.code)}
            >
              {copyStatus === "Copied" ? (
                <Check size={14} />
              ) : (
                <Copy size={14} />
              )}
              {copyStatus === "Copied" ? "Copied" : "Copy code"}
            </button>
          </div>
          {copyStatus && copyStatus !== "Copied" && (
            <p role="status">{copyStatus}</p>
          )}
          <ReadOnlyCode code={solution.code} lang={file.lang} />
          <strong>Test to try</strong>
          <p>{solution.test}</p>
          <small>Syntax checked by CodeLens. No tests were run.</small>
        </>
      )}
    </section>
  );
}
