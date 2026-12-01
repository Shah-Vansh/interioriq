'use client'
// M44 HD render: ask the server to render the room's saved design in Blender (Cycles — real light bounce, real textures, draped bedding,
// decor) like a studio's V-Ray / D5 images. Renders run one at a time in the background; the finished image is saved to Design → Renders
// (and the client presentation). This panel queues a render and shows the queue live.
import { useEffect, useState } from 'react'
import { Clapperboard, Loader2, X } from 'lucide-react'
import { api, downloadFile } from '@/lib/api'
import { AuthImage } from '@/components/design/drawing-views'
import { Alert, btn, hasRole, Ok, Pill, useAction, useLoad, useRole } from '@/components/ui/kit'

interface Status { ready: boolean; assets: boolean; blender: string | null; message: string | null; qualities: Record<string, string> }
interface Job { id: string; room: string | null; view: string; quality: string; hour: number; status: string; progress: string | null; error: string | null
  document_id: string | null; version: number | null; created_at: string | null; started_at: string | null; finished_at: string | null }
const VIEW: Record<string, string> = { front: 'Facing the feature wall', corner: 'From a corner', door: 'From the door' }
const QUAL: Record<string, string> = { draft: 'Draft', good: 'Good (Full HD)', best: 'Best (2K)' }
const TONE: Record<string, string> = { QUEUED: 'stone', RUNNING: 'amber', DONE: 'green', FAILED: 'red', CANCELLED: 'stone' }
const mins = (a?: string | null, b?: string | null) => a ? Math.max(0, Math.round(((b ? new Date(b) : new Date()).getTime() - new Date(a).getTime()) / 60000)) : 0

export function HdRenderPanel({ roomId, onDone }: { roomId: string; onDone?: () => void }) {
  const role = useRole(); const can = hasRole(role, ['ADMIN', 'PROJECT_MANAGER', 'INTERIOR_DESIGNER'])
  const { data: st } = useLoad<Status>('/hd-render/status')
  const { data: jobs, reload } = useLoad<Job[]>(roomId ? `/rooms/${roomId}/hd-renders` : null, [roomId])
  const [f, setF] = useState({ view: 'front', quality: 'draft', hour: 11, lights: true })
  const a = useAction()
  const busy = (jobs ?? []).some(j => j.status === 'QUEUED' || j.status === 'RUNNING')
  useEffect(() => { if (!busy) return; const t = setInterval(() => { reload() }, 5000); return () => clearInterval(t) }, [busy, reload])
  const doneCount = (jobs ?? []).filter(j => j.status === 'DONE').length
  useEffect(() => { if (doneCount) onDone?.() }, [doneCount]) // eslint-disable-line react-hooks/exhaustive-deps
  const start = () => a.run('go', async () => { const j = await api.post<Job & { ahead: number }>(`/rooms/${roomId}/hd-render`, f); await reload()
    a.setOk(j.ahead ? `Queued — ${j.ahead} render(s) ahead of it.` : 'Rendering started — it keeps going if you leave this page.') })
  const cancel = (id: string) => a.run(id, async () => { await api.post(`/render-jobs/${id}/cancel`); await reload() })
  return <div className="bg-white border border-stone-200 rounded-lg p-4 space-y-3" data-testid="hd-render">
    <div className="flex items-start gap-2"><Clapperboard className="w-5 h-5 text-amber-700 mt-0.5" /><div>
      <p className="text-sm font-semibold">HD render</p>
      <p className="text-xs text-stone-500">A studio-quality image of this room&apos;s saved design — real light bounce, real marble, wood and fabric, draped bedding and decor,
        framed like an interior photographer&apos;s shot. It renders in the background (a few minutes on a fast PC, longer on a laptop) and lands in Renders and the client presentation.</p></div></div>
    {st && !st.ready && <Alert>{st.message}</Alert>}
    {st?.ready && !st.assets && <p className="text-xs text-amber-800">Tip: run <code>python -m app.render_assets fetch</code> once for real marble, wood, fabric and decor.</p>}
    {can && st?.ready && <div className="flex flex-wrap gap-2 items-end text-xs">
      <label className="space-y-0.5"><span className="block text-stone-500">View</span><select aria-label="Render view" value={f.view} onChange={e => setF({ ...f, view: e.target.value })} className="border border-stone-200 rounded px-2 py-1.5 bg-white">
        {Object.entries(VIEW).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
      <label className="space-y-0.5"><span className="block text-stone-500">Quality</span><select aria-label="Render quality" value={f.quality} onChange={e => setF({ ...f, quality: e.target.value })} className="border border-stone-200 rounded px-2 py-1.5 bg-white">
        {Object.entries(QUAL).map(([k, v]) => <option key={k} value={k}>{v}{st.qualities[k] ? ` · ${st.qualities[k]}` : ''}</option>)}</select></label>
      <label className="space-y-0.5"><span className="block text-stone-500">Time of day · {Math.floor(f.hour)}:{String(Math.round((f.hour % 1) * 60)).padStart(2, '0')}</span>
        <input type="range" aria-label="Render time of day" min={7} max={20} step={0.5} value={f.hour} onChange={e => setF({ ...f, hour: Number(e.target.value) })} className="w-32 accent-amber-700" /></label>
      <label className="flex items-center gap-1.5 pb-1.5"><input type="checkbox" checked={f.lights} onChange={e => setF({ ...f, lights: e.target.checked })} aria-label="Render with lights on" />Lights on</label>
      <button onClick={start} disabled={!roomId || !!a.busy} className={btn.primary}>{a.busy === 'go' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Clapperboard className="w-3.5 h-3.5" />}Start HD render</button>
    </div>}
    {a.error && <Alert>{a.error}</Alert>}{a.ok && <Ok>{a.ok}</Ok>}
    {(jobs ?? []).length > 0 && <div className="space-y-2" data-testid="render-queue">{(jobs ?? []).map(j => <div key={j.id} className="flex gap-3 items-center border-t border-stone-100 pt-2" data-job={j.status}>
      <div className="w-40 shrink-0 rounded overflow-hidden">{j.document_id ? <AuthImage docId={j.document_id} alt={`HD render ${j.view}`} /> :
        <div className="h-24 bg-stone-100 flex items-center justify-center text-[11px] text-stone-400">{j.status === 'RUNNING' ? <Loader2 className="w-4 h-4 animate-spin" /> : j.status.toLowerCase()}</div>}</div>
      <div className="text-xs space-y-0.5 min-w-0">
        <p className="font-medium">{VIEW[j.view] ?? j.view} · {QUAL[j.quality] ?? j.quality} · design v{j.version} <Pill tone={TONE[j.status]} label={j.status.toLowerCase()} /></p>
        <p className="text-stone-500 truncate">{j.status === 'FAILED' ? j.error : j.progress}{j.status === 'RUNNING' ? ` · ${mins(j.started_at)} min` : j.status === 'DONE' ? ` · took ${mins(j.started_at, j.finished_at)} min` : ''}</p>
        <div className="flex gap-1.5">{j.status === 'QUEUED' && can && <button onClick={() => cancel(j.id)} className={btn.small}><X className="w-3 h-3" />Cancel</button>}
          {j.document_id && <button onClick={() => downloadFile(`/documents/${j.document_id}/file`, `hd-render-${j.view}.jpg`).catch(() => {})} className={btn.small}>Download full size</button>}</div>
      </div></div>)}</div>}
  </div>
}

// M46 the whole home at once: queue an HD render of every designed room (rooms already rendered for their latest design are skipped)
// and watch them come in, room by room.
export function HomeRenderPanel({ projectId }: { projectId: string }) {
  const role = useRole(); const can = hasRole(role, ['ADMIN', 'PROJECT_MANAGER', 'INTERIOR_DESIGNER'])
  const { data: st } = useLoad<Status>('/hd-render/status')
  const { data: jobs, reload } = useLoad<Job[]>(projectId ? `/projects/${projectId}/hd-renders` : null, [projectId])
  const [views, setViews] = useState<string[]>(['front']); const [quality, setQuality] = useState('draft')
  const a = useAction()
  const busy = (jobs ?? []).some(j => j.status === 'QUEUED' || j.status === 'RUNNING')
  useEffect(() => { if (!busy) return; const t = setInterval(() => { reload() }, 5000); return () => clearInterval(t) }, [busy, reload])
  const count = (s: string) => (jobs ?? []).filter(j => j.status === s).length
  const start = () => a.run('all', async () => {
    const r = await api.post<{ queued: Job[]; skipped: { room: string; view?: string; reason: string }[] }>(`/projects/${projectId}/hd-render-all`, { views, quality })
    await reload()
    const why = r.skipped.map(s => `${s.room}${s.view ? ` (${VIEW[s.view] ?? s.view})` : ''}: ${s.reason}`).join(' · ')
    if (!r.queued.length) throw new Error(`Nothing new to render. ${why}`)
    a.setOk(`${r.queued.length} render(s) queued — they keep going if you leave this page.${why ? ` Skipped: ${why}` : ''}`) })
  const toggle = (v: string) => setViews(vs => vs.includes(v) ? (vs.length > 1 ? vs.filter(x => x !== v) : vs) : [...vs, v])
  return <div className="space-y-3" data-testid="home-renders">
    {st && !st.ready && <Alert>{st.message}</Alert>}
    {can && st?.ready && <div className="flex flex-wrap gap-3 items-end text-xs">
      <div className="space-y-0.5"><span className="block text-stone-500">Views of each room</span><div className="flex gap-3 pb-1">
        {Object.entries(VIEW).map(([k, v]) => <label key={k} className="flex items-center gap-1"><input type="checkbox" checked={views.includes(k)} onChange={() => toggle(k)} aria-label={`View ${v}`} />{v}</label>)}</div></div>
      <label className="space-y-0.5"><span className="block text-stone-500">Quality</span><select aria-label="Home render quality" value={quality} onChange={e => setQuality(e.target.value)} className="border border-stone-200 rounded px-2 py-1.5 bg-white">
        {Object.entries(QUAL).map(([k, v]) => <option key={k} value={k}>{v}{st.qualities[k] ? ` · ${st.qualities[k]}` : ''}</option>)}</select></label>
      <button onClick={start} disabled={!projectId || !!a.busy} className={btn.primary}>{a.busy === 'all' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Clapperboard className="w-3.5 h-3.5" />}Render every room</button>
    </div>}
    {a.error && <Alert>{a.error}</Alert>}{a.ok && <Ok>{a.ok}</Ok>}
    {(jobs ?? []).length > 0 && <>
      <p className="text-xs text-stone-500" data-testid="render-counts">{count('DONE')} done · {count('RUNNING')} rendering · {count('QUEUED')} waiting{count('FAILED') ? ` · ${count('FAILED')} failed` : ''}</p>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">{(jobs ?? []).filter(j => j.status !== 'CANCELLED').slice(0, 16).map(j => <div key={j.id} className="text-xs space-y-1" data-job={j.status}>
        <div className="rounded overflow-hidden">{j.document_id ? <AuthImage docId={j.document_id} alt={`${j.room} ${j.view}`} /> :
          <div className="h-24 bg-stone-100 flex items-center justify-center text-[11px] text-stone-400">{j.status === 'RUNNING' ? <Loader2 className="w-4 h-4 animate-spin" /> : j.status.toLowerCase()}</div>}</div>
        <p className="font-medium truncate">{j.room} · {VIEW[j.view] ?? j.view} <Pill tone={TONE[j.status]} label={j.status.toLowerCase()} /></p>
        <div className="flex gap-1.5">{j.status === 'QUEUED' && can && <button onClick={() => a.run(j.id, async () => { await api.post(`/render-jobs/${j.id}/cancel`); await reload() })} className={btn.small}><X className="w-3 h-3" />Cancel</button>}
          {j.document_id && <button onClick={() => downloadFile(`/documents/${j.document_id}/file`, `${(j.room ?? 'room').replace(/\s+/g, '-')}-${j.view}.jpg`).catch(() => {})} className={btn.small}>Full size</button>}</div>
      </div>)}</div></>}
  </div>
}
