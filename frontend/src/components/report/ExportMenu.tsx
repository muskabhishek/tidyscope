import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { api } from "../../lib/api";
import { MODE_INFO, usePrefs } from "../../lib/prefs";
import type { ModelState } from "../../lib/types";
import { IconChevron, IconDownload } from "../icons";
import { Button, cx, LevelIcon, Spinner } from "../ui";

/** Fetch a file and hand it to the browser as a download (lets us show progress for slow exports). */
async function downloadFile(url: string, fallbackName: string): Promise<void> {
  const res = await fetch(url);
  if (!res.ok) {
    let message = `Export failed (${res.status}).`;
    try {
      message = (await res.json()).detail ?? message;
    } catch {
      /* not JSON */
    }
    throw new Error(message);
  }
  const name = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? fallbackName;
  const blobUrl = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = blobUrl;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(blobUrl), 10_000);
}

interface Item {
  label: string;
  hint: string;
  href: string;
  newTab?: boolean;
}

export function ExportMenu({ id }: { id: string }) {
  const { mode } = usePrefs();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const models = useQuery({ queryKey: ["models", id], queryFn: () => api.models(id), staleTime: 0, enabled: open });
  const trained = models.data?.status === "ready" && !models.data.stale;
  const qc = useQueryClient();
  const [deckState, setDeckState] = useState<{ busy: boolean; error: string | null; note: string | null }>({
    busy: false,
    error: null,
    note: null,
  });

  /**
   * The deck's model slides need trained models. Training can take minutes on a small server, longer than a
   * proxy lets one request run, so train in the background first (with progress) and download the deck after.
   */
  const trainForDeck = async () => {
    let st: ModelState;
    try {
      st = await api.models(id);
      if (st.status === "ready" && !st.stale) return;
      if (st.status !== "running") st = await api.trainModels(id);
    } catch {
      return; // no target chosen, for example: the deck simply has no model slides
    }
    while (st.status === "running") {
      setDeckState({ busy: true, error: null, note: `Training models for the deck: ${Math.round(st.progress * 100)}%…` });
      await new Promise((r) => window.setTimeout(r, 2000));
      st = await api.models(id);
    }
    qc.invalidateQueries({ queryKey: ["models", id] });
  };

  const downloadDeck = async () => {
    setDeckState({ busy: true, error: null, note: null });
    try {
      await trainForDeck();
      setDeckState({ busy: true, error: null, note: "Preparing slides…" });
      await downloadFile(api.deckUrl(id, mode), "presentation.pptx");
      setDeckState({ busy: false, error: null, note: null });
      qc.invalidateQueries({ queryKey: ["models", id] }); // the export may have trained the models
      setOpen(false);
    } catch (e) {
      setDeckState({ busy: false, error: (e as Error).message, note: null });
    }
  };

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const style = MODE_INFO[mode].label;
  const groups: { title: string; items: Item[] }[] = [
    {
      title: `Reports · ${style} style`,
      items: [
        {
          label: "Open printable report",
          hint: "View in a new tab; use your browser's Print → Save as PDF",
          href: api.reportUrl(id, mode, false),
          newTab: true,
        },
        { label: "Report (.html)", hint: "One self-contained file to share or email", href: api.reportUrl(id, mode, true) },
        ...(mode === "business"
          ? []
          : [{ label: "Jupyter notebook (.ipynb)", hint: "Runnable walkthrough: cleaning, EDA, models", href: api.notebookUrl(id, mode) }]),
      ],
    },
    {
      title: "Data",
      items: [
        { label: "Cleaned data (.csv)", hint: "Opens in Excel, Sheets, pandas…", href: api.downloadUrl(id, "csv") },
        { label: "Cleaned data (.xlsx)", hint: "Excel workbook", href: api.downloadUrl(id, "xlsx") },
      ],
    },
    ...(mode === "business"
      ? []
      : [
          {
            title: "Code",
            items: [
              { label: "Cleaning script (.py)", hint: "Reproduces the cleaned data", href: api.codeUrl(id) },
              ...(trained ? [{ label: "Training script (.py)", hint: "Cleaning + model comparison", href: api.modelCodeUrl(id) }] : []),
            ],
          },
        ]),
  ];

  return (
    <div ref={ref} className="relative">
      <Button variant="primary" aria-expanded={open} aria-haspopup="true" onClick={() => setOpen(!open)}>
        <IconDownload size={14} /> Export
        <IconChevron size={14} className={cx("transition-transform", open ? "-rotate-90" : "rotate-90")} />
      </Button>
      {open && (
        <div
          // On phones the button wraps to the left edge, so anchor the menu left there; right-align on wider screens.
          className="absolute left-0 z-30 mt-1.5 sm:right-0 sm:left-auto w-[min(20rem,calc(100vw-2rem))] rounded-xl border border-line bg-surface p-1.5 shadow-lg"
          role="menu"
        >
          <div className="py-1">
            <div className="px-2.5 pb-1 text-xs font-semibold tracking-wide text-ink-3 uppercase">Present</div>
            <button
              type="button"
              role="menuitem"
              onClick={downloadDeck}
              disabled={deckState.busy}
              className="block w-full rounded-lg px-2.5 py-1.5 text-left hover:bg-surface-2 focus:bg-surface-2 disabled:cursor-wait"
            >
              <div className="flex items-center gap-2 text-sm font-medium text-ink">
                Presentation (.pptx) {deckState.busy && <Spinner size={13} />}
              </div>
              <div className="text-xs text-ink-3">
                {deckState.busy
                  ? (deckState.note ?? "Preparing…")
                  : trained
                    ? "Slides for your manager: findings, best model, next steps — editable charts"
                    : "Slides for your manager: findings, best model, next steps. Models are trained first if needed."}
              </div>
            </button>
            {deckState.error && (
              <p className="flex gap-1.5 px-2.5 py-1 text-xs text-ink-2">
                <LevelIcon level="critical" size={13} /> {deckState.error}
              </p>
            )}
          </div>
          {groups.map((g) => (
            <div key={g.title} className="py-1">
              <div className="px-2.5 pb-1 text-xs font-semibold tracking-wide text-ink-3 uppercase">{g.title}</div>
              {g.items.map((it) => (
                <a
                  key={it.label}
                  role="menuitem"
                  href={it.href}
                  target={it.newTab ? "_blank" : undefined}
                  rel={it.newTab ? "noopener" : undefined}
                  // Close *after* the browser has followed the link: unmounting the <a> during
                  // its own click cancels the download / new-tab navigation.
                  onClick={() => window.setTimeout(() => setOpen(false), 0)}
                  className="block rounded-lg px-2.5 py-1.5 hover:bg-surface-2 focus:bg-surface-2"
                >
                  <div className="text-sm font-medium text-ink">{it.label}</div>
                  <div className="text-xs text-ink-3">{it.hint}</div>
                </a>
              ))}
            </div>
          ))}
          {mode !== "business" && !trained && (
            <p className="px-2.5 pt-1 pb-1.5 text-xs text-ink-3">Train models to include them in the notebook and report.</p>
          )}
        </div>
      )}
    </div>
  );
}
