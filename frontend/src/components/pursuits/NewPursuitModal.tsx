import { useState } from 'react'
import { X } from 'lucide-react'

interface NewPursuitModalProps {
  onClose: () => void
  onCreate: (payload: {
    company: string
    role_title: string
    job_url?: string
    location?: string
    job_description?: string
  }) => Promise<void>
}

const inputCls =
  'w-full rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-200 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none'

export function NewPursuitModal({ onClose, onCreate }: NewPursuitModalProps) {
  const [company, setCompany] = useState('')
  const [roleTitle, setRoleTitle] = useState('')
  const [jobUrl, setJobUrl] = useState('')
  const [location, setLocation] = useState('')
  const [jd, setJd] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!company.trim() || !roleTitle.trim()) return
    setSubmitting(true)
    try {
      await onCreate({
        company: company.trim(),
        role_title: roleTitle.trim(),
        job_url: jobUrl.trim(),
        location: location.trim(),
        job_description: jd.trim(),
      })
      onClose()
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <form
        onSubmit={handleSubmit}
        className="w-full max-w-lg space-y-3 rounded-2xl border border-slate-800 bg-slate-900 p-5 shadow-2xl"
      >
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-100">Track New Active Pursuit</h3>
          <button type="button" onClick={onClose} className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-100">
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="grid gap-2.5 sm:grid-cols-2">
          <input required type="text" value={company} onChange={(e) => setCompany(e.target.value)} placeholder="Company name *" className={inputCls} />
          <input required type="text" value={roleTitle} onChange={(e) => setRoleTitle(e.target.value)} placeholder="Role title *" className={inputCls} />
          <input type="text" value={jobUrl} onChange={(e) => setJobUrl(e.target.value)} placeholder="Job posting URL" className={inputCls} />
          <input type="text" value={location} onChange={(e) => setLocation(e.target.value)} placeholder="Location / hybrid" className={inputCls} />
        </div>
        <textarea rows={6} value={jd} onChange={(e) => setJd(e.target.value)} placeholder="Paste Job Description (optional — you can add or edit later)" className={inputCls} />
        <div className="flex justify-end gap-2 pt-1">
          <button type="button" onClick={onClose} className="rounded-lg border border-slate-800 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800">
            Cancel
          </button>
          <button type="submit" disabled={submitting || !company.trim() || !roleTitle.trim()} className="rounded-lg bg-sky-500 px-4 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-40">
            {submitting ? 'Creating...' : 'Create Pursuit'}
          </button>
        </div>
      </form>
    </div>
  )
}
