import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Loader2, Send, Sparkles, Square } from 'lucide-react'
import type { MessageRecord, PursuitDetail } from '../../types'
import { MessageCard } from '../MessageCard'

interface Props {
  pursuit: PursuitDetail
  draftPrompt: string
  onClearDraftPrompt: () => void
  isStreaming: boolean
  streamingContent: string
  streamingStatus: string | null
  apiKeyConfigured: boolean
  onSendMessage: (content: string) => void
  onStopStreaming: () => void
}

const QUICK_PROMPTS = [
  'Give me a sharp 90-second answer to "Why this company and this role?"',
  'Run a mock interview for my next stage — ask one question at a time and critique my answers.',
  'Quiz me on my key gaps for this role, starting with the highest priority topic.',
  'Which of my example projects should I lead with and what metrics should I highlight?',
]

export function PursuitCoachTab({
  pursuit,
  draftPrompt,
  onClearDraftPrompt,
  isStreaming,
  streamingContent,
  streamingStatus,
  apiKeyConfigured,
  onSendMessage,
  onStopStreaming,
}: Props) {
  const [input, setInput] = useState('')
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (draftPrompt) {
      setInput(draftPrompt)
      onClearDraftPrompt()
    }
  }, [draftPrompt, onClearDraftPrompt])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [pursuit.messages.length, streamingContent, streamingStatus])

  const submit = (e?: React.FormEvent) => {
    e?.preventDefault()
    if (!input.trim() || isStreaming || !apiKeyConfigured) return
    onSendMessage(input.trim())
    setInput('')
  }

  return (
    <div className="mx-auto flex h-full max-w-3xl flex-col">
      <div className="flex-1 space-y-4 pb-4">
        {pursuit.messages.length === 0 && !isStreaming && (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5 text-center">
            <Sparkles className="mx-auto h-5 w-5 text-sky-400" />
            <h3 className="mt-2 text-sm font-semibold text-slate-100">Role & Interview Coach</h3>
            <p className="mt-1 text-xs text-slate-400">
              Knows your CV, project deep-dives, JD, positioning brief, interview debriefs, and study topics.
            </p>
            <div className="mt-4 flex flex-wrap justify-center gap-2">
              {QUICK_PROMPTS.map((qp) => (
                <button
                  key={qp}
                  type="button"
                  onClick={() => setInput(qp)}
                  className="rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1.5 text-left text-[11px] text-slate-300 hover:border-sky-500/40 hover:text-sky-200"
                >
                  {qp}
                </button>
              ))}
            </div>
          </div>
        )}

        {pursuit.messages.map((m) => (
          <MessageCard
            key={m.id}
            message={{
              id: m.id,
              session_id: m.pursuit_id,
              role: m.role,
              content: m.content,
              citations: m.citations,
              model: m.model,
              usage: m.usage,
              created_at: m.created_at,
            } satisfies MessageRecord}
          />
        ))}

        {isStreaming && (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/75 p-5 shadow-sm">
            {streamingStatus && (
              <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-sky-500/30 bg-sky-500/10 px-3 py-1 text-xs text-sky-300">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                {streamingStatus}
              </div>
            )}
            {streamingContent ? (
              <div className="markdown-body">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{streamingContent}</ReactMarkdown>
              </div>
            ) : (
              !streamingStatus && (
                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Thinking...
                </div>
              )
            )}
          </div>
        )}
        <div ref={endRef} />
      </div>

      <form onSubmit={submit} className="sticky bottom-0 border-t border-slate-800 bg-slate-950/95 pt-3 pb-1">
        <div className="flex items-end gap-2">
          <textarea
            rows={2}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                submit()
              }
            }}
            placeholder="Ask anything about this role, practice an answer, or request a mock interview..."
            className="flex-1 resize-none rounded-xl border border-slate-800 bg-slate-900 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none"
          />
          {isStreaming ? (
            <button type="button" onClick={onStopStreaming} className="inline-flex h-11 items-center gap-1.5 rounded-xl border border-rose-500/40 bg-rose-500/15 px-3.5 text-xs font-medium text-rose-200">
              <Square className="h-3.5 w-3.5 fill-current" />
              Stop
            </button>
          ) : (
            <button type="submit" disabled={!input.trim() || !apiKeyConfigured} className="inline-flex h-11 items-center rounded-xl bg-sky-500 px-4 text-sm font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-40">
              <Send className="h-4 w-4" />
            </button>
          )}
        </div>
      </form>
    </div>
  )
}
