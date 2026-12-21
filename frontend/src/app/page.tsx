"use client";

import { type CSSProperties, type FormEvent, type ReactNode, useEffect, useState } from "react";
import {
  ApiError,
  type JobView,
  approveJob,
  checkHealth,
  createJob,
  getJob,
  getMarkdown,
  pdfUrl,
} from "@/lib/api";

const STORAGE_KEY = "blogagent:job";

const STEPS = [
  { key: "plan", label: "Planning the outline", hint: "Choosing sections and search queries" },
  { key: "research", label: "Researching sources", hint: "Reading the web for facts" },
  { key: "write", label: "Writing the sections", hint: "Drafting from the research notes" },
  { key: "edit", label: "Editing", hint: "Checking claims and clarity" },
  { key: "pdf", label: "Building the PDF", hint: "Typesetting the final document" },
];

const IDEAS = [
  "How do vector databases work?",
  "A beginner's guide to Kubernetes",
  "Why sleep matters for learning",
  "The history of the printing press",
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

/* ───────── Icons ───────── */
const svgProps = {
  width: 18,
  height: 18,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": true,
} as const;

function IconDownload({ size = 18 }: { size?: number }) {
  return (
    <svg {...svgProps} width={size} height={size}>
      <path d="M12 3v12" />
      <path d="m7 11 5 5 5-5" />
      <path d="M5 21h14" />
    </svg>
  );
}
function IconCheck() {
  return (
    <svg {...svgProps} width={16} height={16}>
      <path d="m5 12.5 4.5 4.5L19 7" />
    </svg>
  );
}
function IconExternal() {
  return (
    <svg {...svgProps} width={16} height={16}>
      <path d="M14 4h6v6" />
      <path d="M20 4 10 14" />
      <path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5" />
    </svg>
  );
}
function IconCopy() {
  return (
    <svg {...svgProps} width={16} height={16}>
      <rect x="9" y="9" width="11" height="11" rx="2" />
      <path d="M5 15V6a2 2 0 0 1 2-2h9" />
    </svg>
  );
}
function IconSpark() {
  return (
    <svg {...svgProps} width={18} height={18}>
      <path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M18 6l-2.5 2.5M8.5 15.5 6 18" />
    </svg>
  );
}
function Logo() {
  return (
    <svg width="36" height="36" viewBox="0 0 32 32" aria-hidden="true">
      <defs>
        <linearGradient id="logo-g" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#ff9a62" />
          <stop offset="0.55" stopColor="#a78bfa" />
          <stop offset="1" stopColor="#5eead4" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="10" fill="url(#logo-g)" />
      <path
        d="M8 21c3.5-9 8.5-2 12-10M11.5 25c4-8 8.5-1.5 12-9.5"
        stroke="#07091a"
        strokeWidth="2.3"
        strokeLinecap="round"
        fill="none"
      />
    </svg>
  );
}

/* ───────── Small components ───────── */
function Notice({ tone, children }: { tone: "info" | "warn" | "error" | "ok"; children: ReactNode }) {
  return (
    <p role={tone === "error" ? "alert" : "status"} className={`notice notice-${tone}`}>
      {children}
    </p>
  );
}

function Slider({
  label,
  value,
  min,
  max,
  step = 1,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (v: number) => void;
}) {
  const pct = ((value - min) / (max - min)) * 100;
  return (
    <label className="field">
      <span className="field-row">
        <span className="field-label">{label}</span>
        <span className="field-value">{value}</span>
      </span>
      <input
        type="range"
        className="slider"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        style={{ "--fill": `${pct}%` } as CSSProperties}
      />
    </label>
  );
}

function Stepper({ job }: { job: JobView }) {
  if (job.status === "queued") {
    return (
      <div className="queue" role="status">
        <span className="pulse" />
        <div>
          <p className="queue-title">You are in the queue</p>
          <p className="muted small">
            {job.ahead > 0 ? `${job.ahead} ${job.ahead === 1 ? "post" : "posts"} ahead of you` : "Starting shortly"}
          </p>
        </div>
      </div>
    );
  }
  const found = STEPS.findIndex((s) => s.key === job.stage);
  const current = found === -1 ? 0 : found;
  return (
    <ol className="steps" aria-live="polite">
      {STEPS.map((step, i) => {
        const state = i < current ? "done" : i === current ? "active" : "todo";
        return (
          <li key={step.key} className={`step step-${state}`}>
            <span className="step-dot">{state === "done" ? <IconCheck /> : i + 1}</span>
            <div>
              <p className="step-label">{step.label}</p>
              {state === "active" && <p className="step-hint">{step.hint}</p>}
            </div>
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
  onReset,
}: {
  job: JobView;
  approving: boolean;
  onApprove: () => void;
  onReset: () => void;
}) {
  const [tab, setTab] = useState<"read" | "pdf">("read");
  const [markdown, setMarkdown] = useState<string | null>(null);
  const [mdError, setMdError] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let cancelled = false;
    getMarkdown(job.id)
      .then((text) => {
        if (!cancelled) setMarkdown(text);
      })
      .catch(() => {
        if (!cancelled) setMdError(true);
      });
    return () => {
      cancelled = true;
    };
  }, [job.id]);

  // The page header already shows the title, so drop the document's own H1.
  const body = markdown === null ? null : markdown.replace(/^\s*# .*\r?\n+/, "");
  const minutes = Math.max(1, Math.round(job.words / 220));

  async function copy() {
    if (!markdown) return;
    try {
      await navigator.clipboard.writeText(markdown);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      /* clipboard unavailable */
    }
  }

  return (
    <div className="rise">
      <header>
        <p className="eyebrow">Draft ready</p>
        <h2 className="result-title">{job.title}</h2>
        <ul className="chips">
          <li className="chip">{job.words} words</li>
          <li className="chip">
            {job.pages} {job.pages === 1 ? "page" : "pages"}
          </li>
          <li className="chip">~{minutes} min read</li>
          <li className={`chip ${job.editor_approved ? "chip-ok" : "chip-warn"}`}>
            {job.editor_approved ? "Editor approved" : "Editor flagged concerns"}
          </li>
        </ul>
      </header>

      <div className="toolbar">
        <div className="tabs" role="tablist" aria-label="Preview">
          <button type="button" role="tab" aria-selected={tab === "read"} className="tab" onClick={() => setTab("read")}>
            Read
          </button>
          <button type="button" role="tab" aria-selected={tab === "pdf"} className="tab" onClick={() => setTab("pdf")}>
            PDF
          </button>
        </div>
        <div className="toolbar-actions">
          {tab === "read" ? (
            <button type="button" className="btn btn-ghost btn-sm" onClick={copy} disabled={!markdown}>
              <IconCopy /> {copied ? "Copied" : "Copy text"}
            </button>
          ) : (
            <a className="btn btn-ghost btn-sm" href={pdfUrl(job.id)} target="_blank" rel="noreferrer">
              <IconExternal /> Open in new tab
            </a>
          )}
          {job.approved ? (
            <span className="badge-ok">
              <IconCheck /> Approved
            </span>
          ) : (
            <button type="button" className="btn btn-ok btn-sm" onClick={onApprove} disabled={approving}>
              {approving ? "Approving…" : "Approve"}
            </button>
          )}
        </div>
      </div>

      {!job.editor_approved && (
        <Notice tone="warn">
          The editor still had concerns after two revisions. Read it carefully before you approve.
        </Notice>
      )}

      <div className="panel">
        {tab === "read" ? (
          <article className="reader">
            {mdError ? (
              <Notice tone="error">Could not load the text preview. The PDF is still available.</Notice>
            ) : body === null ? (
              <div aria-busy="true">
                <div className="skeleton" style={{ width: "40%" }} />
                <div className="skeleton" />
                <div className="skeleton" />
                <div className="skeleton" style={{ width: "85%" }} />
              </div>
            ) : (
              <div className="md">
                <pre style={{ margin: 0, whiteSpace: "pre-wrap", font: "inherit" }}>{body}</pre>
              </div>
            )}
          </article>
        ) : (
          <iframe src={pdfUrl(job.id)} title="PDF preview" className="pdf-frame" />
        )}
      </div>

      <section className="cta">
        <h3>
          Your PDF is <span className="grad-text">ready</span>
        </h3>
        <p>
          {job.pages} {job.pages === 1 ? "page" : "pages"}, {job.words} words, typeset and ready to share.
        </p>
        <a className="btn btn-primary btn-lg" href={pdfUrl(job.id, true)} download>
          <IconDownload size={22} /> Download PDF
        </a>
        <div className="cta-links">
          <button type="button" className="btn btn-ghost btn-sm" onClick={onReset}>
            <IconSpark /> Write another post
          </button>
        </div>
      </section>
    </div>
  );
}

/* ───────── Page ───────── */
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
      const created = await createJob({ topic: topic.trim(), sections, words_per_section: words });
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
  const total = sections * words;

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <Logo />
          <span className="brand-name">
            Blog<span className="grad-text">Agent</span>
          </span>
        </div>
        <div className={`status ${server === "ready" ? "status-ok" : ""}`} role="status">
          <span className="status-dot" />
          {server === "ready" ? "Server online" : "Waking server…"}
        </div>
      </header>

      <main className={job?.status === "done" ? "container container-wide" : "container"}>
        {!job && (
          <section className="hero rise">
            <p className="eyebrow">Research · Write · Edit · PDF</p>
            <h1>
              Turn any topic into a <span className="grad-text">polished PDF</span>
            </h1>
            <p className="hero-sub">
              Give it a subject. A small team of AI agents researches the web, writes each section, edits the
              result and hands you a clean document.
            </p>
          </section>
        )}

        {server !== "ready" && (
          <Notice tone="info">
            Waking up the server. The free tier sleeps when idle, so this can take up to a minute.
          </Notice>
        )}
        {error && <Notice tone="error">{error}</Notice>}

        {!job && (
          <form onSubmit={onSubmit} className="card stack rise">
            <div>
              <label className="field-label" htmlFor="topic">
                What should we write about?
              </label>
              <input
                id="topic"
                className="input"
                style={{ marginTop: "0.55rem" }}
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                maxLength={200}
                placeholder="How do vector databases work?"
                autoComplete="off"
              />
              <div className="ideas">
                {IDEAS.map((idea) => (
                  <button key={idea} type="button" className="idea" onClick={() => setTopic(idea)}>
                    {idea}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid-2">
              <Slider label="Sections" value={sections} min={3} max={7} onChange={setSections} />
              <Slider label="Words per section" value={words} min={80} max={400} step={20} onChange={setWords} />
            </div>

            <div className="summary">
              About <strong>{total} words</strong> in total
            </div>

            <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={!canSubmit}>
              {submitting ? "Starting…" : "Write my post"}
            </button>
          </form>
        )}

        {job && active && (
          <section className="card rise">
            <p className="eyebrow">In progress</p>
            <h2 className="h2">Writing your post</h2>
            <p className="muted small" style={{ marginTop: "0.5rem" }}>
              This can take a few minutes. You can refresh the page and it will pick up where it left off.
            </p>
            <Stepper job={job} />
          </section>
        )}

        {job?.status === "failed" && (
          <section className="card stack rise">
            <Notice tone="error">{job.error ?? "The job failed."}</Notice>
            <button type="button" className="btn btn-ghost" onClick={reset}>
              Try again
            </button>
          </section>
        )}

        {job?.status === "done" && (
          <Result key={job.id} job={job} approving={approving} onApprove={onApprove} onReset={reset} />
        )}
      </main>

      <footer className="footer">Built with FastAPI, LangGraph and Next.js</footer>
    </div>
  );
}