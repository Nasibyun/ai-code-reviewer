import { useLayoutEffect, useRef } from "react";
import { EditorState, Compartment, Transaction } from "@codemirror/state";
import {
  EditorView,
  keymap,
  lineNumbers,
  Decoration,
  highlightSpecialChars,
  drawSelection,
  highlightActiveLineGutter,
} from "@codemirror/view";
import {
  defaultKeymap,
  history,
  historyKeymap,
  indentWithTab,
} from "@codemirror/commands";
import { searchKeymap, highlightSelectionMatches } from "@codemirror/search";
import {
  bracketMatching,
  syntaxHighlighting,
  HighlightStyle,
  indentUnit,
  StreamLanguage,
  indentOnInput,
} from "@codemirror/language";
import { closeBrackets, closeBracketsKeymap } from "@codemirror/autocomplete";
import { python } from "@codemirror/lang-python";
import { tags as t } from "@lezer/highlight";
import type { Doc, Issue } from "./data";

async function language(lang: string) {
  switch (lang) {
    case "python":
      return python();
    case "javascript":
    case "typescript":
      return (await import("@codemirror/lang-javascript")).javascript({
        typescript: lang === "typescript",
        jsx: true,
      });
    case "cpp":
      return (await import("@codemirror/lang-cpp")).cpp();
    case "go":
      return (await import("@codemirror/lang-go")).go();
    case "java":
      return (await import("@codemirror/lang-java")).java();
    case "php":
      return (await import("@codemirror/lang-php")).php();
    case "rust":
      return (await import("@codemirror/lang-rust")).rust();
    case "swift":
      return StreamLanguage.define(
        (await import("@codemirror/legacy-modes/mode/swift")).swift,
      );
    case "c":
    case "csharp":
    case "kotlin":
      return StreamLanguage.define(
        (await import("@codemirror/legacy-modes/mode/clike"))[lang],
      );
    default:
      return [];
  }
}
const syntax = HighlightStyle.define([
  {
    tag: [t.keyword, t.modifier, t.controlKeyword, t.operatorKeyword],
    color: "var(--purple)",
  },
  {
    tag: [
      t.function(t.variableName),
      t.function(t.propertyName),
      t.standard(t.variableName),
    ],
    color: "var(--blue)",
  },
  { tag: [t.string, t.special(t.string)], color: "var(--green)" },
  { tag: [t.number, t.bool, t.null, t.atom, t.self], color: "var(--orange)" },
  { tag: [t.className, t.typeName], color: "var(--cyan)" },
  { tag: t.comment, color: "var(--comment)", fontStyle: "italic" },
  { tag: t.operator, color: "var(--pink)" },
  { tag: t.punctuation, color: "var(--punct)" },
]);
type Props = {
  file: Doc;
  wrap: boolean;
  issues: Issue[];
  selected?: Issue;
  jump?: { line: number };
  change: (s: string) => void;
  position: (s: string) => void;
  select: (i: Issue) => void;
};
export default function Editor(props: Props) {
  const host = useRef<HTMLDivElement>(null);
  const view = useRef<EditorView | null>(null);
  const ref = useRef(props);
  ref.current = props;
  const marks = useRef(new Compartment()).current,
    wrap = useRef(new Compartment()).current;
  const { file, issues, selected, jump } = props;
  useLayoutEffect(() => {
    const mode = new Compartment();
    const instance = new EditorView({
      parent: host.current!,
      state: EditorState.create({
        doc: file.code,
        extensions: [
          lineNumbers(),
          highlightActiveLineGutter(),
          drawSelection(),
          highlightSpecialChars(),
          history(),
          highlightSelectionMatches(),
          closeBrackets(),
          bracketMatching(),
          indentOnInput(),
          mode.of([]),
          syntaxHighlighting(syntax),
          EditorState.tabSize.of(4),
          indentUnit.of(
            ["javascript", "typescript", "go"].includes(file.lang)
              ? "  "
              : "    ",
          ),
          keymap.of([
            ...closeBracketsKeymap,
            ...defaultKeymap,
            ...searchKeymap,
            ...historyKeymap,
            indentWithTab,
          ]),
          EditorView.contentAttributes.of({
            "aria-label": "Source code",
            spellcheck: "false",
          }),
          EditorView.updateListener.of((u) => {
            if (u.docChanged) ref.current.change(u.state.doc.toString());
            if (u.selectionSet || u.docChanged) {
              const pos = u.state.selection.main.head,
                line = u.state.doc.lineAt(pos);
              ref.current.position(
                "Ln " + line.number + ", Col " + (pos - line.from + 1),
              );
            }
          }),
          EditorView.domEventHandlers({
            click(event, v) {
              const pos = v.posAtCoords({ x: event.clientX, y: event.clientY });
              if (pos !== null) {
                const issue = ref.current.issues.find(
                  (i) => i.line === v.state.doc.lineAt(pos).number,
                );
                if (issue) ref.current.select(issue);
              }
            },
          }),
          marks.of([]),
          wrap.of([]),
        ],
      }),
    });
    view.current = instance;
    ref.current.position("Ln 1, Col 1");
    let cancelled = false;
    language(file.lang)
      .then((support) => {
        if (!cancelled)
          instance.dispatch({ effects: mode.reconfigure(support) });
      })
      .catch(() => console.warn("Syntax highlighting could not load."));
    return () => {
      cancelled = true;
      instance.destroy();
    };
  }, [file.id, file.lang]);
  useLayoutEffect(() => {
    const v = view.current!;
    if (v.state.doc.toString() !== file.code) {
      const previous = v.state.doc.toString();
      let from = 0,
        end = 0;
      while (
        from < Math.min(previous.length, file.code.length) &&
        previous[from] === file.code[from]
      )
        from++;
      while (
        end < Math.min(previous.length, file.code.length) - from &&
        previous[previous.length - 1 - end] ===
          file.code[file.code.length - 1 - end]
      )
        end++;
      v.dispatch({
        changes: {
          from,
          to: previous.length - end,
          insert: file.code.slice(from, file.code.length - end),
        },
        annotations: Transaction.userEvent.of("input.apply"),
      });
    }
  }, [file.code]);
  useLayoutEffect(() => {
    const v = view.current!;
    const decorations = issues
      .filter(
        (i, n) =>
          i.line <= v.state.doc.lines &&
          issues.findIndex((j) => j.line === i.line) === n,
      )
      .map((i) =>
        Decoration.line({
          attributes: {
            class:
              "flag " +
              i.severity +
              (i.line === selected?.line ? " selected" : ""),
          },
        }).range(v.state.doc.line(i.line).from),
      );
    v.dispatch({
      effects: marks.reconfigure(
        EditorView.decorations.of(Decoration.set(decorations, true)),
      ),
    });
  }, [issues, selected, file.lang, file.id]);
  useLayoutEffect(() => {
    view.current!.dispatch({
      effects: wrap.reconfigure(props.wrap ? EditorView.lineWrapping : []),
    });
  }, [props.wrap, file.lang, file.id]);
  useLayoutEffect(() => {
    const v = view.current!;
    if (!jump || jump.line > v.state.doc.lines) return;
    const at = v.state.doc.line(jump.line).from;
    v.dispatch({
      selection: { anchor: at },
      effects: EditorView.scrollIntoView(at, { y: "nearest", yMargin: 70 }),
    });
  }, [jump]);
  return <div className="editor" ref={host} />;
}

export function ReadOnlyCode({ code, lang }: { code: string; lang: string }) {
  const host = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const mode = new Compartment();
    const view = new EditorView({
      parent: host.current!,
      doc: code,
      extensions: [
        lineNumbers(),
        EditorView.lineWrapping,
        EditorState.readOnly.of(true),
        EditorView.editable.of(false),
        EditorView.contentAttributes.of({
          tabindex: "0",
          "aria-label": "Proposed code",
        }),
        syntaxHighlighting(syntax),
        mode.of([]),
      ],
    });
    let active = true;
    language(lang)
      .then((support) => {
        if (active) view.dispatch({ effects: mode.reconfigure(support) });
      })
      .catch(() => console.warn("Syntax highlighting could not load."));
    return () => {
      active = false;
      view.destroy();
    };
  }, [lang, code]);
  return <div className="editor solutionCode" ref={host} />;
}
