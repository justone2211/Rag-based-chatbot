"use client";

import { Fragment, useEffect, useRef, useState } from "react";
import type { ChatMessage, Source } from "@/lib/types";

interface Props {
  messages: ChatMessage[];
  asking: boolean;
  canAsk: boolean;
  scopeLabel: string;
  onAsk: (question: string) => void;
  onOpenSource: (source: Source) => void;
}

const CITE_SPLIT = /(\[\d+(?:\s*,\s*\d+)*\])/;
const CITE_ONLY = /^\[\d+(?:\s*,\s*\d+)*\]$/;

function AnswerText({ text }: { text: string }) {
  return (
    <p className="answer">
      {text.split(CITE_SPLIT).map((part, i) =>
        CITE_ONLY.test(part) ? (
          <mark key={i} className="cite">{part}</mark>
        ) : (
          <Fragment key={i}>{part}</Fragment>
        ),
      )}
    </p>
  );
}

export default function ChatPanel({ messages, asking, canAsk, scopeLabel, onAsk, onOpenSource }: Props) {
  const [input, setInput] = useState("");
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, asking]);

  const submit = () => {
    const q = input.trim();
    if (!q || asking || !canAsk) return;
    setInput("");
    onAsk(q);
  };

  return (
    <main className="chat">
      <div className="thread" aria-live="polite">
        {messages.length === 0 && (
          <div className="empty">
            <h2>{canAsk ? "What do you want to know?" : "Add a PDF to begin"}</h2>
            <p className="muted">
              {canAsk
                ? "Ask about anything in your documents. Each claim in the answer links to the page it was taken from."
                : "Once a document finishes indexing you can ask questions about it here."}
            </p>
          </div>
        )}

        {messages.map((m, i) =>
          m.role === "user" ? (
            <div key={i} className="msg msg-user">{m.content}</div>
          ) : (
            <div key={i} className={`msg msg-bot${m.isError ? " is-error" : ""}`}>
              <AnswerText text={m.content} />
              {m.sources && m.sources.length > 0 && (
                <ul className="sources">
                  {m.sources.map((s) => (
                    <li key={s.index} className="source">
                      <div className="source-head">
                        <span className="source-ref">
                          <mark className="cite">[{s.index}]</mark> {s.filename}, page {s.page}
                        </span>
                        <button className="link-btn" onClick={() => onOpenSource(s)}>
                          Open page {s.page}
                        </button>
                      </div>
                      <details>
                        <summary>Show passage</summary>
                        <blockquote>{s.snippet}</blockquote>
                      </details>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ),
        )}

        {asking && <div className="msg msg-bot muted">Searching your documents…</div>}
        <div ref={endRef} />
      </div>

      <div className="composer">
        <span className="scope small muted">{scopeLabel}</span>
        <div className="composer-row">
          <textarea
            value={input}
            rows={2}
            placeholder={canAsk ? "Ask a question about your documents" : "Upload a PDF first"}
            disabled={!canAsk}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                submit();
              }
            }}
          />
          <button className="send" onClick={submit} disabled={!canAsk || asking || !input.trim()}>
            Ask
          </button>
        </div>
      </div>
    </main>
  );
}
