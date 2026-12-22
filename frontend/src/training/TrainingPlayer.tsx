"use client";

/**
 * Training player (T-03-T15): the session's recording (`NUMO9_TRAINING_VIDEOS`, any URL the
 * browser can play) with English captions when published, the chapters — each a button that
 * jumps the video there, the current one marked as it plays — the transcript, and the person's
 * "I've watched this session" tick. A session whose recording isn't published shows an empty
 * state with its chapters and a link to the script. `?t=<seconds>` (from "Watch how" links)
 * starts at that point.
 */
import { BUTTON_BASE, Checkbox, EmptyState, ExplainPanel } from "@numo9/ui";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { docsUrl } from "@/help/search";
import { useFormatMessage } from "@/i18n";

import { chapterAt, clock, getSession, setWatched, type SessionDetail } from "./api";
import { m } from "./messages";

export function TrainingPlayer({ session, start = 0 }: { session: string; start?: number }) {
  const fm = useFormatMessage();
  const video = useRef<HTMLVideoElement>(null);
  const [detail, setDetail] = useState<SessionDetail | "loading" | "missing" | "error">("loading");
  const [time, setTime] = useState(start);
  const [transcript, setTranscript] = useState<string | null | "error">(null);
  const [announce, setAnnounce] = useState("");

  useEffect(() => {
    let alive = true;
    void getSession(session).then((result) => {
      if (!alive) return;
      if (result.status === 200) setDetail(result.body);
      else setDetail(result.status === 404 ? "missing" : "error");
    });
    return () => {
      alive = false;
    };
  }, [session]);

  const url = typeof detail === "object" ? detail.recording?.transcript : undefined;
  useEffect(() => {
    if (!url) return;
    let alive = true;
    fetch(url)
      .then((response) => (response.ok ? response.text() : Promise.reject(new Error("transcript"))))
      .then((text) => alive && setTranscript(text))
      .catch(() => alive && setTranscript("error"));
    return () => {
      alive = false;
    };
  }, [url]);

  if (detail === "loading") return <p className="text-sm text-fg-muted">{fm(m.loading)}</p>;
  if (detail === "missing" || detail === "error") {
    return (
      <ExplainPanel
        kind="notFound"
        headingLevel={1}
        title={fm(detail === "missing" ? m.notFound : m.error)}
        body={null}
        actions={[
          <Link
            key="back"
            href="/help/training"
            className={`${BUTTON_BASE} min-h-touch-target border border-border-strong px-4 text-sm`}
          >
            {fm(m.back)}
          </Link>,
        ]}
      />
    );
  }

  const current = chapterAt(detail.chapters, time);
  const seek = (seconds: number) => {
    setTime(seconds);
    if (video.current) {
      video.current.currentTime = seconds;
      void video.current.play?.()?.catch(() => undefined);
    }
  };
  const toggle = async (watched: boolean) => {
    const result = await setWatched(detail.id, watched);
    if (result.status === 200) {
      setDetail({ ...detail, watched });
      setAnnounce(fm(m.savedWatched, { watched: String(watched) }));
    } else {
      setAnnounce(fm(m.saveError));
    }
  };

  return (
    <article className="flex flex-col gap-4">
      <Link href="/help/training" className="text-sm underline">
        {fm(m.back)}
      </Link>
      <h1 className="text-2xl font-semibold tracking-tight text-fg">
        {fm(m.sessionName, { id: detail.id, title: detail.title })}
      </h1>
      <p className="max-w-3xl text-sm text-fg-muted">{detail.audience}</p>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(16rem,1fr)]">
        <div className="flex flex-col gap-3">
          {detail.recording ? (
            <video
              ref={video}
              controls
              preload="metadata"
              className="w-full rounded bg-black"
              aria-label={fm(m.videoLabel, { title: detail.title })}
              poster={detail.recording.poster}
              onLoadedMetadata={(event) => {
                if (start > 0) event.currentTarget.currentTime = start;
              }}
              onTimeUpdate={(event) => setTime(event.currentTarget.currentTime)}
              data-testid="training-video"
            >
              <source src={detail.recording.video} />
              {detail.recording.captions ? (
                <track
                  kind="captions"
                  src={detail.recording.captions}
                  srcLang="en"
                  label={fm(m.captions)}
                  default
                />
              ) : null}
            </video>
          ) : (
            <EmptyState
              headingLevel={2}
              title={fm(m.emptyTitle)}
              body={fm(m.emptyBody)}
              actions={[
                <a
                  key="script"
                  href={docsUrl(detail.script)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={`${BUTTON_BASE} min-h-touch-target border border-border-strong px-4 text-sm`}
                >
                  {fm(m.script)}
                </a>,
              ]}
            />
          )}
          <Checkbox
            checked={detail.watched}
            onCheckedChange={(value) => void toggle(value === true)}
            label={fm(m.markWatched)}
          />
          <p className="sr-only" aria-live="polite">
            {announce}
          </p>
          <section>
            <h2 className="text-lg font-semibold">{fm(m.transcript)}</h2>
            {transcript === "error" ? (
              <p className="text-sm text-fg-muted">{fm(m.transcriptError)}</p>
            ) : transcript ? (
              <div className="max-h-72 overflow-y-auto whitespace-pre-wrap rounded border border-border p-3 text-sm">
                {transcript}
              </div>
            ) : (
              <p className="text-sm text-fg-muted">{fm(m.transcriptMissing)}</p>
            )}
          </section>
        </div>
        <nav aria-labelledby="training-chapters">
          <h2 id="training-chapters" className="text-lg font-semibold">
            {fm(m.chapters)}
          </h2>
          <ol className="mt-2 flex flex-col gap-1">
            {detail.chapters.map((chapter, index) => (
              <li key={chapter.start}>
                <button
                  type="button"
                  disabled={!detail.recording}
                  onClick={() => seek(chapter.start)}
                  aria-current={detail.recording && index === current ? "step" : undefined}
                  aria-label={fm(m.playFrom, { time: clock(chapter.start), title: chapter.title })}
                  className={`flex w-full gap-3 rounded px-2 py-1.5 text-start text-sm ${
                    detail.recording && index === current ? "bg-surface-sunken font-semibold" : ""
                  }`}
                >
                  <span className="w-12 shrink-0 tabular-nums text-fg-muted">
                    {clock(chapter.start)}
                  </span>
                  <span>{chapter.title}</span>
                </button>
              </li>
            ))}
          </ol>
        </nav>
      </div>
    </article>
  );
}
