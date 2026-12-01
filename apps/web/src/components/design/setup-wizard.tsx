'use client'
// M43 Start here — the whole job in order, for one home: 1 project · 2 every room with its size (feet-inches or mm) and site photos ·
// 3 doors, windows, room shape, beams · 4 design options per room (or the whole home in one style) · 5 colours & laminates · 6 drawings,
// CAD (one ZIP for the whole home), HD photos of every room in one click, and the presentation. Each step shows how far the home is (from the server's data) and links to the screen that does it.
import { useEffect, useState } from 'react'
import Link from 'next/link'
import { Camera, CheckCircle2, Circle, Download, FileText, Loader2, Plus, Ruler } from 'lucide-react'
import { api, downloadFile, type Project } from '@/lib/api'
import { parseLength, ftin } from '@/lib/units'
import { HomeRenderPanel } from '@/components/design/hd-render'
import { Alert, btn, Card, Empty, Field, hasRole, input, Ok, PageHeader, useAction, useLoad, useRole } from '@/components/ui/kit'

interface PlanRoom { id: string; name: string; room_type: string; L: number | null; W: number | null; H: number | null; openings: unknown[]; design_version: number | null
  materials?: Record<string, unknown> | null; finishes?: unknown }
interface Plan { rooms: PlanRoom[]; room_types: string[] }
interface Row { name: string; type: string; L: string; W: string; H: string; photos: File[] }
const nice = (t: string) => t.replace(/_/g, ' ').toLowerCase().replace(/^\w/, c => c.toUpperCase())
const blank = (): Row => ({ name: '', type: 'BEDROOM', L: '', W: '', H: '', photos: [] })

export function SetupWizard() {
  const role = useRole(); const can = hasRole(role, ['ADMIN', 'PROJECT_MANAGER', 'INTERIOR_DESIGNER', 'SITE_ENGINEER'])
  const { data: projects, reload: reloadProjects } = useLoad<Project[]>('/projects')
  const [pid, setPid] = useState('')
  useEffect(() => { if (!pid && projects?.length) setPid(projects[0].id) }, [projects, pid])
  const { data: plan, reload } = useLoad<Plan>(pid ? `/projects/${pid}/home-plan` : null, [pid])
  const [np, setNp] = useState({ number: '', name: '' })
  const [unit, setUnit] = useState<'ft' | 'mm'>('ft')
  const [rows, setRows] = useState<Row[]>([blank()])
  const a = useAction()

  const createProject = (e: React.FormEvent) => { e.preventDefault(); a.run('proj', async () => {
    const p = await api.post<Project>('/projects', { project_number: np.number.trim(), name: np.name.trim() }); setNp({ number: '', name: '' }); await reloadProjects(); setPid(p.id) }, 'Project created') }
  const saveRooms = () => a.run('rooms', async () => {
    const todo = rows.filter(r => r.name.trim())
    for (const r of todo) {
      const L = parseLength(r.L, unit), W = parseLength(r.W, unit), H = r.H.trim() ? parseLength(r.H, unit) : null
      if (!L || !W) throw new Error(`${r.name}: enter length and width (e.g. ${unit === 'ft' ? `12'6" or 12.5` : '3800'})`)
      if (L < 600 || W < 600 || L > 30000 || W > 30000) throw new Error(`${r.name}: ${ftin(L)} × ${ftin(W)} doesn't look like a room — check the unit`)
      if (H !== null && (!H || H < 1800 || H > 9000)) throw new Error(`${r.name}: ceiling height looks wrong`)
    }
    for (const r of todo) {
      const room = await api.post<{ id: string }>(`/projects/${pid}/rooms`, { name: r.name.trim(), room_type: r.type })
      for (const [label, v] of [['Length', parseLength(r.L, unit)], ['Width', parseLength(r.W, unit)], ['Ceiling Height', r.H.trim() ? parseLength(r.H, unit) : 2900]] as const)
        await api.put(`/rooms/${room.id}/measurements`, { label, value: v, source: 'USER_VERIFIED' })
      for (const f of r.photos) { const fd = new FormData(); fd.append('file', f); fd.append('category', 'SITE_PHOTO'); fd.append('room_id', room.id); await api.upload(`/projects/${pid}/documents`, fd) }
    }
    setRows([blank()]); await reload()
  }, 'Rooms saved with their sizes and photos')
  const set = (i: number, k: keyof Row, v: string | File[]) => setRows(rs => rs.map((r, j) => j === i ? { ...r, [k]: v } : r))

  const rooms = plan?.rooms ?? []
  const measured = rooms.filter(r => r.L && r.W), withOps = rooms.filter(r => (r.openings ?? []).length), designed = rooms.filter(r => r.design_version), coloured = rooms.filter(r => r.materials && Object.keys(r.materials).length)
  const Step = ({ n, title, done, children }: { n: number; title: string; done: boolean; children: React.ReactNode }) => <Card title={<span className="flex items-center gap-2" data-step={n}>
    {done ? <CheckCircle2 className="w-4 h-4 text-green-600" /> : <Circle className="w-4 h-4 text-stone-300" />}<span>{n} · {title}</span></span>}>{children}</Card>

  return <div className="space-y-4 max-w-[1200px]">
    <PageHeader title="Start here" subtitle="One home, start to finish: rooms and sizes → doors, windows and shape → design options → colours & laminates → drawings, CAD and 3D." />
    {a.error && <Alert>{a.error}</Alert>}{a.ok && <Ok>{a.ok}</Ok>}
    <Step n={1} title="Project" done={!!pid}>
      <div className="flex gap-3 flex-wrap items-end">
        <Field label="Home / project"><select aria-label="Project" value={pid} onChange={e => setPid(e.target.value)} className={input + ' w-72'}>
          {(projects ?? []).map(p => <option key={p.id} value={p.id}>{p.project_number} · {p.name}</option>)}</select></Field>
        {can && <form onSubmit={createProject} className="flex gap-2 items-end">
          <Field label="…or a new one: number"><input aria-label="New project number" value={np.number} onChange={e => setNp({ ...np, number: e.target.value })} className={input + ' w-36'} placeholder="HOME-12" /></Field>
          <Field label="Name"><input aria-label="New project name" value={np.name} onChange={e => setNp({ ...np, name: e.target.value })} className={input + ' w-48'} placeholder="Shah residence" /></Field>
          <button className={btn.ghost} disabled={!np.number.trim() || !np.name.trim() || !!a.busy}><Plus className="w-3.5 h-3.5" />Create</button></form>}
      </div>
    </Step>
    {pid && <>
      <Step n={2} title="Rooms, sizes and photos" done={rooms.length > 0 && measured.length === rooms.length}>
        {rooms.length > 0 && <div className="flex flex-wrap gap-1.5 mb-3" data-testid="room-chips">{rooms.map(r => <span key={r.id} className={`text-xs px-2 py-1 rounded border ${r.L && r.W ? 'border-stone-200 bg-stone-50' : 'border-amber-300 bg-amber-50'}`}>
          {r.name} · {r.L && r.W ? `${ftin(r.L)} × ${ftin(r.W)}` : 'no size yet'}</span>)}</div>}
        {can && <>
          <div className="flex items-center gap-2 text-xs mb-2"><Ruler className="w-3.5 h-3.5 text-stone-500" />Sizes in
            <select aria-label="Size unit" value={unit} onChange={e => setUnit(e.target.value as 'ft' | 'mm')} className="text-xs border border-stone-200 rounded px-1.5 py-1 bg-white">
              <option value="ft">feet-inches (12'6" or 12.5)</option><option value="mm">millimetres (3800)</option></select>
            <span className="text-stone-400">— inside wall to wall; ceiling optional (default 9'-6")</span></div>
          <div className="space-y-1.5" data-testid="room-rows">{rows.map((r, i) => <div key={i} className="grid grid-cols-2 md:grid-cols-[1.3fr_1.2fr_.8fr_.8fr_.8fr_1.4fr] gap-1.5 items-center">
            <input aria-label={`Room ${i + 1} name`} value={r.name} onChange={e => set(i, 'name', e.target.value)} placeholder="Master bedroom" className={input} />
            <select aria-label={`Room ${i + 1} type`} value={r.type} onChange={e => set(i, 'type', e.target.value)} className={input}>{(plan?.room_types ?? []).map(t => <option key={t} value={t}>{nice(t)}</option>)}</select>
            <input aria-label={`Room ${i + 1} length`} value={r.L} onChange={e => set(i, 'L', e.target.value)} placeholder={unit === 'ft' ? `14'0"` : '4250'} className={input} />
            <input aria-label={`Room ${i + 1} width`} value={r.W} onChange={e => set(i, 'W', e.target.value)} placeholder={unit === 'ft' ? `12'0"` : '3600'} className={input} />
            <input aria-label={`Room ${i + 1} ceiling`} value={r.H} onChange={e => set(i, 'H', e.target.value)} placeholder={unit === 'ft' ? `9'6"` : '2900'} className={input} />
            <label className="text-xs flex items-center gap-1.5 cursor-pointer text-stone-600"><Camera className="w-3.5 h-3.5" />{r.photos.length ? `${r.photos.length} photo(s)` : 'Site photos'}
              <input type="file" multiple accept="image/jpeg,image/png,image/webp" aria-label={`Room ${i + 1} photos`} className="hidden" onChange={e => set(i, 'photos', Array.from(e.target.files ?? []))} /></label>
          </div>)}</div>
          <div className="flex gap-2 mt-2">
            <button onClick={() => setRows(rs => [...rs, blank()])} className={btn.ghost}><Plus className="w-3.5 h-3.5" />Another room</button>
            <button onClick={saveRooms} disabled={!!a.busy || !rows.some(r => r.name.trim())} className={btn.primary}>{a.busy === 'rooms' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Plus className="w-3.5 h-3.5" />}Save rooms</button></div>
        </>}
      </Step>
      <Step n={3} title="Doors, windows, room shape, beams" done={measured.length > 0 && withOps.length === measured.length}>
        <p className="text-sm text-stone-600">{withOps.length} of {measured.length} measured room(s) have doors / windows. For each room record its doors and windows, and — if it isn&apos;t a plain rectangle — its shape, sloped ceiling, beams and columns.</p>
        <Link href="/survey/rooms" className={btn.ghost + ' mt-2'}>Open Site Survey → Rooms</Link>
      </Step>
      <Step n={4} title="Design — options for each room" done={measured.length > 0 && designed.length === measured.length}>
        <p className="text-sm text-stone-600">{designed.length} of {measured.length} room(s) designed. See three different designs per room and pick one — or design the whole home in one style.</p>
        <div className="flex gap-2 mt-2 flex-wrap"><Link href="/design/options" className={btn.primary}>Design options per room</Link><Link href="/design/home" className={btn.ghost}>Whole home in one style</Link></div>
      </Step>
      <Step n={5} title="Colours & laminates" done={designed.length > 0 && coloured.length === designed.length}>
        <p className="text-sm text-stone-600">{coloured.length} of {designed.length} designed room(s) have their finishes chosen. Upload laminate sheets, pick colours per part, see them in 3D.</p>
        <Link href="/design/finishes" className={btn.primary + ' mt-2'}>Open Colours & laminates</Link>
      </Step>
      <Step n={6} title="Drawings, CAD, 3D and presentation" done={false}>
        <div className="flex gap-2 flex-wrap">
          <button onClick={() => downloadFile(`/projects/${pid}/drawing-set.pdf`, 'working-drawings.pdf').catch(e => a.setError(e.message))} className={btn.primary}><FileText className="w-3.5 h-3.5" />Working drawings (PDF)</button>
          <button onClick={() => downloadFile(`/projects/${pid}/cad-pack.zip`, 'cad-pack.zip').catch(e => a.setError(e.message))} className={btn.primary}><Download className="w-3.5 h-3.5" />CAD pack — every room (ZIP)</button>
          <button onClick={() => downloadFile(`/projects/${pid}/home-plan.dxf`, 'home-plan.dxf').catch(e => a.setError(e.message))} className={btn.ghost}><Download className="w-3.5 h-3.5" />Whole-house CAD (DXF)</button>
          <button onClick={() => downloadFile(`/projects/${pid}/presentation.pdf`, 'design-presentation.pdf').catch(e => a.setError(e.message))} className={btn.ghost}><Download className="w-3.5 h-3.5" />Client presentation (PDF)</button>
          <Link href="/design/3d" className={btn.ghost}>3D editor + photo render</Link><Link href="/design/home" className={btn.ghost}>Whole home 3D</Link><Link href="/design/cad" className={btn.ghost}>Room CAD files</Link>
        </div>
        <p className="text-[11px] text-stone-400 mt-2">The CAD pack holds every designed room&apos;s plan, ceiling, electrical and 4 wall elevations (DXF), the whole-house plan and the working drawings, with an index.
          Place the rooms on the home plan (Home design → Home plan) for the whole-house DXF and the light-detail sheet.</p>
      </Step>
      {designed.length > 0 && <Card title="HD photos of every room"><HomeRenderPanel projectId={pid} /></Card>}
    </>}
    {!projects && <Empty>Loading…</Empty>}
  </div>
}
