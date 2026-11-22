import { useState } from "react";

import { api } from "../../lib/api";
import { usePrefs } from "../../lib/prefs";
import type { Analysis } from "../../lib/types";
import { IconCheck, IconCopy, IconDownload } from "../icons";
import { Button, Card, LinkButton } from "../ui";

export function CodeTab({ id, analysis }: { id: string; analysis: Analysis }) {
  const { mode } = usePrefs();
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(analysis.code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard blocked; the download link still works */
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-2xl text-sm text-ink-2">
          {mode === "learn"
            ? "This is the exact pandas code behind every enabled cleaning step. Put it next to your original file and run it with Python to get the same cleaned data — that's what makes the analysis reproducible."
            : "Generated pandas script. Mirrors the enabled steps exactly (verified by tests)."}
        </p>
        <div className="flex gap-2">
          <Button onClick={copy}>
            {copied ? <IconCheck size={14} className="text-good" /> : <IconCopy size={14} />}
            {copied ? "Copied" : "Copy"}
          </Button>
          <LinkButton href={api.codeUrl(id)}>
            <IconDownload size={14} /> Download .py
          </LinkButton>
        </div>
      </div>
      <Card className="overflow-hidden">
        <pre className="max-h-[70vh] overflow-auto p-4 font-mono text-[13px] leading-relaxed text-ink">{analysis.code}</pre>
      </Card>
    </div>
  );
}
