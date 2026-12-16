import test from 'node:test'
import assert from 'node:assert/strict'
import {
  formatDiscoveredDateLabel,
  groupDiscoveredJobsByDate,
  toLocalDateKey,
} from '../frontend/src/utils/discoverDates.ts'
import type { DiscoveredJob } from '../frontend/src/types.ts'

function makeJob(overrides: Partial<DiscoveredJob>): DiscoveredJob {
  return {
    id: overrides.id ?? 'id-1',
    dedupe_key: overrides.dedupe_key ?? 'k-1',
    source_type: overrides.source_type ?? 'ashby',
    board_slug: null,
    external_id: null,
    company: overrides.company ?? 'Acme',
    title: overrides.title ?? 'Applied AI Engineer',
    location: 'London',
    remote_policy: 'Hybrid',
    salary: '',
    url: 'https://example.com',
    description: '',
    quick_score: overrides.quick_score !== undefined ? overrides.quick_score : 8.0,
    one_line_summary: '',
    flags: [],
    matched_query: '',
    status: 'new',
    triage_session_id: null,
    screening_cost: 0,
    screening_tokens: 0,
    first_seen_at: overrides.first_seen_at ?? '2026-12-08T10:00:00',
    last_seen_at: overrides.last_seen_at ?? '2026-12-08T10:00:00',
  }
}

test('formatDiscoveredDateLabel handles Today, Yesterday, and older dates', () => {
  const now = new Date(2026, 11, 8, 12, 0, 0) // Dec 8, 2026 local

  assert.equal(formatDiscoveredDateLabel('2026-12-08', now).label, 'Today')
  assert.equal(formatDiscoveredDateLabel('2026-12-07', now).label, 'Yesterday')

  const older = formatDiscoveredDateLabel('2026-12-03', now)
  assert.notEqual(older.label, 'Today')
  assert.notEqual(older.label, 'Yesterday')
  assert.ok(older.label.includes('Dec') && older.label.includes('3'))

  assert.equal(formatDiscoveredDateLabel('not-a-date', now).label, 'Unknown date')
})

test('groupDiscoveredJobsByDate groups newest date first and sorts by score within each day', () => {
  const now = new Date(2026, 11, 8, 15, 0, 0)
  const jobs: DiscoveredJob[] = [
    makeJob({ id: 'old-high', quick_score: 9.5, first_seen_at: '2026-12-06T09:00:00' }),
    makeJob({ id: 'today-low', quick_score: 6.5, first_seen_at: '2026-12-08T11:00:00' }),
    makeJob({ id: 'yesterday', quick_score: 7.5, first_seen_at: '2026-12-07T14:00:00' }),
    makeJob({ id: 'today-high', quick_score: 8.8, first_seen_at: '2026-12-08T08:00:00' }),
    makeJob({ id: 'today-null', quick_score: null, first_seen_at: '2026-12-08T12:00:00' }),
  ]

  const groups = groupDiscoveredJobsByDate(jobs, now)
  assert.deepEqual(
    groups.map((g) => g.label),
    ['Today', 'Yesterday', formatDiscoveredDateLabel('2026-12-06', now).label],
  )
  assert.deepEqual(
    groups[0].jobs.map((j) => j.id),
    ['today-high', 'today-low', 'today-null'],
  )
  assert.equal(groups[1].jobs[0].id, 'yesterday')
  assert.equal(groups[2].jobs[0].id, 'old-high')
})

test('toLocalDateKey handles invalid timestamps', () => {
  assert.equal(toLocalDateKey('invalid'), 'unknown')
  assert.match(toLocalDateKey('2026-12-08T10:00:00'), /^\d{4}-\d{2}-\d{2}$/)
})
