'use client'
// M43 Design options: three different designs for a room side by side — each a different style (feature wall, ceiling, colours, decor), price
// tier and, where the room allows, layout. Preview any of them in 3D, then 'Use this design' saves it as the room's next design version
// (objects + concept + starting colours); customise afterwards in Colours & laminates or the 3D editor. Everything is generated and checked
// by the server; the browser only shows it.
import { useEffect, useState } from 'react'
import Link from 'next/link'
import { Check, Eye, Loader2, Palette, Sparkles } from 'lucide-react'
import { api, type PlacedObject } from '@/lib/api'
import type { Shell } from '@/lib/room-shell'
import { inr } from '@/lib/catalogue-logic'
import { ProjectRoomPicker } from '@/components/shared/project-room-picker'
import { PlanSvg } from '@/components/design/drawing-views'
import { RoomPreview3D } from '@/components/design/room-preview'
import type { Assign, LibMat } from '@/components/design/three/skins'
import type { Finishes } from '@/components/design/three/finishes'
import type { Opening3 } from '@/components/design/three/scene'
import type { Opening } from '@/components/survey/openings-card'
import { Alert, btn, Empty, hasRole, Ok, PageHeader, Pill, useAction, useLoad, useRole } from '@/components/ui/kit'

interface Option { key: string; style: string; style_label: string; idea: string; tier: string; palette: Record<string, string>; layout: string
  objects: PlacedObject[]; finishes: Finishes; materials: Assign; schedule: { label: string; colour: string | null }[]; notes: string[]
  missing: { label: string }[]; validation: { valid: boolean }; total: string }
interface Resp { room: { id: string; name: string; room_type: string; L: number; W: number; H: number }; options: Option[] }
const TIER: Record<string, string> = { BALANCED: 'Balanced', PREMIUM: 'Premium', BUDGET: 'Budget' }

export function OptionsStudio() {
  const role = useRole(); const can = hasRole(role, ['ADMIN', 'PROJECT_MANAGER', 'INTERIOR_DESIGNER'])
  const { data: st } = useLoad<{ styles: Record<string, { label: string }> }>('/concept/styles')
  const { data: libData } = useLoad<{ materials: LibMat[] }>('/materials?archived=true')
  const [sel, setSel] = useState({ projectId: '', roomId: '', roomType: '' })
  const [styles, setStyles] = useState<string[]>([])
  const [res, setRes] = useState<Resp | null>(null); const [show, setShow] = useState<string | null>(null)
  const [env, setEnv] = useState<{ ops: Opening3[]; shell: Shell | null } | null>(null)
  const a = useAction()
  useEffect(() => { setRes(null); setShow(null); setEnv(null); if (sel.roomId) api.get<{ openings: Opening3[]; shape: Shell | null }>(`/rooms/${sel.roomId}/openings`).then(r => setEnv({ ops: r.openings, shell: r.shape })).catch(() => {}) }, [sel.roomId])
  const generate = () => a.run('gen', async () => { const r = await api.postLong<Resp>(`/rooms/${sel.roomId}/design-options`, { styles }); setRes(r); setShow(r.options[0]?.key ?? null) })
  const use = (o: Option) => a.run(o.key, async () => {
    const r = await api.post<{ version: number; is_valid: boolean }>(`/rooms/${sel.roomId}/designs`, { objects: o.objects, finishes: o.finishes, materials: o.materials, tier: TIER[o.tier] })
    a.setOk(`Option ${o.key} (${o.style_label}) saved as design v${r.version}. Next: change colours / laminates, or move things in the 3D editor.`)
  })
  const toggle = (s: string) => setStyles(x => x.includes(s) ? x.filter(y => y !== s) : x.length >= 3 ? x : [...x, s])
  const cur = res?.options.find(o => o.key === show)
  return <div className="space-y-4">
    <PageHeader title="Design options" subtitle="Three different designs for a room — each its own style, colours, furniture tier and (where the room allows) layout. Compare them, look inside in 3D, and use the one the client likes." />
    <div className="flex gap-2 flex-wrap items-center"><ProjectRoomPicker onChange={s => setSel({ projectId: s.projectId, roomId: s.roomId, roomType: s.room?.room_type ?? '' })} /></div>
    {st && <div className="flex gap-1.5 flex-wrap items-center text-xs" role="group" aria-label="Styles to try">
      <span className="text-stone-500 mr-1">Styles to try (optional, up to 3):</span>
      {Object.entries(st.styles).map(([k, s]) => <button key={k} onClick={() => toggle(k)} aria-pressed={styles.includes(k)} data-style-pick={k}
        className={`px-2 py-1 rounded border ${styles.includes(k) ? 'bg-amber-50 border-amber-400 text-amber-900' : 'bg-white border-stone-200'}`}>{s.label}</button>)}</div>}
    {can && <button onClick={generate} disabled={!sel.roomId || !!a.busy} className={btn.primary}>{a.busy === 'gen' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}Show 3 design options</button>}
    {a.error && <Alert>{a.error}</Alert>}{a.ok && <Ok>{a.ok} <Link className="underline" href="/design/finishes">Colours & laminates →</Link> · <Link className="underline" href="/design/3d">3D editor →</Link></Ok>}
    {res && <div className="grid lg:grid-cols-3 gap-3" data-testid="design-options">{res.options.map(o => <div key={o.key} data-option={o.key}
      className={`bg-white border rounded-lg p-3 space-y-2 ${show === o.key ? 'border-amber-500 ring-2 ring-amber-100' : 'border-stone-200'}`}>
      <div className="flex items-start justify-between gap-2"><div><p className="text-sm font-semibold">Option {o.key} · {o.style_label}</p>
        <p className="text-[11px] text-stone-500">{o.layout} · <Pill tone={o.tier === 'PREMIUM' ? 'amber' : o.tier === 'BUDGET' ? 'green' : 'stone'} label={TIER[o.tier]} /></p></div>
        <p className="text-sm font-semibold text-stone-800 whitespace-nowrap">{inr(o.total)}</p></div>
      <div className="flex gap-1">{Object.values(o.palette).map((c, i) => <span key={i} className="w-6 h-6 rounded-full border border-stone-200" style={{ background: c }} />)}</div>
      <p className="text-[11px] text-stone-500 leading-snug">{o.idea}</p>
      <PlanSvg room={{ L: res.room.L, W: res.room.W, H: res.room.H, outline: env?.shell?.outline, structures: env?.shell?.structures }} objects={o.objects} openings={(env?.ops ?? []) as unknown as Opening[]} h={300} />
      <div className="flex flex-wrap gap-1">{o.schedule.slice(0, 8).map(s => <span key={s.label} className="flex items-center gap-1 text-[10px] text-stone-600 border border-stone-100 rounded px-1.5 py-0.5">
        <span className="w-3 h-3 rounded-sm border border-stone-200" style={{ background: s.colour ?? '#fff' }} />{s.label.split(' (')[0]}</span>)}</div>
      {o.missing.length > 0 && <p className="text-[10px] text-amber-700">Not in the catalogue: {o.missing.map(x => x.label).join(', ')}</p>}
      <div className="flex gap-2 pt-1">
        <button onClick={() => setShow(o.key)} className={btn.ghost} aria-label={`Preview option ${o.key} in 3D`}><Eye className="w-3.5 h-3.5" />3D</button>
        {can && <button onClick={() => use(o)} disabled={!!a.busy} className={btn.primary} aria-label={`Use option ${o.key}`}>{a.busy === o.key ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Check className="w-3.5 h-3.5" />}Use this design</button>}
      </div></div>)}</div>}
    {res && cur && env?.shell && <div className="space-y-1.5"><p className="text-sm font-medium flex items-center gap-1.5"><Palette className="w-4 h-4" />Option {cur.key} · {cur.style_label} — in 3D</p>
      <RoomPreview3D key={cur.key} L={res.room.L} W={res.room.W} H={res.room.H} objects={cur.objects} finishes={cur.finishes} assign={cur.materials} ops={env.ops} shell={env.shell}
        roomType={res.room.room_type} lib={libData?.materials ?? []} height={520} /></div>}
    {!sel.roomId && <Empty>Pick a project and a room (it needs Length and Width — Site Survey → Rooms).</Empty>}
  </div>
}
