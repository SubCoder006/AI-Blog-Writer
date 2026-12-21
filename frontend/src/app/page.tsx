"use client";

import { type FormEvent, useEffect, useState } from "react";
import {
  ApiError,
  type JobView,
  approveJob,
  checkHealth,
  createJob,
  getJob,
  pdfUrl,
} from "@/lib/api";

const STORAGE_KEY = "blogagent:job";

const STEPS = [
  { key: "plan", label: "Planning the outline" },
  { key: "research", label: "Researching sources" },
  { key: "write", label: "Writing the sections" },
  { key: "edit", label: "Editing" },
  { key: "pdf", label: "Building the PDF" },
];

function remember(id: string) {
  try {
    localStorage.setItem(STORAGE_KEY, id);
  } catch {
    /* storage unavailable */
  }
}

function forget() {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {
    /* storage unavailable */
  }
}

function recall(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function Progress({ job }: { job: JobView }) {
  if (job.status === "queued") {
    const wait = job.ahead > 0 ? ` (${job.ahead} ahead of you)` : "";
    return <p className="text-neutral-600 dark:text-neutral-300">Waiting in line{wait}…</p>;
  }
  const current = STEPS.findIndex((step) => step.key === job.stage);
  return (
    <ol className="space-y-2">
      {STEPS.map((step, i) => {
        const state = i < current ? "done" : i === current ? "active" : "todo";
        const mark = state === "done" ? "✓" : state === "active" ? "…" : "·";
        const style =
          state === "active"
            ? "font-semibold"
            : state === "done"
              ? "text-neutral-500"
              : "text-neutral-400";
        return (
          <li key={step.key} className={`flex gap-3 ${style}`}>
            <span className="w-4 text-center">{mark}</span>
            {step.label}
          </li>
        );
      })}
    </ol>
  );
}

function Result({
  job,
  approving,
  onApprove,
}: {
  job: JobView;
  approving: boolean;
  onApprove: () => void;
}) {
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-semibold">{job.title}</h2>
        <p className="text-sm text-neutral-500">
          {job.words} words · {job.pages} {job.pages === 1 ? "page" : "pages"}
        </p>
      </div>

      {job.editor_approved ? (
        <p className="rounded-lg bg-green-100 px-3 py-2 text-sm text-green-900 dark:bg-green-950 dark:text-green-200">
          The editor approved this draft.
        </p>
      ) : (
        <p className="rounded-lg bg-amber-100 px-3 py-2 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
          The editor still had concerns after two revisions. Read it carefully before you approve.
        </p>
      )}

      <div className="flex flex-wrap gap-3">
        <a
          href={pdfUrl(job.id, true)}
          className="rounded-lg bg-neutral-900 px-4 py-2 text-sm font-medium text-white dark:bg-white dark:text-neutral-900"
        >
          Download PDF
        </a>
        <a
          href={pdfUrl(job.id)}
          target="_blank"
          rel="noreferrer"
          className="rounded-lg border border-neutral-300 px-4 py-2 text-sm font-medium dark:border-neutral-700"
        >
          Open in new tab
        </a>
        {job.approved ? (
          <span className="rounded-lg bg-green-600 px-4 py-2 text-sm font-medium text-white">
            Approved ✓
          </span>
        ) : (
          <button
            type="button"
            onClick={onApprove}
            disabled={approving}
            className="rounded-lg border border-green-600 px-4 py-2 text-sm font-medium text-green-700 disabled:opacity-50 dark:text-green-400"
          >
            {approving ? "Approving…" : "Approve"}
          </button>
        )}
      </div>

      <iframe
        src={pdfUrl(job.id)}
        title="PDF preview"
        className="h-[75vh] w-full rounded-lg border border-neutral-300 dark:border-neutral-700"
      />
    </div>
  );
}

export default function Home() {
  const [server, setServer] = useState<"checking" | "waking" | "ready">("checking");
  const [topic, setTopic] = useState("");
  const [sections, setSections] = useState(5);
  const [words, setWords] = useState(200);
  const [submitting, setSubmitting] = useState(false);
  const [approving, setApproving] = useState(false);
  const [job, setJob] = useState<JobView | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Wake the free-tier backend and wait until it answers.
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const check = async () => {
      const ok = await checkHealth();
      if (cancelled) return;
      if (ok) {
        setServer("ready");
        return;
      }
      setServer("waking");
      timer = setTimeout(check, 4000);
    };
    void check();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, []);

  // Resume the last job after a page refresh.
  useEffect(() => {
    const saved = recall();
    if (!saved) return;
    let cancelled = false;
    getJob(saved)
      .then((found) => {
        if (!cancelled) setJob(found);
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 404) forget();
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Poll while the job is queued or running.
  const jobId = job?.id;
  const active = job?.status === "queued" || job?.status === "running";
  useEffect(() => {
    if (!jobId || !active) return;
    let cancelled = false;
    let failures = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      try {
        const next = await getJob(jobId);
        if (cancelled) return;
        failures = 0;
        setJob(next);
        if (next.status === "queued" || next.status === "running") {
          timer = setTimeout(tick, 3000);
        }
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 404) {
          forget();
          setJob(null);
          setError("The server restarted and lost this job. Please start a new one.");
          return;
        }
        failures += 1;
        if (failures >= 5) {
          setError("Lost contact with the server. Refresh the page to try again.");
          return;
        }
        timer = setTimeout(tick, 4000);
      }
    };
    timer = setTimeout(tick, 2000);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [jobId, active]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const created = await createJob({
        topic: topic.trim(),
        sections,
        words_per_section: words,
      });
      remember(created.id);
      setJob(created);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong.");
    } finally {
      setSubmitting(false);
    }
  }

  async function onApprove() {
    if (!job) return;
    setApproving(true);
    try {
      setJob(await approveJob(job.id));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not approve.");
    } finally {
      setApproving(false);
    }
  }

  function reset() {
    forget();
    setJob(null);
    setError(null);
  }

  const canSubmit = server === "ready" && !submitting && topic.trim().length >= 3;

  return (
    <main className="mx-auto max-w-3xl px-4 py-10">
      <h1 className="text-3xl font-bold">Blog Agent</h1>
      <p className="mt-1 text-neutral-500">
        Give it a topic. It researches, writes, edits and hands you a PDF.
      </p>

      {server !== "ready" && (
        <p className="mt-6 rounded-lg bg-blue-100 px-3 py-2 text-sm text-blue-900 dark:bg-blue-950 dark:text-blue-200">
          Waking up the server. The free tier sleeps when idle, so this can take up to a minute.
        </p>
      )}

      {error && (
        <p className="mt-6 rounded-lg bg-red-100 px-3 py-2 text-sm text-red-900 dark:bg-red-950 dark:text-red-200">
          {error}
        </p>
      )}

      <section className="mt-8">
        {!job && (
          <form onSubmit={onSubmit} className="space-y-6">
            <label className="block">
              <span className="text-sm font-medium">Topic</span>
              <input
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                maxLength={200}
                placeholder="How do vector databases work?"
                className="mt-1 w-full rounded-lg border border-neutral-300 bg-transparent px-3 py-2 dark:border-neutral-700"
              />
            </label>

            <label className="block">
              <span className="text-sm font-medium">Sections: {sections}</span>
              <input
                type="range"
                min={3}
                max={7}
                value={sections}
                onChange={(e) => setSections(Number(e.target.value))}
                className="mt-1 w-full"
              />
            </label>

            <label className="block">
              <span className="text-sm font-medium">Words per section: {words}</span>
              <input
                type="range"
                min={80}
                max={400}
                step={20}
                value={words}
                onChange={(e) => setWords(Number(e.target.value))}
                className="mt-1 w-full"
              />
            </label>

            <p className="text-sm text-neutral-500">About {sections * words} words in total.</p>

            <button
              type="submit"
              disabled={!canSubmit}
              className="rounded-lg bg-neutral-900 px-5 py-2 font-medium text-white disabled:opacity-40 dark:bg-white dark:text-neutral-900"
            >
              {submitting ? "Starting…" : "Write my post"}
            </button>
          </form>
        )}

        {job && (job.status === "queued" || job.status === "running") && (
          <div className="space-y-4">
            <p className="text-sm text-neutral-500">
              Topic: <span className="font-medium">{topic || "your topic"}</span>. This can take a
              few minutes. You can refresh the page and it will pick up where it left off.
            </p>
            <Progress job={job} />
          </div>
        )}

        {job?.status === "failed" && (
          <div className="space-y-4">
            <p className="rounded-lg bg-red-100 px-3 py-2 text-sm text-red-900 dark:bg-red-950 dark:text-red-200">
              {job.error ?? "The job failed."}
            </p>
            <button
              type="button"
              onClick={reset}
              className="rounded-lg border border-neutral-300 px-4 py-2 text-sm dark:border-neutral-700"
            >
              Try again
            </button>
          </div>
        )}

        {job?.status === "done" && (
          <div className="space-y-6">
            <Result job={job} approving={approving} onApprove={onApprove} />
            <button
              type="button"
              onClick={reset}
              className="rounded-lg border border-neutral-300 px-4 py-2 text-sm dark:border-neutral-700"
            >
              Write another post
            </button>
          </div>
        )}
      </section>
    </main>
  );
}