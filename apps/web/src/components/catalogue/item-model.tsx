'use client'
// M45 a catalogue item's real 3D model: upload (.glb, or a .zip with .gltf / .obj / .fbx / .dae + textures — what furniture brands, SketchUp,
// D5 or 3D Warehouse export), a live preview at the item's exact size, the way it faces, remove. Renders and the live 3D use it automatically.
import { useRef, useState } from 'react'
import { Canvas } from '@react-three/fiber'
import { OrbitControls, PerspectiveCamera } from '@react-three/drei'
import { Box, Loader2, RotateCw, Trash2, Upload } from 'lucide-react'
import { api } from '@/lib/api'
import { RealModel } from '@/components/design/three/realmodels'

interface Item { id: string; name: string; length_mm: number | null; width_mm: number | null; height_mm: number | null; has_model?: boolean; model_v?: string | null; model_turn?: number }

export function ItemModel({ item, canEdit, onChanged }: { item: Item; canEdit: boolean; onChanged: () => void }) {
  const input = useRef<HTMLInputElement>(null); const [busy, setBusy] = useState(''); const [error, setError] = useState('')
  const run = async (key: string, fn: () => Promise<unknown>) => { setBusy(key); setError(''); try { await fn(); onChanged() } catch (e) { setError(e instanceof Error ? e.message : 'Failed') } finally { setBusy(''); if (input.current) input.current.value = '' } }
  const upload = (f: File) => run('up', async () => { const fd = new FormData(); fd.append('file', f); await api.upload(`/catalogue/items/${item.id}/model`, fd, 600_000) })
  const turn = () => run('turn', () => api.post(`/catalogue/items/${item.id}/model/turn`, { turn: ((item.model_turn ?? 0) + 90) % 360 }))
  const remove = () => run('rm', () => api.delete(`/catalogue/items/${item.id}/model`))
  const l = (item.length_mm ?? 600) / 1000, d = (item.width_mm ?? 600) / 1000, h = (item.height_mm ?? 600) / 1000, span = Math.max(l, d, h)
  return <div className="space-y-2" data-testid="item-model">
    <p className="text-xs font-semibold text-stone-600 flex items-center gap-1.5"><Box className="w-3.5 h-3.5" />3D model</p>
    {item.has_model ? <div className="h-56 rounded border border-stone-200 bg-stone-50 overflow-hidden" data-testid="model-preview">
      <Canvas frameloop="demand" shadows dpr={[1, 2]}>
        <PerspectiveCamera makeDefault position={[span * 1.2, span * 0.9, span * 1.6]} fov={40} />
        <OrbitControls makeDefault target={[0, h / 2, 0]} enableDamping />
        <ambientLight intensity={0.6} /><directionalLight position={[3, 5, 4]} intensity={2.2} castShadow />
        <hemisphereLight args={['#ffffff', '#d6d3d1', 0.5]} />
        <RealModel model={{ url: `/catalogue/items/${item.id}/model?v=${item.model_v ?? ''}`, turn: item.model_turn ?? 0 }} l={l} d={d} h={h}
          fallback={<mesh position={[0, h / 2, 0]}><boxGeometry args={[l, h, d]} /><meshStandardMaterial color="#d6d3d1" wireframe /></mesh>} />
        <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow><planeGeometry args={[span * 4, span * 4]} /><meshStandardMaterial color="#efece7" /></mesh>
        <mesh position={[0, 0.002, d / 2 + 0.05]} rotation={[-Math.PI / 2, 0, 0]}><planeGeometry args={[l * 0.6, 0.03]} /><meshBasicMaterial color="#b45309" /></mesh>
      </Canvas></div>
      : <div className="h-20 rounded border border-dashed border-stone-300 grid place-items-center text-xs text-stone-400 text-center px-3">No model — renders use a generated model{' '}
          (or a free model for its category).</div>}
    {item.has_model && <p className="text-[11px] text-stone-500">Shown at the catalogue size {item.length_mm} × {item.width_mm} × {item.height_mm} mm. The orange line marks the FRONT — turn the model until it faces it.</p>}
    {canEdit && <div className="flex gap-2 flex-wrap">
      <input ref={input} type="file" accept=".glb,.zip,model/gltf-binary,application/zip" aria-label="Item 3D model file" className="hidden" onChange={e => e.target.files?.[0] && upload(e.target.files[0])} />
      <button type="button" disabled={!!busy} onClick={() => input.current?.click()} className="inline-flex items-center gap-1 text-xs font-medium px-2 py-1 rounded border border-stone-200 bg-white hover:bg-stone-50">
        {busy === 'up' ? <Loader2 className="w-3 h-3 animate-spin" /> : <Upload className="w-3 h-3" />}{busy === 'up' ? 'Converting…' : item.has_model ? 'Replace model' : 'Add 3D model'}</button>
      {item.has_model && <button type="button" disabled={!!busy} onClick={turn} className="inline-flex items-center gap-1 text-xs font-medium px-2 py-1 rounded border border-stone-200 bg-white hover:bg-stone-50" aria-label="Turn model 90 degrees">
        <RotateCw className="w-3 h-3" />Turn 90° ({item.model_turn ?? 0}°)</button>}
      {item.has_model && <button type="button" disabled={!!busy} onClick={remove} className="inline-flex items-center gap-1 text-xs font-medium px-2 py-1 rounded border border-red-200 text-red-700 bg-white hover:bg-red-50"><Trash2 className="w-3 h-3" />Remove</button>}
    </div>}
    {canEdit && <p className="text-[11px] text-stone-400">A .glb, or a .zip with a .gltf / .obj / .fbx / .dae and its textures (from the furniture brand, SketchUp, D5 or 3D Warehouse), up to 80 MB.</p>}
    {error && <p className="text-xs text-red-700" role="alert">{error}</p>}
  </div>
}
