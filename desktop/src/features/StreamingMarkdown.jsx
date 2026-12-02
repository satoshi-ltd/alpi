import { memo, useLayoutEffect, useRef } from "react";

import Markdown from "../primitives/Markdown.jsx";
import { EMPTY_STREAM, advanceStream, withDefinitions } from "../lib/streamBlocks.js";
import styles from "./StreamingMarkdown.module.css";

function textNodes(root) {
  const out = [];
  const walker = root.ownerDocument.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let n = walker.nextNode(); n; n = walker.nextNode()) out.push(n);
  return out;
}

function visibleText(root) {
  return textNodes(root).filter((node) => node.data.trim()).map((node) => node.data).join("");
}

function commonPrefix(a, b) {
  const max = Math.min(a.length, b.length);
  let i = 0;
  while (i < max && a.charCodeAt(i) === b.charCodeAt(i)) i += 1;
  return i;
}

export function markNewText(root, from, className) {
  let offset = 0;
  for (const node of textNodes(root)) {
    if (!node.data.trim()) continue;
    const start = offset;
    offset += node.data.length;
    if (offset <= from) continue;
    const target = start < from ? node.splitText(from - start) : node;
    const span = root.ownerDocument.createElement("span");
    span.className = className;
    span.dataset.chunk = "";
    target.parentNode.insertBefore(span, target);
    span.appendChild(target);
  }
}

const SettledBlock = memo(function SettledBlock({ source }) {
  return <Markdown as="div" source={source} className={styles.part} keep={false} />;
});

export default function StreamingMarkdown({ source, className = "alpi-md" }) {
  const settledRef = useRef(null);
  const tailRef = useRef(null);
  const seenRef = useRef({ settled: 0, settledLength: 0, tail: "" });
  const streamRef = useRef(EMPTY_STREAM);
  streamRef.current = advanceStream(streamRef.current, source);
  const { blocks, tail, defs } = streamRef.current;
  useLayoutEffect(() => {
    const tailRoot = tailRef.current;
    if (!tailRoot) return;
    const seen = seenRef.current;
    const text = visibleText(tailRoot);
    let from;
    if (seen.settled === blocks.length) {
      from = commonPrefix(seen.tail, text);
    } else {
      const settledLength = settledRef.current ? visibleText(settledRef.current).length : 0;
      from = Math.min(text.length, Math.max(0, seen.settledLength + seen.tail.length - settledLength));
      seen.settled = blocks.length;
      seen.settledLength = settledLength;
    }
    seen.tail = text;
    if (text.length > from) markNewText(tailRoot, from, styles.chunk);
  }, [blocks.length, tail]);
  return (
    <div className={`${className} ${styles.stream}`}>
      <div ref={settledRef} className={styles.part}>
        {blocks.map((block, i) => <SettledBlock key={i} source={withDefinitions(block, defs)} />)}
      </div>
      <div ref={tailRef} className={styles.part}>
        <Markdown as="div" source={withDefinitions(tail, defs)} className={styles.part} keep={false} />
      </div>
    </div>
  );
}
