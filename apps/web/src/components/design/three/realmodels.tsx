'use client'
// M45 real 3D models in the live view: a catalogue item's own model (uploaded GLB, normalised by the server) or the free default model for its
// category — fetched with the signed-in user's token, cached, and scaled to the item's EXACT catalogue size (what the validator checks), turned
// so its front faces the room. Same files and the same fitting rule as the HD renderer.
import { useEffect, useMemo, useState } from 'react'
import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { api, fetchBlob } from '@/lib/api'

export interface ModelRef { url: string; turn: number; auto?: boolean }
type Defaults = Record<string, Record<string, { id: string; turn: number; auto_turn?: boolean }>>
const cache = new Map<string, Promise<THREE.Group>>()

function load(url: string): Promise<THREE.Group> {
  let p = cache.get(url)
  if (!p) {
    p = fetchBlob(url).then(b => b.arrayBuffer()).then(buf => new Promise<THREE.Group>((res, rej) => new GLTFLoader().parse(buf, '', g => res(g.scene), rej)))
    p.catch(() => cache.delete(url)); cache.set(url, p)
  }
  return p
}

/** Model fitted into an l × d × h box (metres, local frame: X along the wall, front towards +Z, floor at y=0). */
export function RealModel({ model, l, d, h, fallback }: { model: ModelRef; l: number; d: number; h: number; fallback: React.ReactNode }) {
  const [src, setSrc] = useState<THREE.Group | null>(null); const [bad, setBad] = useState(false)
  useEffect(() => { let live = true; setSrc(null); setBad(false); load(model.url).then(g => live && setSrc(g)).catch(() => live && setBad(true)); return () => { live = false } }, [model.url])
  const obj = useMemo(() => {
    if (!src) return null
    const inner = src.clone(true)
    inner.traverse(o => { if ((o as THREE.Mesh).isMesh) { o.castShadow = true; o.receiveShadow = true } })
    const turn = new THREE.Group(); turn.add(inner); turn.rotation.y = (model.turn * Math.PI) / 180            // same sense as the renderer (anticlockwise seen from above)
    if (model.auto) { const s0 = new THREE.Box3().setFromObject(inner).getSize(new THREE.Vector3()); if ((s0.x < s0.z) !== (l < d)) turn.rotation.y += Math.PI / 2 }   // long side the long way
    const holder = new THREE.Group(); holder.add(turn); holder.updateMatrixWorld(true)
    const box = new THREE.Box3().setFromObject(holder), size = box.getSize(new THREE.Vector3())
    holder.scale.set(size.x ? l / size.x : 1, size.y ? h / size.y : 1, size.z ? d / size.z : 1)
    holder.updateMatrixWorld(true)
    const b2 = new THREE.Box3().setFromObject(holder), c = b2.getCenter(new THREE.Vector3())
    holder.position.set(-c.x, -b2.min.y, -c.z)
    const outer = new THREE.Group(); outer.add(holder); return outer
  }, [src, l, d, h, model.turn])
  if (bad || !obj) return <>{fallback}</>
  return <primitive object={obj} />
}

/** Which model a placed object uses: its catalogue item's own (by SKU) or the default for its category. */
export function modelFor(o: { sku?: string; category: string }, items: Map<string, { id: string; has_model?: boolean; model_v?: string | null; model_turn?: number }>,
  defaults: Defaults | null | undefined, style?: string | null): ModelRef | undefined {
  const it = o.sku ? items.get(o.sku) : undefined
  if (it?.has_model) return { url: `/catalogue/items/${it.id}/model?v=${it.model_v ?? ''}`, turn: it.model_turn ?? 0 }
  const d = (defaults?.[style || 'modern'] ?? defaults?.modern)?.[(o.category || '').trim().toLowerCase()]     // free default for the room's style
  return d ? { url: `/render-assets/glb/${d.id}`, turn: d.turn, auto: d.auto_turn } : undefined
}

type ItemInfo = { id: string; sku: string; has_model?: boolean; model_v?: string | null; model_turn?: number }
let shared: Promise<{ items: Map<string, ItemInfo>; defaults: Defaults }> | null = null
/** Catalogue models (by SKU) + the installed free defaults, loaded once per page. */
export function useRealModels() {
  const [v, setV] = useState<{ items: Map<string, ItemInfo>; defaults: Defaults } | null>(null)
  useEffect(() => {
    shared ??= Promise.all([api.get<ItemInfo[]>('/catalogue/furniture').catch(() => [] as ItemInfo[]), api.get<Defaults>('/render-assets/defaults').catch(() => ({} as Defaults))])
      .then(([its, defs]) => ({ items: new Map(its.map(i => [i.sku, i])), defaults: defs }))
    let live = true; shared.then(x => live && setV(x)); return () => { live = false }
  }, [])
  return (o: { sku?: string; category: string }, style?: string | null) => v ? modelFor(o, v.items, v.defaults, style) : undefined
}
