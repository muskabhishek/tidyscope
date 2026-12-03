import { useMutation, useQuery } from "@tanstack/react-query";
import { useRef, useState, type DragEvent } from "react";

import { DEFAULT_MAX_UPLOAD_MB, SUPPORTED_EXTENSIONS } from "../config";
import { api, uploadFile } from "../lib/api";
import { fmtBytes } from "../lib/format";
import { useRecentSessions } from "../lib/hooks";
import { usePrefs } from "../lib/prefs";
import type { SessionSummary } from "../lib/types";
import { IconFile, IconUpload, IconX } from "./icons";
import { Button, Card, cx, ErrorBox, SectionTitle, Spinner } from "./ui";

export function HomePage({ navigate }: { navigate: (path: string) => void }) {
  const { mode } = usePrefs();
  const recent = useRecentSessions();
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);

  const open = (s: SessionSummary) => {
    recent.add(s);
    navigate(`/s/${s.id}`);
  };

  const upload = useMutation({
    mutationFn: (file: File) => uploadFile(file, setUploadProgress),
    onSuccess: open,
    onSettled: () => setUploadProgress(null),
  });
  const sample = useMutation({ mutationFn: api.startSample, onSuccess: open });
  const samples = useQuery({ queryKey: ["samples"], queryFn: api.samples });
  // the server's real upload limit (25 MB on the hosted demo, 100 MB locally)
  const limits = useQuery({ queryKey: ["limits"], queryFn: api.limits, staleTime: Infinity });
  const maxMb = limits.data?.max_upload_mb ?? DEFAULT_MAX_UPLOAD_MB;

  const pick = (file: File | undefined) => {
    setLocalError(null);
    upload.reset();
    if (!file) return;
    const ext = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
    if (!SUPPORTED_EXTENSIONS.includes(ext)) {
      return setLocalError(`“${file.name}” isn't a supported file. Use CSV or Excel (${SUPPORTED_EXTENSIONS.join(", ")}).`);
    }
    if (file.size > maxMb * 1024 * 1024) {
      return setLocalError(`“${file.name}” is ${fmtBytes(file.size)}; the limit here is ${maxMb} MB.`);
    }
    upload.mutate(file);
  };

  const error = localError ?? (upload.error as Error | null)?.message ?? (sample.error as Error | null)?.message;
  const busy = upload.isPending || sample.isPending;

  return (
    <div className="space-y-10">
      <section className="mx-auto max-w-3xl pt-2 text-center sm:pt-6">
        <h1 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
          Drop in a dataset. Get the first week of data work done.
        </h1>
        <p className="mx-auto mt-3 max-w-2xl text-base text-pretty text-ink-2">
          {mode === "business"
            ? "Upload a spreadsheet and get a plain-language health check of your data, with the problems already fixed."
            : "Upload a CSV or Excel file. We work out what every column really is, clean it with steps you can review and undo, and hand back the cleaned data plus the Python code that reproduces it."}
        </p>
      </section>

      <section className="mx-auto max-w-3xl">
        <Dropzone onFile={pick} busy={busy} progress={uploadProgress} maxMb={maxMb} />
        {error && (
          <div className="mt-3">
            <ErrorBox title="That didn't work" message={error} />
          </div>
        )}
      </section>

      <section className="mx-auto max-w-3xl">
        <SectionTitle hint="No file handy? Start with one of these.">Sample datasets</SectionTitle>
        {samples.isLoading && <Spinner />}
        {samples.isError && <p className="text-sm text-ink-3">Couldn't load samples — is the backend running?</p>}
        <div className="grid gap-3 sm:grid-cols-2">
          {samples.data?.map((s) => (
            <Card key={s.id} className="flex flex-col p-4">
              <div className="font-medium">{s.title}</div>
              <p className="mt-1 flex-1 text-sm text-ink-2">{s.description}</p>
              <div className="mt-3 flex items-center justify-between gap-2">
                <span className="text-xs text-ink-3">
                  {s.id} · {fmtBytes(s.size_bytes)}
                </span>
                <Button variant="primary" disabled={busy} onClick={() => sample.mutate(s.id)}>
                  {sample.isPending && sample.variables === s.id ? <Spinner size={14} /> : null}
                  Analyse
                </Button>
              </div>
            </Card>
          ))}
        </div>
      </section>

      {recent.items.length > 0 && (
        <section className="mx-auto max-w-3xl">
          <SectionTitle>Recent analyses</SectionTitle>
          <Card>
            <ul className="divide-y divide-line">
              {recent.items.map((r) => (
                <li key={r.id} className="flex items-center gap-3 px-4 py-2.5">
                  <IconFile className="shrink-0 text-ink-3" />
                  <a href={`#/s/${r.id}`} className="min-w-0 flex-1 truncate text-sm font-medium hover:text-accent">
                    {r.filename}
                  </a>
                  <span className="hidden text-xs text-ink-3 sm:inline">{new Date(r.at).toLocaleString()}</span>
                  <button
                    type="button"
                    onClick={() => recent.remove(r.id)}
                    className="rounded p-1 text-ink-3 hover:bg-surface-2 hover:text-ink"
                    aria-label={`Remove ${r.filename} from recent`}
                  >
                    <IconX size={14} />
                  </button>
                </li>
              ))}
            </ul>
          </Card>
        </section>
      )}

      <section className="mx-auto grid max-w-3xl gap-4 sm:grid-cols-3">
        {[
          ["Explained, not magic", "Every change comes with the reason behind it — for learners, analysts or managers."],
          ["Undo anything", "Switch any cleaning step off and the data is recomputed from your original file."],
          ["Reproducible", "Download the cleaned data and the exact pandas code that produced it."],
        ].map(([title, body]) => (
          <div key={title}>
            <div className="text-sm font-semibold">{title}</div>
            <p className="mt-1 text-sm text-ink-2">{body}</p>
          </div>
        ))}
      </section>
    </div>
  );
}

function Dropzone({
  onFile,
  busy,
  progress,
  maxMb,
}: {
  onFile: (f: File | undefined) => void;
  busy: boolean;
  progress: number | null;
  maxMb: number;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    if (!busy) onFile(e.dataTransfer.files[0]);
  };

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={onDrop}
      className={cx(
        "rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-colors",
        over ? "border-accent bg-accent-soft" : "border-line bg-surface",
      )}
    >
      <input
        ref={input}
        type="file"
        accept={SUPPORTED_EXTENSIONS.join(",")}
        className="sr-only"
        onChange={(e) => {
          onFile(e.target.files?.[0]);
          e.target.value = "";
        }}
      />
      {progress !== null ? (
        <div className="mx-auto max-w-xs">
          <div className="mb-2 text-sm text-ink-2">Uploading… {Math.round(progress * 100)}%</div>
          <div className="h-2 overflow-hidden rounded-full bg-accent-track">
            <div className="h-full rounded-full bg-accent transition-[width]" style={{ width: `${progress * 100}%` }} />
          </div>
        </div>
      ) : (
        <>
          <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-accent-soft text-accent">
            <IconUpload size={22} />
          </div>
          <div className="font-medium">Drag a file here</div>
          <div className="mt-1 text-sm text-ink-3">CSV, TSV or Excel · up to {maxMb} MB</div>
          <Button variant="primary" className="mt-4" disabled={busy} onClick={() => input.current?.click()}>
            Choose a file
          </Button>
        </>
      )}
    </div>
  );
}
