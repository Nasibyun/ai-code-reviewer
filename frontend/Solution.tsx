import { useEffect, useRef, useState } from "react";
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

type Props = {
  file: Doc;
  snapshot: Snapshot;
  save: (solution: Solution) => void;
  open: (code: string) => void;
};

export default function SolutionPanel({ file, snapshot, save, open }: Props) {
  const pending = useRef<AbortController | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState(true);
  const [copyStatus, setCopyStatus] = useState("");
  const { solution, report } = snapshot;
  useEffect(() => () => pending.current?.abort(), [snapshot]);

  function cancel() {
    pending.current?.abort();
    pending.current = null;
    setLoading(false);
  }
  async function ask() {
    if (pending.current || solution) return;
    const controller = new AbortController();
    pending.current = controller;
    setLoading(true);
    setError("");
    const review = [
      report.summary,
      report.complexity,
      ...report.issues
        .slice(0, 8)
        .map((i) => "Line " + i.line + " " + i.title + " — " + i.advice),
    ]
      .join("\n")
      .slice(0, 5000);
    try {
      const response = await fetch("/api/solution", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ai: true,
          language: file.lang,
          filename: file.name,
          problem: file.problem || "",
          code: snapshot.code,
          review,
        }),
        signal: controller.signal,
      });
      const body = await response.json();
      if (controller.signal.aborted) return;
      if (!response.ok || typeof body?.code !== "string") {
        setError(
          typeof body?.detail === "string"
            ? body.detail
            : "Could not generate a solution.",
        );
        return;
      }
      save(body);
    } catch {
      if (!controller.signal.aborted)
        setError(
          "The solution request was interrupted. Your review is still available.",
        );
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        setLoading(false);
      }
    }
  }

  if (!solution)
    return (
      <div className="askSolution">
        {loading ? (
          <div className="solutionRow">
            <span role="status">
              <LoaderCircle size={15} className="spin" />
              Generating solution…
            </span>
            <button onClick={cancel}>Cancel</button>
          </div>
        ) : (
          <>
            <button className="solutionButton" onClick={ask}>
              <Sparkles size={15} />
              {error ? "Retry solution" : "Show better solution"}
            </button>
            {error ? (
              <p role="alert">{error}</p>
            ) : (
              <small>
                Sends the code, review and any problem statement to Gemini.
              </small>
            )}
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
    <section className="solutionCard" aria-label="Suggested solution">
      <button
        className="solutionTitle"
        aria-expanded={expanded}
        onClick={() => setExpanded(!expanded)}
      >
        <Sparkles size={16} />
        {solution.code ? "Suggested solution" : "No change proposed"}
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
          {solution.code && (
            <>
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
            </>
          )}
          <strong>Test to try</strong>
          <p>{solution.test}</p>
          <small>
            {solution.code ? "Syntax checked by CodeLens. " : ""}No tests were
            run.
          </small>
        </>
      )}
    </section>
  );
}
