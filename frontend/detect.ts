/** Only switch unpinned, untitled buffers on a distinctive signature. */
export function detectedLanguage(source: string): string | undefined {
  const s = source.slice(0, 10000).replace(/^\s*\/\/.*$/gm, "");
  if (/^\s*(?:async\s+)?def\s+\w+\s*\([^)]*\)\s*(?:->[^:\n]+)?\s*:/m.test(s))
    return "python";
  if (
    /^\s*(?:#include\s*<(?:iostream|vector|bits\/stdc\+\+\.h)>|using\s+namespace\s+std\s*;|(?:std::)?(?:vector|unordered_map)\s*<)/m.test(
      s,
    ) ||
    (/\bclass\s+\w+\s*\{/.test(s) &&
      /^\s*(?:public|private|protected)\s*:/m.test(s)) ||
    /\bstd::(?:vector|cout|string|map)\b/.test(s)
  )
    return "cpp";
  if (/^\s*package\s+\w+\s*$/m.test(s) && /\bfunc\s+\w+\(/.test(s)) return "go";
  if (/^\s*(?:pub\s+)?fn\s+\w+\s*\(/m.test(s)) return "rust";
  if (/^\s*<\?php\b/.test(s)) return "php";
  if (/^\s*using System[.;]/m.test(s)) return "csharp";
  if (
    /\bpublic\s+(?:final\s+)?class\s+\w+\s*\{/.test(s) &&
    !/\bnamespace\b/.test(s)
  )
    return "java";
  if (
    /^\s*(?:export\s+)?(?:const|let)\s+\w+\s*:\s*(?:string|number|boolean)\b/m.test(
      s,
    )
  )
    return "typescript";
  if (
    /^\s*(?:export\s+)?(?:async\s+)?function\s+\w+\s*\([^)]*\)\s*\{/m.test(s) &&
    !s.includes("<?")
  )
    return "javascript";
  return undefined;
}
