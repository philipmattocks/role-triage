import { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Check, Copy, ExternalLink, MessageSquareQuote } from 'lucide-react'
import type { MessageRecord } from '../types'

function extractDraftReply(markdown: string): string | null {
  const idx = markdown.search(/verdict|draft(?:\s+a)?\s+(?:short\s+)?reply|suggested\s+reply/i)
  if (idx === -1) return null
  const tail = markdown.slice(idx)

  // Prefer fenced code block or blockquote inside the verdict/reply section
  const fenceMatch = tail.match(/```(?:\w+)?\n([\s\S]*?)```/)
  if (fenceMatch && fenceMatch[1].trim().length > 25) {
    return fenceMatch[1].trim()
  }

  const quoteLines = tail
    .split('\n')
    .filter((l) => l.trim().startsWith('>'))
    .map((l) => l.replace(/^\s*>\s?/, ''))
    .join('\n')
    .trim()
  if (quoteLines.length > 25) {
    return quoteLines
  }
  return null
}

function formatUsage(usage: Record<string, unknown> | null): string | null {
  if (!usage) return null
  const inTok = usage.input_tokens ?? usage.prompt_tokens
  const outTok = usage.output_tokens ?? usage.completion_tokens
  const outDetails = (usage.output_tokens_details ?? usage.completion_tokens_details) as
    | Record<string, unknown>
    | undefined
  const reasTok = outDetails?.reasoning_tokens
  const cost = usage.cost
  const costDetails = usage.cost_details as Record<string, unknown> | undefined
  const toolCost = costDetails?.server_tool_cost
  const bits: string[] = []
  if (typeof inTok === 'number' && typeof outTok === 'number') {
    let tokStr = `${inTok.toLocaleString()} in / ${outTok.toLocaleString()} out tokens`
    if (typeof reasTok === 'number' && reasTok > 0) {
      tokStr += ` (${reasTok.toLocaleString()} reasoning)`
    }
    bits.push(tokStr)
  }
  if (typeof cost === 'number') {
    let costStr = `$${cost < 0.01 ? cost.toFixed(4) : cost.toFixed(3)}`
    if (typeof toolCost === 'number' && toolCost > 0) {
      costStr += ` (incl. $${toolCost.toFixed(4)} search/fetch)`
    }
    bits.push(costStr)
  }
  return bits.length ? bits.join(' · ') : null
}

export function MessageCard({ message }: { message: MessageRecord }) {
  const [copiedFull, setCopiedFull] = useState(false)
  const [copiedReply, setCopiedReply] = useState(false)

  const draftReply = message.role === 'assistant' ? extractDraftReply(message.content) : null
  const usageLabel = message.role === 'assistant' ? formatUsage(message.usage) : null

  const copyText = async (text: string, which: 'full' | 'reply') => {
    try {
      await navigator.clipboard.writeText(text)
      if (which === 'full') {
        setCopiedFull(true)
        setTimeout(() => setCopiedFull(false), 1800)
      } else {
        setCopiedReply(true)
        setTimeout(() => setCopiedReply(false), 1800)
      }
    } catch {
      // ignore clipboard error
    }
  }

  if (message.role === 'user') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl border border-sky-500/25 bg-sky-500/10 px-4 py-3 text-sm text-slate-100">
          <div className="whitespace-pre-wrap break-words">{message.content}</div>
        </div>
      </div>
    )
  }

  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/75 p-5 shadow-sm">
      <div className="markdown-body">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            a: ({ ...props }) => (
              <a {...props} target="_blank" rel="noopener noreferrer" />
            ),
          }}
        >
          {message.content}
        </ReactMarkdown>
      </div>

      {message.citations && message.citations.length > 0 && (
        <div className="mt-4 border-t border-slate-800 pt-3">
          <p className="mb-1.5 text-[11px] font-medium text-slate-400">Sources</p>
          <div className="flex flex-wrap gap-1.5">
            {message.citations.map((c) => {
              let label = c.title
              if (!label) {
                try {
                  label = new URL(c.url).hostname.replace(/^www\./, '')
                } catch {
                  label = c.url
                }
              }
              return (
                <a
                  key={c.url}
                  href={c.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex max-w-xs items-center gap-1 truncate rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-[11px] text-sky-300 hover:border-sky-500/40"
                >
                  <ExternalLink className="h-3 w-3 shrink-0" />
                  <span className="truncate">{label}</span>
                </a>
              )
            })}
          </div>
        </div>
      )}

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-3 text-[11px] text-slate-500">
        <div className="flex flex-wrap items-center gap-2">
          {message.model && <span className="font-mono text-slate-400">{message.model}</span>}
          {usageLabel && <span>· {usageLabel}</span>}
        </div>
        <div className="flex items-center gap-1.5">
          {draftReply && (
            <button
              onClick={() => copyText(draftReply, 'reply')}
              className="inline-flex items-center gap-1 rounded-md border border-sky-500/30 bg-sky-500/10 px-2 py-1 text-[11px] font-medium text-sky-300 hover:bg-sky-500/20"
            >
              {copiedReply ? <Check className="h-3 w-3" /> : <MessageSquareQuote className="h-3 w-3" />}
              {copiedReply ? 'Reply copied' : 'Copy drafted reply'}
            </button>
          )}
          <button
            onClick={() => copyText(message.content, 'full')}
            className="inline-flex items-center gap-1 rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-[11px] text-slate-300 hover:border-slate-700"
          >
            {copiedFull ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
            {copiedFull ? 'Copied' : 'Copy'}
          </button>
        </div>
      </div>
    </div>
  )
}
