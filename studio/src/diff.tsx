import "monaco-editor/languages/definitions/python/register.js";
import "../node_modules/monaco-editor/esm/vs/base/browser/ui/codicons/codicon/codicon.css";
import { useEffect, useRef } from "react";
import * as monaco from "monaco-editor/editor/editor.api.js";
import Worker from "monaco-editor/editor/editor.worker?worker";
Object.assign(self, { MonacoEnvironment: { getWorker: () => new Worker() } });
export default function Diff({
  patch,
  dark,
}: {
  patch: string;
  dark: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const hunk = patch.split("\n");
    const source = (prefix: string) =>
      hunk
        .filter(
          (s) =>
            s.startsWith(" ") ||
            (s.startsWith(prefix) && !s.startsWith(prefix.repeat(3) + " ")) ||
            s.startsWith("@@") ||
            s.startsWith("--- a/"),
        )
        .map((s) =>
          s.startsWith("@@") || s.startsWith("--- a/") ? "# " + s : s.slice(1),
        )
        .join("\n");
    const original = monaco.editor.createModel(source("-"), "python"),
      modified = monaco.editor.createModel(source("+"), "python");
    const editor = monaco.editor.createDiffEditor(ref.current!, {
      theme: dark ? "vs-dark" : "vs",
      automaticLayout: true,
      readOnly: true,
      originalEditable: false,
      minimap: { enabled: false },
      fontSize: 13,
      renderSideBySide: innerWidth > 800,
      scrollBeyondLastLine: false,
      wordWrap: "on",
      ignoreTrimWhitespace: false,
    });
    editor.setModel({ original, modified });
    return () => {
      editor.dispose();
      original.dispose();
      modified.dispose();
    };
  }, [patch, dark]);
  return <div style={{ height: 460 }} ref={ref} />;
}
