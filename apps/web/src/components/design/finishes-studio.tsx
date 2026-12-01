'use client'
// M43 Colours & laminates: (1) the studio's material library — laminate / veneer / acrylic / fabric / stone / tile / paint, each with a sheet or
// swatch photo and its maker + shade code; (2) a room's finishes — for each part (wardrobe shutters, kitchen, countertop, bed, sofa, walls,
// floor …) pick a library material or any colour and see it on the furniture in 3D before saving. Saving makes a new design version;
// 'Save for every room' puts the same choice on that part in the whole home. The server validates everything.
import { useEffect, useRef, useState } from 'react'
import { Check, Copy, ImagePlus, Loader2, Palette, Plus, Save, Upload } from 'lucide-react'
import { api, type DesignDetail } from '@/lib/api'
import type { Shell } from '@/lib/room-shell'
import { ProjectRoomPicker } from '@/components/shared/project-room-picker'
import { AuthImg } from '@/components/catalogue/photo'
import { RoomPreview3D } from '@/components/design/room-preview'
import type { Assign, LibMat } from '@/components/design/three/skins'
import type { Opening3 } from '@/components/design/three/scene'
import { Alert, btn, Card, Empty, Field, hasRole, input, Ok, PageHeader, useAction, useLoad, useRole } from '@/components/ui/kit'

interface Lib { materials: LibMat[]; kinds: string[]; finishes: string[]; groups: Record<string, { label: string; part: string }> }
interface RoomMats { version: number; groups: { group: string; label: string; part: string; material_id: string | null; colour: string | null }[]; materials: Assign; style: string | null }
const DESIGN = ['ADMIN', 'PROJECT_MANAGER', 'INTERIOR_DESIGNER']; const LIBRARY = [...DESIGN, 'PROCUREMENT_MANAGER']
const label = (s: string) => s.replace('_', ' ').toLowerCase().replace(/^\w/, c => c.toUpperCase())
const photo = (m: LibMat, size: 'thumb' | 'full' = 'thumb') => m.has_photo ? `/materials/${m.id}/photo?size=${size}&v=${m.photo_rev}` : null

export function FinishesStudio() {
  const [tab, setTab] = useState<'room' | 'library'>('room')
  const { data: lib, reload } = useLoad<Lib>('/materials')
  const T = (k: typeof tab, t: string) => <button role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={`px-3 py-1.5 text-sm rounded ${tab === k ? 'bg-white shadow-sm font-medium' : 'text-stone-500'}`}>{t}</button>
  return <div className="space-y-4">
    <PageHeader title="Colours & laminates" subtitle="Pick the laminate, veneer, fabric or colour for every part of a room and see it on the furniture in 3D. Upload your laminate sheets and shade cards to the library — the drawings print the maker and shade code so the site orders the right sheet." />
    <div className="flex gap-1 bg-stone-100 rounded p-1 w-fit" role="tablist">{T('room', 'Room finishes')}{T('library', 'Material library')}</div>
    {!lib ? <Empty>Loading…</Empty> : tab === 'room' ? <RoomFinishes lib={lib} /> : <Library lib={lib} onChanged={reload} />}
  </div>
}

function Swatch({ m, colour, size = 'w-9 h-9' }: { m?: LibMat; colour?: string | null; size?: string }) {
  return <span className={`${size} rounded border border-stone-200 overflow-hidden shrink-0 inline-block`} style={{ background: m?.colour ?? colour ?? '#fff' }}>
    {m && photo(m) && <AuthImg path={photo(m)} alt={m.name} className="w-full h-full object-cover" />}</span>
}

function RoomFinishes({ lib }: { lib: Lib }) {
  const role = useRole(); const can = hasRole(role, DESIGN)
  const [sel, setSel] = useState({ projectId: '', roomId: '', roomType: '' })
  const [data, setData] = useState<RoomMats | null>(null); const [err, setErr] = useState('')
  const [draft, setDraft] = useState<Assign>({}); const [design, setDesign] = useState<DesignDetail | null>(null)
  const [env, setEnv] = useState<{ ops: Opening3[]; shell: Shell | null } | null>(null)
  const a = useAction()
  useEffect(() => {
    setData(null); setErr(''); setDesign(null); setEnv(null); if (!sel.roomId) return
    api.get<RoomMats>(`/rooms/${sel.roomId}/materials`).then(r => { setData(r); setDraft(r.materials ?? {}) }).catch(e => setErr(e.message))
    api.get<DesignDetail>(`/rooms/${sel.roomId}/designs/latest`).then(setDesign).catch(() => {})
    api.get<{ openings: Opening3[]; shape: Shell | null }>(`/rooms/${sel.roomId}/openings`).then(r => setEnv({ ops: r.openings, shell: r.shape })).catch(() => {})
  }, [sel.roomId])
  const set = (g: string, v: { material_id: string | null; colour: string | null } | undefined) => setDraft(d => ({ ...d, [g]: v }))
  const dirty = data && JSON.stringify(data.materials ?? {}) !== JSON.stringify(Object.fromEntries(Object.entries(draft).filter(([, v]) => v)))
  const payload = () => Object.fromEntries(data!.groups.map(g => [g.group, draft[g.group] ?? null]))
  const saveRoom = () => a.run('room', async () => { const r = await api.put<RoomMats & { saved_version: number }>(`/rooms/${sel.roomId}/materials`, { materials: payload() }); setData(r); setDraft(r.materials ?? {})
    setDesign(await api.get<DesignDetail>(`/rooms/${sel.roomId}/designs/latest`)) }, 'Saved as a new design version — 3D editor, drawings and presentation use it')
  const saveAll = () => a.run('all', async () => {
    const r = await api.put<{ rooms: string[]; skipped: string[] }>(`/projects/${sel.projectId}/materials`, { materials: Object.fromEntries(Object.entries(draft).filter(([, v]) => v)) })
    const mine = await api.get<RoomMats>(`/rooms/${sel.roomId}/materials`); setData(mine); setDraft(mine.materials ?? {})
    a.setOk(`Applied to ${r.rooms.length} room(s): ${r.rooms.join(', ')}${r.skipped.length ? ` · skipped (no design yet): ${r.skipped.join(', ')}` : ''}`)
  })
  return <div className="space-y-3">
    <ProjectRoomPicker onChange={s => setSel({ projectId: s.projectId, roomId: s.roomId, roomType: s.room?.room_type ?? '' })} />
    {(err || a.error) && <Alert>{err || a.error}</Alert>}{a.ok && <Ok>{a.ok}</Ok>}
    {!sel.roomId ? <Empty>Pick a room.</Empty> : !data ? (err ? null : <Empty>Loading…</Empty>) :
      <div className="grid xl:grid-cols-[420px_1fr] gap-4 items-start">
        <Card title={<span className="flex items-center gap-1.5"><Palette className="w-4 h-4" />Finishes · design v{data.version}</span>}>
          <div className="space-y-2" data-testid="finish-groups">{data.groups.map(g => {
            const v = draft[g.group], m = v?.material_id ? lib.materials.find(x => x.id === v.material_id) : undefined
            return <div key={g.group} className="flex items-center gap-2 border-b border-stone-50 pb-2" data-group={g.group}>
              <Swatch m={m} colour={v?.colour} />
              <div className="flex-1 min-w-0">
                <p className="text-xs font-medium text-stone-700 truncate">{g.label}</p>
                <select aria-label={`Material for ${g.label}`} disabled={!can} value={v?.material_id ?? ''} onChange={e => set(g.group, e.target.value ? { material_id: e.target.value, colour: null } : (v?.colour ? { material_id: null, colour: v.colour } : undefined))}
                  className="w-full text-xs border border-stone-200 rounded px-1.5 py-1 bg-white mt-0.5">
                  <option value="">{v?.colour ? 'Colour only' : '— choose a laminate / material —'}</option>
                  {lib.materials.map(x => <option key={x.id} value={x.id}>{x.name}{x.code ? ` · ${x.code}` : ''}{x.brand ? ` (${x.brand})` : ''} — {label(x.kind)}</option>)}</select>
              </div>
              <input type="color" aria-label={`Colour for ${g.label}`} disabled={!can} value={m?.colour ?? v?.colour ?? '#cccccc'} onChange={e => set(g.group, { material_id: null, colour: e.target.value })}
                className="w-8 h-8 rounded border border-stone-200 cursor-pointer" title="Pick any colour (replaces the material)" />
            </div> })}</div>
          {can && <div className="flex gap-2 mt-3 flex-wrap">
            <button onClick={saveRoom} disabled={!dirty || !!a.busy} className={btn.primary}>{a.busy === 'room' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}Save for this room</button>
            <button onClick={saveAll} disabled={!!a.busy} className={btn.ghost} title="Every room with that part gets the same choice (e.g. one wardrobe laminate for the whole home)">{a.busy === 'all' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Copy className="w-3.5 h-3.5" />}Save for every room</button>
            {dirty && <span className="text-[11px] text-amber-700 self-center">● not saved — the 3D already shows it</span>}</div>}
          {lib.materials.length === 0 && <p className="text-[11px] text-stone-500 mt-2">Tip: add your laminate sheets in the Material library tab to see them on the furniture.</p>}
        </Card>
        <div>{design && env?.shell ? <RoomPreview3D L={env.shell.L} W={env.shell.W} H={env.shell.H} objects={design.objects} finishes={design.finishes} assign={draft} ops={env.ops} shell={env.shell}
          roomType={sel.roomType} lib={lib.materials} height={540} /> : <Empty>Loading the 3D view…</Empty>}</div>
      </div>}
  </div>
}

function Library({ lib, onChanged }: { lib: Lib; onChanged: () => void }) {
  const role = useRole(); const can = hasRole(role, LIBRARY)
  const [f, setF] = useState({ name: '', code: '', brand: '', kind: 'LAMINATE', finish: 'MATT', tile_mm: '1220', colour: '' })
  const file = useRef<HTMLInputElement>(null); const [pick, setPick] = useState<File | null>(null); const [kind, setKind] = useState('')
  const a = useAction()
  const add = (e: React.FormEvent) => {
    e.preventDefault()
    a.run('add', async () => {
      const m = await api.post<LibMat>('/materials', { name: f.name, code: f.code || null, brand: f.brand || null, kind: f.kind, finish: f.finish, tile_mm: Number(f.tile_mm) || 600, colour: f.colour || null })
      if (pick) { const fd = new FormData(); fd.append('file', pick); await api.upload(`/materials/${m.id}/photo${f.colour ? '?keep_colour=true' : ''}`, fd) }
      setF(x => ({ ...x, name: '', code: '', colour: '' })); setPick(null); if (file.current) file.current.value = ''; onChanged()
    }, `${f.name} added to the library`)
  }
  const replace = (m: LibMat, fl: File) => a.run(m.id, async () => { const fd = new FormData(); fd.append('file', fl); await api.upload(`/materials/${m.id}/photo`, fd); onChanged() }, 'Photo updated')
  const archive = (m: LibMat) => a.run(m.id, async () => { await api.patch(`/materials/${m.id}`, { archived: true }); onChanged() }, `${m.name} archived`)
  const shown = lib.materials.filter(m => !kind || m.kind === kind)
  return <div className="space-y-3">
    {a.error && <Alert>{a.error}</Alert>}{a.ok && <Ok>{a.ok}</Ok>}
    {can && <Card title={<span className="flex items-center gap-1.5"><ImagePlus className="w-4 h-4" />Add a laminate / material</span>}>
      <form onSubmit={add} className="grid grid-cols-2 md:grid-cols-4 gap-2 items-end" data-testid="material-form">
        <Field label="Name"><input aria-label="Material name" value={f.name} onChange={e => setF({ ...f, name: e.target.value })} className={input} placeholder="Walnut Royale" required minLength={2} /></Field>
        <Field label="Shade / design code"><input aria-label="Material code" value={f.code} onChange={e => setF({ ...f, code: e.target.value })} className={input} placeholder="1234 SF" /></Field>
        <Field label="Brand"><input aria-label="Material brand" value={f.brand} onChange={e => setF({ ...f, brand: e.target.value })} className={input} placeholder="Merino / Greenlam / Century…" /></Field>
        <Field label="Type"><select aria-label="Material type" value={f.kind} onChange={e => setF({ ...f, kind: e.target.value })} className={input}>{lib.kinds.map(k => <option key={k} value={k}>{label(k)}</option>)}</select></Field>
        <Field label="Finish"><select aria-label="Material finish" value={f.finish} onChange={e => setF({ ...f, finish: e.target.value })} className={input}>{lib.finishes.map(k => <option key={k} value={k}>{label(k)}</option>)}</select></Field>
        <Field label="Photo shows (mm wide)"><input aria-label="Photo width in mm" value={f.tile_mm} onChange={e => setF({ ...f, tile_mm: e.target.value })} inputMode="numeric" className={input} title="1220 = a full sheet photo; ~300 = a sample chip; 600 = a tile" /></Field>
        <Field label="Sheet / swatch photo"><input ref={file} aria-label="Material photo" type="file" accept="image/jpeg,image/png,image/webp" onChange={e => setPick(e.target.files?.[0] ?? null)} className="text-xs" /></Field>
        <Field label="…or a plain colour"><input aria-label="Material colour" type="color" value={f.colour || '#c8bfb2'} onChange={e => setF({ ...f, colour: e.target.value })} className="w-full h-8 rounded border border-stone-200" /></Field>
        <button disabled={!!a.busy || f.name.trim().length < 2} className={btn.primary}>{a.busy === 'add' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Plus className="w-3.5 h-3.5" />}Add to library</button>
      </form>
      <p className="text-[11px] text-stone-400 mt-2">Photograph the sheet straight on in daylight (no flash). The colour is taken from the photo unless you pick one.</p>
    </Card>}
    <div className="flex gap-1 flex-wrap text-xs">{['', ...lib.kinds.filter(k => lib.materials.some(m => m.kind === k))].map(k =>
      <button key={k || 'all'} onClick={() => setKind(k)} className={`px-2 py-1 rounded border ${kind === k ? 'bg-stone-900 text-white border-stone-900' : 'border-stone-200 bg-white'}`}>{k ? label(k) : `All (${lib.materials.length})`}</button>)}</div>
    {shown.length === 0 ? <Empty>No materials yet — add your laminate sheets above.</Empty> :
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3" data-testid="material-grid">{shown.map(m => <div key={m.id} className="bg-white border border-stone-200 rounded-lg overflow-hidden" data-material={m.name}>
        <div className="h-32" style={{ background: m.colour }}>{photo(m) && <AuthImg path={photo(m, 'full')} alt={m.name} className="w-full h-full object-cover" />}</div>
        <div className="p-2.5 text-xs space-y-0.5">
          <p className="font-semibold text-stone-800 text-sm">{m.name}</p>
          <p className="text-stone-500">{[m.brand, m.code].filter(Boolean).join(' · ') || '—'}</p>
          <p className="text-stone-400">{label(m.kind)} · {label(m.finish)} · photo {m.tile_mm} mm</p>
          {can && <div className="flex gap-1.5 pt-1.5">
            <label className={btn.small + ' cursor-pointer'}><Upload className="w-3 h-3" />{m.has_photo ? 'New photo' : 'Add photo'}
              <input type="file" accept="image/jpeg,image/png,image/webp" className="hidden" aria-label={`Photo for ${m.name}`} onChange={e => e.target.files?.[0] && replace(m, e.target.files[0])} /></label>
            <button onClick={() => archive(m)} className={btn.small}>{a.busy === m.id ? <Loader2 className="w-3 h-3 animate-spin" /> : <Check className="w-3 h-3" />}Archive</button></div>}
        </div></div>)}</div>}
  </div>
}
