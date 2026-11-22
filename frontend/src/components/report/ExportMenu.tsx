import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { api } from "../../lib/api";
import { MODE_INFO, usePrefs } from "../../lib/prefs";
import { IconChevron, IconDownload } from "../icons";
import { Button, cx } from "../ui";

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
