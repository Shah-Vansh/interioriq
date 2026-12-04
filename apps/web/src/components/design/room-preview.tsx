'use client'
// One room in realistic 3D from given objects + design concept + colours & laminates — used to preview a design option or unsaved finish
// choices before anything is saved (the 3D editor is for moving things; this is for looking).
import { useMemo, useState } from 'react'
import { Canvas } from '@react-three/fiber'
import { OrbitControls, PerspectiveCamera } from '@react-three/drei'
import { Lightbulb, PersonStanding, Sun } from 'lucide-react'
import type { PlacedObject } from '@/lib/api'
import type { Shell } from '@/lib/room-shell'
import { FurnitureModel } from '@/components/design/three/models'
import { Lighting, RealisticFx, RealisticRoom, eyePoint, facing, isNight, type Opening3 } from '@/components/design/three/scene'
import type { Finishes } from '@/components/design/three/finishes'
import { roomSkins, skinFor, useMaterialTextures, type Assign, type LibMat } from '@/components/design/three/skins'
import { useRealModels } from '@/components/design/three/realmodels'

const WET = ['BATHROOM', 'UTILITY', 'KITCHEN', 'WASH_AREA']

export function RoomPreview3D({ L, W, H, objects, finishes, assign, ops, shell, roomType, lib, height = 420 }: {
  L: number; W: number; H: number; objects: PlacedObject[]; finishes?: Finishes | null; assign?: Assign | null; ops: Opening3[]; shell?: Shell | null
  roomType: string; lib: LibMat[]; height?: number }) {
  const [hour, setHour] = useState(11); const [lights, setLights] = useState(false); const [eye, setEye] = useState(false)   // bird's eye first: every piece visible
  const tex = useMaterialTextures(assign, lib); const realModel = useRealModels()
  const cam = useMemo(() => {
    if (eye) { const e = eyePoint(L, W, ops, objects, shell?.outline); return { pos: e.pos, target: e.target, fov: 66 } }
    const span = Math.max(L, W) / 1000
    return { pos: [L / 2000 + span * 0.55, span * 1.1, -W / 2000 + span * 0.85] as [number, number, number], target: [L / 2000, 0, -W / 2000] as [number, number, number], fov: 45 }
  }, [eye, L, W, ops, objects, shell])
  return <div className="space-y-1.5">
    <div className="flex items-center gap-3 text-xs text-stone-600 flex-wrap">
      <button onClick={() => setEye(v => !v)} className="flex items-center gap-1 px-2 py-1 rounded border border-stone-200 bg-white" aria-pressed={eye}>
        <PersonStanding className="w-3.5 h-3.5" />{eye ? 'Eye level' : "Bird's eye"}</button>
      <label className="flex items-center gap-1.5"><Sun className="w-3.5 h-3.5 text-amber-600" /><input type="range" aria-label="Preview time of day" min={6} max={21} step={0.5} value={hour} onChange={e => setHour(Number(e.target.value))} className="w-24 accent-amber-700" /></label>
      <button onClick={() => setLights(v => !v)} className="flex items-center gap-1 px-2 py-1 rounded border border-stone-200 bg-white" aria-pressed={lights}><Lightbulb className="w-3.5 h-3.5" />Lights {lights || isNight(hour) ? 'on' : 'off'}</button>
    </div>
    <div className="rounded-lg overflow-hidden border border-stone-200 bg-stone-100" style={{ height }} data-testid="room-preview-3d">
      <Canvas key={`${eye}`} frameloop="demand" shadows="soft" dpr={[1, 2]} gl={{ preserveDrawingBuffer: true, antialias: true }}>
        <PerspectiveCamera makeDefault position={cam.pos} fov={cam.fov} near={0.05} far={200} />
        <OrbitControls makeDefault target={cam.target} enableDamping maxPolarAngle={eye ? Math.PI * 0.62 : Math.PI / 2 - 0.02} minDistance={0.3} />
        <Lighting L={L / 1000} W={W / 1000} H={H / 1000} hour={hour} />
        <RealisticFx />
        <RealisticRoom L={L / 1000} W={W / 1000} H={H / 1000} ops={ops} hour={hour} lightsOn={lights} wet={WET.includes(roomType)} finishes={finishes} shell={shell}
          skins={roomSkins(assign, lib, tex, L / 1000, W / 1000)} roomType={roomType} fan={(() => { const b = objects.find(o => o.category === 'Bed'); return b ? [(b.x + b.length / 2) / 1000, -(b.y + b.width / 2) / 1000] as [number, number] : undefined })()} />
        {objects.map(o => { const f = facing(o, L, W, shell?.outline)
          return <group key={o.id} position={[(o.x + o.length / 2) / 1000, (o.z ?? 0) / 1000, -(o.y + o.width / 2) / 1000]} rotation={[0, ((o.rotation ?? 0) * Math.PI) / 180, 0]}>
            <group rotation={[0, f.yaw, 0]}><FurnitureModel category={o.category} name={o.name} l={f.l / 1000} d={f.d / 1000} h={Math.max(o.height, 20) / 1000} colour={o.colour}
              skin={skinFor(o.category, assign, lib, tex, o.colour)} model={realModel(o, finishes?.style)} /></group></group> })}
      </Canvas>
    </div>
  </div>
}
