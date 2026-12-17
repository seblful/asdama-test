import { useEffect, useState } from "react";
import { IconCheck, IconCopy } from "./icons";

/** A small button that copies `text`, such as an article number, and confirms it. */
export function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!copied) {
      return;
    }
    const timer = setTimeout(() => setCopied(false), 1500);
    return () => clearTimeout(timer);
  }, [copied]);

  async function copy() {
    await navigator.clipboard.writeText(text);
    setCopied(true);
  }

  return (
    <button
      type="button"
      onClick={copy}
      aria-label={label}
      title={label}
      className="inline-grid size-7 place-items-center rounded-lg text-zinc-400 transition hover:bg-zinc-100 hover:text-zinc-700"
    >
      {copied ? (
        <IconCheck className="size-3.5 text-good" />
      ) : (
        <IconCopy className="size-3.5" />
      )}
      <span role="status" className="sr-only">
        {copied ? "Скопировано" : ""}
      </span>
    </button>
  );
}
