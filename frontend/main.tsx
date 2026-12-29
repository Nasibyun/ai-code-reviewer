import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BookOpen,
  PanelsTopLeft,
  History,
  Sun,
  Moon,
  Settings2,
  FileUp,
  ScanLine,
  ChevronDown,
  Plus,
  Copy,
  Maximize2,
  Minimize2,
  X,
  WrapText,
  Check,
  LoaderCircle,
  FilePlus2,
  Search,
  Trash2,
  CodeXml,
  FileCode2,
  AlignLeft,
  ArrowUpRight,
} from "lucide-react";
import "@fontsource-variable/inter";
import "@fontsource-variable/jetbrains-mono";
import github from "simple-icons/icons/github.svg";
import python from "simple-icons/icons/python.svg";
import js from "simple-icons/icons/javascript.svg";
import cpp from "simple-icons/icons/cplusplus.svg";
import ts from "simple-icons/icons/typescript.svg";
import mark from "./mark.svg";
import {
  examples,
  doc,
  updated,
  requestReview,
  type Config,
  type Issue,
  type Doc,
  type Snapshot,
  type Solution,
} from "./data";
import { detectedLanguage } from "./detect";
import Editor from "./Editor";
import Results from "./Results";
import SolutionPanel, { useSolutionRequests } from "./Solution";
import "./theme.css";

function Logo({ lang }: { lang: string }) {
  const icon: Record<string, string> = {
    python,
    javascript: js,
    cpp,
    typescript: ts,
  };
  return icon[lang] ? (
    <span
      className={"logo " + lang}
      style={{ maskImage: "url(" + icon[lang] + ")" }}
    />
  ) : (
    <FileCode2 size={16} />
  );
}
type Past = {
  problem?: string;
  name: string;
  lang: string;
  time: number;
  snapshot: Snapshot;
};
const empty: Issue[] = [];
const pages = ["Workspace", "History", "Rule library"];
const nav = [PanelsTopLeft, History, BookOpen];
function App({ config }: { config: Config }) {
  const [problemDraft, setDraft] = useState("");
  const [files, setFiles] = useState<Doc[]>(examples);
  const [active, setActive] = useState(examples[0].id);
  const file = files.find((f) => f.id === active)!;
  const [selected, select] = useState<Issue>();
  const [formatting, setFormatting] = useState(false);
  const [busy, loading] = useState(false),
    [ai, useAI] = useState(false),
    [wrap, setWrap] = useState(window.innerWidth <= 650),
    [full, expand] = useState(false);
  const [theme, setTheme] = useState(
    localStorage.getItem("cl-theme") || "dark",
  );
  const [position, setPosition] = useState("Ln 1, Col 1");
  const [jump, setJump] = useState<{ line: number }>();
  const [tab, setTab] = useState("Findings"),
    [page, setPage] = useState(0);
  const [history, save] = useState<Past[]>([]);
  const [dialog, show] = useState(""),
    [query, search] = useState(""),
    [message, notify] = useState("");
  const input = useRef<HTMLInputElement>(null),
    modal = useRef<HTMLDialogElement>(null);
  const pending = useRef<AbortController | null>(null);
  const undoStack = useRef(new Map<number, string[]>());
  const canFormat = ["cpp", "c", "java"].includes(file.lang);
  const report =
    file.code === file.latest?.code ? file.latest?.report : undefined;
  const solutions = useSolutionRequests(
    files,
    ai,
    (source, snapshot, solution, goal) => {
      const latest = { ...snapshot, solution };
      setFiles((old) =>
        old.map((d) =>
          d.id === source.id &&
          d.latest === snapshot &&
          d.code === snapshot.code
            ? { ...d, problem: goal, latest }
            : d,
        ),
      );
      save((old) =>
        old.map((item) =>
          item.snapshot === snapshot
            ? { ...item, problem: goal, snapshot: latest }
            : item,
        ),
      );
    },
  );
  const issues = report?.issues || empty;
  const ext = (lang: string) => config.languages[lang][1].split(" ")[0];
  const findLang = (name: string) =>
    Object.keys(config.languages).find((l) =>
      config.languages[l][1]
        .split(" ")
        .includes(name.toLowerCase().split(".").pop()!),
    );
  function edit(id: number, values: Partial<Doc>) {
    setFiles((prev) =>
      prev.map((d) => (d.id === id ? { ...d, ...values } : d)),
    );
  }
  function cancel() {
    if (pending.current)
      setFiles((old) =>
        old.map((f) =>
          f.latest?.report.aiStatus === "pending"
            ? {
                ...f,
                latest: {
                  ...f.latest,
                  report: {
                    ...f.latest.report,
                    aiStatus: "cancelled",
                    notice: "Gemini review cancelled. Local findings only.",
                  },
                },
              }
            : f,
        ),
      );

    pending.current?.abort();
    pending.current = null;
    loading(false);
    setFormatting(false);
  }
  async function review(d: Doc, cloud = ai, reveal = false) {
    cancel();
    solutions.cancel(d.id);
    const detected = d.auto ? detectedLanguage(d.code) : undefined;
    if (detected && detected !== d.lang) {
      d = {
        ...d,
        lang: detected,
        name: d.name.replace(/\.[^.]+$/, "." + ext(detected)),
        latest: undefined,
        base: undefined,
      };
      edit(d.id, d);
      notify(
        "Detected " +
          config.languages[detected][0] +
          ". Change the language below the editor if needed.",
      );
    }
    if (!d.code.trim()) {
      notify("Add code to the editor first.");
      return;
    }
    const controller = new AbortController();
    pending.current = controller;
    loading(true);
    expand(false);
    try {
      const previous =
        d.latest?.code === d.code ? d.latest.solution : undefined;
      let result = await requestReview(d, false, controller.signal);
      if (controller.signal.aborted) return;
      if (cloud && result.score !== null) {
        const preview = {
          code: d.code,
          report: { ...result, aiStatus: "pending" },
          solution: previous,
        };
        edit(d.id, { latest: preview });
        select(result.issues[0]);
        setTab("Findings");
        if (window.innerWidth <= 850 && reveal)
          document.querySelector(".results")?.scrollIntoView();
        try {
          result = await requestReview(d, true, controller.signal);
        } catch {
          if (controller.signal.aborted) return;
          result = {
            ...result,
            aiStatus: "connection",
            notice:
              "The AI request was interrupted. Your local findings are available.",
          };
        }
      } else if (cloud) {
        result = {
          ...result,
          notice:
            "Check the selected language and syntax. Nothing was sent to Gemini.",
        };
      }
      if (controller.signal.aborted) return;
      const snap = { report: result, code: d.code, solution: previous };
      edit(d.id, { base: d.base || snap, latest: snap });
      save((h) =>
        [
          {
            name: d.name,
            lang: d.lang,
            problem: d.problem,
            time: Date.now(),
            snapshot: snap,
          },
          ...h,
        ].slice(0, 25),
      );
      select(cloud ? undefined : result.issues[0]);
      setTab("Findings");
      if (window.innerWidth <= 850 && reveal)
        document
          .querySelector(".results")
          ?.scrollIntoView({ behavior: "smooth" });
    } catch (e) {
      if (!controller.signal.aborted)
        notify(e instanceof Error ? e.message : "Review failed.");
    } finally {
      if (pending.current === controller) {
        loading(false);
        pending.current = null;
      }
    }
  }
  function activate(d: Doc) {
    cancel();
    setPage(0);
    setActive(d.id);
    select(
      ai || d.latest?.solution || d.latest?.report.engine === "hybrid"
        ? undefined
        : d.latest?.report.issues[0],
    );
    setTab("Findings");
    setJump(undefined);
    if (!d.latest && examples.some((e) => e.id === d.id && e.code === d.code))
      void review(d, false);
  }
  function add(docs: Doc[]) {
    show("");
    if (!docs.length) return;
    if (files.length + docs.length > 15) {
      notify("Close a tab first. Up to 15 files can be open.");
      return;
    }
    setFiles((old) => [...old, ...docs]);
    activate(docs[0]);
  }
  function openCopy(source: string, solution?: Solution) {
    const reused = files.find(
      (d) =>
        d.origin?.id === file.id &&
        d.code === source &&
        d.problem === file.problem &&
        d.origin.solution === solution,
    );
    if (reused) {
      activate(reused);
      if (window.innerWidth <= 850)
        document.querySelector(".source")?.scrollIntoView();
      return;
    }
    if (files.length >= 15)
      return notify("Close a tab first. Up to 15 files can be open.");
    const prefix = solution ? "fix" : "formatted";
    let count = 1;
    let name = prefix + "-" + file.name.slice(-240);
    while (files.some((f) => f.name === name))
      name = prefix + "-" + ++count + "-" + file.name.slice(-240);
    const copy: Doc = {
      ...doc(name, file.lang, source),
      problem: file.problem,
      base: file.latest?.code === file.code ? file.latest : undefined,
      origin: { id: file.id, name: file.name, solution, text: source },
    };
    add([copy]);
    void review(copy, false);
    if (window.innerWidth <= 850)
      document.querySelector(".source")?.scrollIntoView();
  }
  async function formatCopy() {
    if (formatting || busy || !file.code.trim()) return;
    const controller = new AbortController();
    pending.current = controller;
    setFormatting(true);
    try {
      const res = await fetch("/api/format", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ language: file.lang, code: file.code }),
        signal: controller.signal,
      });
      const data = await res.json();
      if (controller.signal.aborted) return;
      if (!res.ok) return notify(data.detail || "Could not format this file.");
      if (data.code === file.code.trimEnd())
        return notify("This file is already formatted.");
      openCopy(data.code);
    } catch {
      if (!controller.signal.aborted)
        notify("Could not format this file. Your source is unchanged.");
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        setFormatting(false);
      }
    }
  }
  function close() {
    const keep = files.filter((f) => f.id !== active);
    if (!keep.length)
      keep.push({ ...doc("untitled.py", "python"), auto: true });
    undoStack.current.delete(active);
    setFiles(keep);
    activate(keep[0]);
    show("");
  }
  function newDoc() {
    add([
      {
        ...doc(
          "untitled-" + (files.length + 1) + "." + ext(file.lang),
          file.lang,
        ),
        auto: true,
      },
    ]);
  }
  async function upload(list: FileList | null) {
    if (!list?.length) return;
    const docs: Doc[] = [];
    if (files.length + list.length > 15)
      return notify("Open up to 15 files at once.");
    try {
      for (const f of Array.from(list)) {
        const lang = findLang(f.name);
        if (!lang || f.size > 240000)
          throw Error("Unsupported file type or size for " + f.name);
        const text = (await f.text()).replace(/\r\n?/g, "\n");
        if (text.length > 60000 || text.includes("\0"))
          throw Error("Use UTF-8 text up to 60,000 characters.");
        docs.push(doc(f.name, lang, text));
      }
      add(docs);
    } catch (e) {
      notify(String(e));
    }
  }
  function change(code: string) {
    if (file.code === code) return;
    cancel();
    undoStack.current.delete(file.id);
    const suggested =
      file.auto && code.length - file.code.length > 16
        ? detectedLanguage(code)
        : undefined;
    if (suggested && suggested !== file.lang) {
      edit(file.id, {
        code,
        lang: suggested,
        name: file.name.replace(/\.[^.]+$/, "." + ext(suggested)),
        latest: undefined,
        base: undefined,
      });
      notify(
        "Detected " +
          config.languages[suggested][0] +
          ". You can change it below the editor.",
      );
    } else edit(file.id, { code });
    select(undefined);
  }
  function apply(i: Issue) {
    if (!report || !i.patch) return;
    const code = updated(file.code, i.patch);
    if (code.length > 60000 || code.split("\n").length > 2500) {
      notify("This patch would exceed the review limit.");
      return;
    }
    const stack = undoStack.current.get(file.id) || [];
    undoStack.current.set(file.id, [...stack.slice(-19), file.code]);
    edit(file.id, { code });
    select(undefined);
    void review({ ...file, code }, false);
    notify("Fix applied. Rechecked locally.");
  }
  function restore(original = false) {
    const code = original
      ? file.base?.code
      : (undoStack.current.get(file.id)?.pop() ?? file.base?.code);
    if (code === undefined) return;
    if (original) undoStack.current.delete(file.id);
    edit(file.id, { code });
    void review({ ...file, code }, false);
    show("");
  }
  function focus(i?: Issue) {
    select(i);
    setTab("Findings");
    if (i) setJump({ line: i.line });
  }
  function language(lang: string) {
    cancel();
    select(undefined);
    setTab("Findings");
    undoStack.current.delete(file.id);
    edit(file.id, {
      lang,
      auto: false,
      origin: undefined,
      name: file.name.replace(/\.[^.]+$/, "") + "." + ext(lang),
      latest: undefined,
      base: undefined,
    });
  }
  useEffect(() => {
    void review(examples[0], false);
    return () => pending.current?.abort();
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("cl-theme", theme);
  }, [theme]);
  useEffect(() => {
    if (dialog) modal.current?.showModal();
    else modal.current?.close();
  }, [dialog]);
  useEffect(() => {
    document
      .querySelector(".file.active")
      ?.scrollIntoView({ inline: "nearest", block: "nearest" });
  }, [active, page]);
  useEffect(() => {
    if (!message) return;
    const t = setTimeout(() => notify(""), 3600);
    return () => clearTimeout(t);
  }, [message]);
  useEffect(() => {
    function keys(e: KeyboardEvent) {
      if (e.key === "Escape") expand(false);
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && !dialog && !page) {
        e.preventDefault();
        if (!busy) void review(file, ai, true);
      }
    }
    window.addEventListener("keydown", keys);
    return () => window.removeEventListener("keydown", keys);
  });
  useEffect(() => {
    if (
      files.every(
        (f) =>
          examples.some((e) => e.id === f.id && f.code === e.code) || !f.code,
      )
    )
      return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = true;
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [files]);
  return (
    <>
      <header>
        <div className="bound">
          <button className="brand" onClick={() => setPage(0)}>
            <img src={mark} alt="" />
            CodeLens
          </button>
          <nav>
            {pages.map((p, i) => {
              const Icon = nav[i];
              return (
                <button
                  key={p}
                  className={page === i ? "current" : ""}
                  onClick={() => setPage(i)}
                >
                  <Icon />
                  {p}
                </button>
              );
            })}
          </nav>
          <div className="spacer" />
          <button className="engine" onClick={() => show("Review settings")}>
            <i />
            {ai ? "Local + Gemini" : "Local engine"}
            <ChevronDown size={14} />
          </button>
          <span className="divider" />
          <a
            className="icon gh"
            href="https://github.com/Nasibyun/ai-code-reviewer"
            aria-label="View on GitHub"
            target="_blank"
            rel="noreferrer"
          >
            <img src={github} alt="" />
          </a>
          <button
            className="icon"
            onClick={() => setTheme(theme === "light" ? "dark" : "light")}
            title="Switch theme"
            aria-label="Switch theme"
          >
            {theme === "dark" ? <Sun /> : <Moon />}
          </button>
          <button
            className="icon"
            title="Review settings"
            aria-label="Review settings"
            onClick={() => show("Review settings")}
          >
            <Settings2 />
          </button>
        </div>
      </header>
      <main className="bound">
        <div
          hidden={page !== 0}
          className="workspace"
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            void upload(e.dataTransfer.files);
          }}
        >
          <div className="toolbar">
            <div className="reviewTitle">
              <h1>Code review</h1>
              <button
                className={"taskButton " + (file.problem ? "on" : "")}
                onClick={() => {
                  setDraft(file.problem || "");
                  show("Problem statement");
                }}
              >
                <BookOpen size={15} />
                {file.problem ? "Edit problem" : "Add problem"}
              </button>
            </div>
            <div className="actions">
              <input
                hidden
                type="file"
                multiple
                ref={input}
                onChange={(e) => {
                  void upload(e.target.files);
                  e.target.value = "";
                }}
              />
              <button
                className="secondary"
                onClick={() => input.current?.click()}
              >
                <FileUp />
                Upload<span className="wide"> files</span>
              </button>
              <button
                className="secondary"
                onClick={() => show("Load example")}
              >
                <CodeXml />
                Examples
                <ChevronDown size={14} />
              </button>
              <button
                className="primary"
                disabled={busy}
                onClick={() => review(file, ai, true)}
              >
                {busy ? <LoaderCircle className="spin" /> : <ScanLine />}
                {busy ? "Reviewing" : "Review code"}
                <kbd>{navigator.platform.includes("Mac") ? "⌘" : "Ctrl"} ↵</kbd>
              </button>
            </div>
          </div>
          <div className={"layout " + (full ? "full" : "")}>
            <section className="panel source">
              <div className="filebar">
                <div className="filelist">
                  {files.map((f) => (
                    <div
                      key={f.id}
                      className={"file " + (file.id === f.id ? "active" : "")}
                    >
                      <button
                        title={f.name}
                        onClick={() => {
                          if (f.id !== file.id) activate(f);
                        }}
                      >
                        <Logo lang={f.lang} />
                        <span>{f.name}</span>
                      </button>
                      {file.id === f.id && (
                        <button
                          className="close"
                          aria-label="Close file"
                          onClick={() =>
                            file.code ? show("Close file") : close()
                          }
                        >
                          <X size={13} />
                        </button>
                      )}
                    </div>
                  ))}
                </div>
                <button
                  className="icon"
                  title="New file"
                  aria-label="New file"
                  onClick={newDoc}
                >
                  <Plus />
                </button>
                <div className="spacer" />
                {canFormat && (
                  <button
                    className="icon"
                    aria-label="Format code"
                    title="Format code in a new tab · no AI"
                    disabled={busy || formatting || !file.code.trim()}
                    onClick={formatCopy}
                  >
                    {formatting ? (
                      <LoaderCircle className="spin" />
                    ) : (
                      <AlignLeft />
                    )}
                  </button>
                )}
                <button
                  className="icon"
                  title="Copy code"
                  aria-label="Copy code"
                  onClick={async () => {
                    try {
                      await navigator.clipboard.writeText(file.code);
                      notify("Copied source to clipboard.");
                    } catch {
                      notify(
                        "Copy is unavailable. Use Ctrl+A, Ctrl+C in the editor.",
                      );
                    }
                  }}
                >
                  <Copy />
                </button>
                <button
                  className="icon"
                  title="Toggle focus mode"
                  aria-label="Toggle focus mode"
                  onClick={() => expand(!full)}
                >
                  {full ? <Minimize2 /> : <Maximize2 />}
                </button>
              </div>
              <Editor
                file={file}
                wrap={wrap}
                issues={issues}
                selected={selected}
                jump={jump}
                change={change}
                position={setPosition}
                select={focus}
              />
              <div className="foot">
                <label className="language">
                  <Logo lang={file.lang} />
                  {config.languages[file.lang][0]}
                  <ChevronDown size={13} />
                  <select
                    aria-label="Language"
                    value={file.lang}
                    onChange={(e) => language(e.target.value)}
                  >
                    {Object.entries(config.languages).map(([k, [label]]) => (
                      <option key={k} value={k}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <span className="divider" />
                {file.code.includes("\n")
                  ? file.code.split("\n").length + " lines"
                  : "1 line"}
                <div className="spacer" />
                {position}
                <span className="divider" />
                <button
                  className={wrap ? "on" : ""}
                  title="Wrap long lines"
                  aria-label="Wrap long lines"
                  aria-pressed={wrap}
                  onClick={() => setWrap(!wrap)}
                >
                  <WrapText size={16} />
                </button>
              </div>
            </section>
            <Results
              backToSource={
                file.origin && files.some((d) => d.id === file.origin?.id)
                  ? () => activate(files.find((d) => d.id === file.origin?.id)!)
                  : undefined
              }
              solutionPanel={
                !busy && file.latest && report ? (
                  ai || file.latest.solution ? (
                    <SolutionPanel
                      key={file.id}
                      file={file}
                      snapshot={file.latest}
                      requests={solutions}
                      open={(code) => openCopy(code, file.latest?.solution)}
                    />
                  ) : (
                    <div className="askSolution">
                      {config.ai ? (
                        <button
                          className="solutionButton"
                          onClick={() => show("Review settings")}
                        >
                          Enable Gemini for solutions
                        </button>
                      ) : (
                        <small>
                          Suggested solutions require a Gemini key on the
                          server.
                        </small>
                      )}
                    </div>
                  )
                ) : null
              }
              goTo={(line) => {
                setJump({ line });
                if (window.innerWidth <= 850)
                  document
                    .querySelector(".source")
                    ?.scrollIntoView({ behavior: "smooth" });
              }}
              file={file}
              report={report}
              retry={() => review(file, ai, true)}
              busy={busy}
              selected={selected}
              select={focus}
              apply={apply}
              reset={() => show("Restore original")}
              undo={() =>
                undoStack.current.get(file.id)?.length
                  ? restore()
                  : show("Restore original")
              }
              tab={tab}
              setTab={setTab}
            />
          </div>
        </div>
        {page === 1 && (
          <section className="collection">
            <div className="toolbar">
              <h1>Review history</h1>
              <button className="secondary" onClick={() => save([])}>
                <Trash2 />
                Clear history
              </button>
            </div>
            <p>
              The last 25 reviews in this tab. Reloading clears history. Open a
              snapshot in a new tab in the editor.
            </p>
            {!history.length && <div className="empty">No reviews yet.</div>}
            {history.map((h, j) => (
              <button
                className="record"
                key={j}
                onClick={() =>
                  add([
                    {
                      ...doc(h.name, h.lang, h.snapshot.code),
                      problem: h.problem,
                      latest: h.snapshot,
                      base: h.snapshot,
                    },
                  ])
                }
              >
                <Logo lang={h.lang} />
                <strong>{h.name}</strong>
                <span>{new Date(h.time).toLocaleTimeString()}</span>
                <div className="spacer" />
                <span>{h.snapshot.report.issues.length} findings</span>
                <code>
                  {h.snapshot.report.score === null
                    ? "Syntax error"
                    : h.snapshot.report.score + "/100"}
                </code>
                <ArrowUpRight size={16} />
              </button>
            ))}
          </section>
        )}
        {page === 2 && (
          <section className="collection">
            <div className="toolbar">
              <h1>Rule library</h1>
              <label className="search">
                <Search size={16} />
                <input
                  placeholder="Search rules"
                  value={query}
                  onChange={(e) => search(e.target.value)}
                />
              </label>
            </div>
            <p>
              Python uses AST and Tree-sitter checks. Other languages use
              Tree-sitter. Rules apply only to matching syntax and supported
              constructs.
            </p>
            {Object.entries(config.rules)
              .filter(([id, r]) =>
                (id + " " + Object.values(r).join(" "))
                  .toLowerCase()
                  .includes(query.toLowerCase()),
              )
              .map(([id, r]) => (
                <details className={r.severity} key={id}>
                  <summary>
                    <code>{id}</code>
                    {r.title}
                    <span className="level">{r.severity}</span>
                  </summary>
                  <p>
                    {r.detail} {r.advice}
                  </p>
                </details>
              ))}
          </section>
        )}
      </main>
      <dialog
        ref={modal}
        onCancel={() => show("")}
        onClick={(e) => {
          if (e.target === modal.current) show("");
        }}
      >
        <div className="modal">
          <div className="row">
            <h2>{dialog}</h2>
            <button
              className="icon"
              aria-label="Close dialog"
              onClick={() => show("")}
            >
              <X />
            </button>
          </div>
          {dialog === "Problem statement" ? (
            <>
              <p>
                Tell Gemini what this file should do. Include constraints,
                example inputs and expected results.
              </p>
              <textarea
                className="problem"
                aria-label="Problem statement"
                placeholder="What should the function return? Add a failing example if you have one."
                value={problemDraft}
                onChange={(e) => setDraft(e.target.value)}
                maxLength={5000}
              />
              <p>
                {problemDraft.length}/5000 ·{" "}
                {ai
                  ? "Sent to Google with this file on the next manual AI review."
                  : "Only Gemini uses this context. Enable it in review settings to analyze the task."}
              </p>
              <button
                className="primary"
                onClick={() => {
                  cancel();
                  edit(file.id, {
                    problem: problemDraft.trim(),
                    latest: undefined,
                  });
                  show("");
                  select(undefined);
                  setTab("Findings");
                }}
              >
                Save problem
              </button>
            </>
          ) : dialog === "Review settings" ? (
            <>
              <p>
                Local checks run on this CodeLens server. Source stays in tab
                memory between reviews. Reloading clears your workspace.
              </p>
              <label className="setting">
                <input
                  type="checkbox"
                  disabled={!config.ai}
                  checked={ai}
                  onChange={(e) => {
                    if (!e.target.checked) cancel();
                    useAI(e.target.checked);
                  }}
                />
                Include Gemini review
              </label>
              <p>
                {!config.ai &&
                  "Set GOOGLE_API_KEY on the server and restart to enable this option. "}
                When enabled, pressing Review code sends the active file and any
                problem statement to Google. Show better solution sends them
                again with the review only when requested. Automatic fix checks
                always run locally.
              </p>
              <button className="primary" onClick={() => show("")}>
                Done
                <Check />
              </button>
            </>
          ) : dialog === "Load example" ? (
            <>
              <p>Open a fresh example in a new editor tab.</p>
              {examples.map((e) => (
                <button
                  className="record"
                  key={e.id}
                  onClick={() => {
                    const d = doc(e.name, e.lang, e.code);
                    add([d]);
                    if (files.length < 15) void review(d, false);
                  }}
                >
                  <Logo lang={e.lang} />
                  {e.name}
                  <div className="spacer" />
                  <FilePlus2 size={16} />
                </button>
              ))}
            </>
          ) : (
            <>
              <p>
                {dialog === "Restore original"
                  ? "Replace the current source with the first reviewed version?"
                  : "Close " +
                    file.name +
                    "? Any unreviewed changes will be lost."}
              </p>
              <div className="actions">
                <button className="secondary" onClick={() => show("")}>
                  Cancel
                </button>
                <button
                  className="primary"
                  onClick={() =>
                    dialog === "Close file" ? close() : restore(true)
                  }
                >
                  {dialog}
                </button>
              </div>
            </>
          )}
        </div>
      </dialog>
      {message && (
        <div className="toast" role="status">
          {message}
        </div>
      )}
    </>
  );
}
const root = createRoot(document.getElementById("root")!);
fetch("/api/config")
  .then((r) => r.json())
  .then((config) => root.render(<App config={config} />))
  .catch(() =>
    root.render(
      <div className="empty">
        Cannot reach CodeLens. Start the FastAPI server, then reload.
        <button className="secondary" onClick={() => location.reload()}>
          Retry
        </button>
      </div>,
    ),
  );
