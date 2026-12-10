import React, { useMemo } from "react";
import katex from "katex";
import "katex/dist/katex.min.css";

// AI-made questions write maths in LaTeX: \( ... \) or $ ... $ inline, \[ ... \] or $$ ... $$
// as a block. MathText shows that maths properly and leaves the rest as plain text.
// A single $ counts only when the text inside looks like maths, so "$5 and $10" stays text.
const MATH = /\\\(([\s\S]+?)\\\)|\\\[([\s\S]+?)\\\]|\$\$([\s\S]+?)\$\$|\$([^$\n]+?)\$/g;
const LOOKS_LIKE_MATH = /[\\^_{}=]|\d\s*[+\-*/]\s*\d/;

function splitMath(text) {
  const parts = [];
  let last = 0;
  for (const match of text.matchAll(MATH)) {
    const [whole, inline, block, blockDollar, inlineDollar] = match;
    if (inlineDollar !== undefined && !LOOKS_LIKE_MATH.test(inlineDollar)) continue;
    if (match.index > last) parts.push({ text: text.slice(last, match.index) });
    parts.push({
      math: inline ?? block ?? blockDollar ?? inlineDollar,
      display: block !== undefined || blockDollar !== undefined,
      source: whole,
    });
    last = match.index + whole.length;
  }
  if (last < text.length) parts.push({ text: text.slice(last) });
  // The AI sometimes leaves markdown bold markers ("** If ...") in plain text: drop them.
  return parts.map((part, i) => {
    if (part.text === undefined) return part;
    const clean = part.text.replace(/\*\*/g, "");
    return { text: i === 0 ? clean.trimStart() : clean };
  });
}

function MathText({ text, className = "" }) {
  const parts = useMemo(() => {
    const value = text == null ? "" : String(text);
    return splitMath(value).map((part) => {
      if (part.text !== undefined) return part;
      try {
        // KaTeX escapes the input and trust is off, so its HTML is safe to insert.
        return {
          ...part,
          html: katex.renderToString(part.math, {
            displayMode: part.display,
            throwOnError: true,
            output: "htmlAndMathml",
          }),
        };
      } catch {
        return { text: part.source }; // Not valid LaTeX: show it as it was.
      }
    });
  }, [text]);

  return (
    <span className={className}>
      {parts.map((part, i) =>
        part.html ? (
          <span key={i} dangerouslySetInnerHTML={{ __html: part.html }} />
        ) : (
          <React.Fragment key={i}>{part.text}</React.Fragment>
        )
      )}
    </span>
  );
}

export default MathText;
