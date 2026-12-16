import type { DiscoveredJob } from '../types'

export interface DiscoveredJobDateGroup {
  dateKey: string
  label: string
  dateText: string
  jobs: DiscoveredJob[]
}

export function toLocalDateKey(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return 'unknown'
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

export function formatDiscoveredDateLabel(
  isoOrDateKey: string,
  now: Date = new Date(),
): { label: string; dateText: string } {
  const isDateKey = /^\d{4}-\d{2}-\d{2}$/.test(isoOrDateKey)
  const target = isDateKey
    ? new Date(
        Number(isoOrDateKey.slice(0, 4)),
        Number(isoOrDateKey.slice(5, 7)) - 1,
        Number(isoOrDateKey.slice(8, 10)),
      )
    : new Date(isoOrDateKey)

  if (Number.isNaN(target.getTime())) {
    return { label: 'Unknown date', dateText: '' }
  }

  const startOfTarget = new Date(target.getFullYear(), target.getMonth(), target.getDate())
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const diffDays = Math.round((startOfToday.getTime() - startOfTarget.getTime()) / 86_400_000)

  const sameYear = target.getFullYear() === now.getFullYear()
  const dateText = target.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    ...(sameYear ? {} : { year: 'numeric' }),
  })

  if (diffDays === 0) return { label: 'Today', dateText }
  if (diffDays === 1) return { label: 'Yesterday', dateText }

  const fullLabel = target.toLocaleDateString(undefined, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    ...(sameYear ? {} : { year: 'numeric' }),
  })
  return { label: fullLabel, dateText }
}

export function groupDiscoveredJobsByDate(
  jobs: DiscoveredJob[],
  now: Date = new Date(),
): DiscoveredJobDateGroup[] {
  const buckets = new Map<string, DiscoveredJob[]>()

  for (const job of jobs) {
    const key = toLocalDateKey(job.first_seen_at)
    const list = buckets.get(key)
    if (list) list.push(job)
    else buckets.set(key, [job])
  }

  const sortedKeys = Array.from(buckets.keys()).sort((a, b) => {
    if (a === 'unknown') return 1
    if (b === 'unknown') return -1
    return b.localeCompare(a)
  })

  return sortedKeys.map((dateKey) => {
    const groupJobs = (buckets.get(dateKey) ?? []).slice().sort((a, b) => {
      const scoreA = a.quick_score ?? -1
      const scoreB = b.quick_score ?? -1
      if (scoreB !== scoreA) return scoreB - scoreA
      return b.first_seen_at.localeCompare(a.first_seen_at)
    })
    const { label, dateText } = formatDiscoveredDateLabel(dateKey, now)
    return { dateKey, label, dateText, jobs: groupJobs }
  })
}
