'use client'
// M43 colours & laminates in 3D: a room's choices (design_json.materials: {group: {material_id, colour}}) turned into materials for the parts
// of each model — shutters (front), cabinet bodies (body), countertop (top), upholstery (fabric), loose wood furniture (wood) — plus floor and
// feature wall. A library material with a photo is wrapped at its real scale (tile_mm = how wide the photo is in real life) with a sheen that
// follows its finish (matt … high gloss); a plain colour becomes a solid laminate / fabric / tinted wood. Groups mirror the server's table.
import { createContext, useContext, useEffect, useState } from 'react'
import * as THREE from 'three'
import { fetchBlob } from '@/lib/api'
import { M } from './materials'

export interface LibMat { id: string; name: string; code?: string | null; brand?: string | null; kind: string; finish: string; colour: string; has_photo: boolean; photo_rev: string; tile_mm: number }
export type Assign = Record<string, { material_id: string | null; colour: string | null } | undefined>
type Maker = (w: number, h: number) => THREE.Material
export interface Skin { front?: Maker; body?: Maker; top?: Maker; fabric?: Maker; wood?: Maker }

export const SkinCtx = createContext<Skin>({})
export const useSkin = () => useContext(SkinCtx)

const STORAGE = ['crockery', 'crockery unit', 'shoe rack', 'console table', 'console', 'bookshelf', 'bookcase', 'storage', 'dresser', 'bedside table', 'nightstand',
  'pooja unit', 'mandir', 'vanity', 'vanity unit', 'linen cabinet', 'mirror cabinet', 'study', 'desk']
const KITCHEN = ['kitchen', 'kitchen sink', 'kitchen hob', 'kitchen filler', 'utility base', 'utility cabinet']
const FRONT: [string, string[]][] = [['wardrobe', ['wardrobe']], ['kitchen_base', KITCHEN], ['kitchen_wall', ['kitchen wall', 'utility wall', 'utility tall', 'broom cabinet']],
  ['tv_unit', ['tv unit']], ['storage', STORAGE]]
const BODY_ON = ['wardrobe', 'kitchen wall', 'utility wall', 'utility tall', 'broom cabinet', ...KITCHEN]          // carcass laminate shows on these
const TOP_ON = ['kitchen', 'kitchen sink', 'kitchen hob', 'utility base', 'vanity', 'vanity unit']
const FABRIC: [string, string[]][] = [['bed', ['bed']], ['sofa', ['sofa', 'armchair', 'accent chair', 'lounge chair', 'outdoor chair', 'office chair']]]
const WOOD = ['dining table', 'dining', 'dining chair', 'chair', 'study chair', 'coffee table', 'centre table', 'center table', 'side table', 'outdoor table']

const ROUGH: Record<string, number> = { MATT: 0.78, SUEDE: 0.62, SATIN: 0.45, GLOSS: 0.22, HIGH_GLOSS: 0.06, TEXTURED: 0.88 }
const cache = new Map<string, THREE.Material>()

/** A library material at a given surface size (metres): photo repeated at its real scale, finish → roughness / clear coat / fabric sheen. */
export function libMaterial(m: LibMat, tex: THREE.Texture | undefined, w: number, h: number): THREE.Material {
  const key = `${m.id}:${m.photo_rev}:${tex ? 1 : 0}:${m.finish}:${w.toFixed(2)}x${h.toFixed(2)}`
  const hit = cache.get(key); if (hit) return hit
  let map: THREE.Texture | null = null
  if (tex) {
    map = tex.clone(); map.needsUpdate = true; map.wrapS = map.wrapT = THREE.RepeatWrapping; map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 8
    const img = tex.image as { width?: number; height?: number } | undefined, aspect = img?.width && img?.height ? img.height / img.width : 1
    map.repeat.set(Math.max(0.15, (w * 1000) / m.tile_mm), Math.max(0.15, (h * 1000) / (m.tile_mm * aspect)))
  }
  const soft = m.kind === 'FABRIC' || m.kind === 'LEATHER', gloss = m.finish === 'GLOSS' || m.finish === 'HIGH_GLOSS'
  const mat = new THREE.MeshPhysicalMaterial({ map, color: map ? '#ffffff' : m.colour, roughness: ROUGH[m.finish] ?? 0.6, metalness: m.kind === 'METAL' ? 0.85 : 0,
    clearcoat: gloss ? 1 : m.kind === 'LAMINATE' || m.kind === 'VENEER' ? 0.15 : 0, clearcoatRoughness: m.finish === 'HIGH_GLOSS' ? 0.03 : 0.3,
    sheen: soft ? 1 : 0, sheenRoughness: 0.7, sheenColor: new THREE.Color(m.colour).lerp(new THREE.Color('#ffffff'), 0.3) })
  cache.set(key, mat); return mat
}

/** Loads the photos of the library materials a room uses (with the signed-in user's token) → textures by material id. */
export function useMaterialTextures(assign: Assign | null | undefined, lib: LibMat[]): Record<string, THREE.Texture> {
  const [tex, setTex] = useState<Record<string, THREE.Texture>>({})
  const want = Object.values(assign ?? {}).map(v => v?.material_id).filter((x): x is string => !!x)
  const key = want.sort().join(',') + '|' + lib.map(m => m.id + m.photo_rev).join(',')
  useEffect(() => {
    let off = false
    for (const id of want) {
      const m = lib.find(x => x.id === id)
      if (!m?.has_photo || tex[`${id}:${m.photo_rev}`]) continue
      fetchBlob(`/materials/${id}/photo?size=full`).then(b => {
        const url = URL.createObjectURL(b)
        new THREE.TextureLoader().load(url, t => { URL.revokeObjectURL(url); if (!off) setTex(s => ({ ...s, [`${id}:${m.photo_rev}`]: t })) })
      }).catch(() => {})
    }
    return () => { off = true }
  }, [key]) // eslint-disable-line react-hooks/exhaustive-deps
  const out: Record<string, THREE.Texture> = {}
  for (const m of lib) if (tex[`${m.id}:${m.photo_rev}`]) out[m.id] = tex[`${m.id}:${m.photo_rev}`]
  return out
}

function maker(v: Assign[string], lib: LibMat[], tex: Record<string, THREE.Texture>, plain: (c: string) => THREE.Material): Maker | undefined {
  if (!v) return undefined
  const m = v.material_id ? lib.find(x => x.id === v.material_id) : undefined
  if (m) return (w, h) => libMaterial(m, tex[m.id], w, h)
  if (v.colour) { const c = v.colour; return () => plain(c) }
  return undefined
}

/** The skin for one piece of furniture (by its catalogue category). An object's own colour (picked in the 3D editor) still wins. */
export function skinFor(category: string, assign: Assign | null | undefined, lib: LibMat[], tex: Record<string, THREE.Texture>, ownColour?: string | null): Skin {
  if (!assign) return {}
  const c = (category || '').trim().toLowerCase(), s: Skin = {}
  const fg = FRONT.find(([, cats]) => cats.includes(c))?.[0]
  if (fg && !ownColour) s.front = maker(assign[fg], lib, tex, col => M.laminate(col))
  if (BODY_ON.includes(c)) s.body = maker(assign.carcass, lib, tex, col => M.laminate(col))
  else if (fg && s.front) s.body = s.front                                     // TV units / storage: the same finish all round
  if (TOP_ON.includes(c)) s.top = maker(assign.countertop, lib, tex, col => M.laminate(col))
  const fab = FABRIC.find(([, cats]) => cats.includes(c))?.[0]
  if (fab && !ownColour) s.fabric = maker(assign[fab], lib, tex, col => M.fabric(col))
  if (WOOD.includes(c) && !ownColour) s.wood = maker(assign.wood, lib, tex, col => M.wood(col))
  return s
}

/** Floor / feature wall with a library material (photo) — colours alone already reach them through the design concept. */
export function roomSkins(assign: Assign | null | undefined, lib: LibMat[], tex: Record<string, THREE.Texture>, L: number, W: number) {
  const pick = (g: string) => { const v = assign?.[g]; const m = v?.material_id ? lib.find(x => x.id === v.material_id) : undefined; return m?.has_photo && tex[m.id] ? m : undefined }
  const fl = pick('floor'), fe = pick('feature')
  return { floor: fl ? libMaterial(fl, tex[fl.id], L, W) : undefined, feature: fe ? (w: number, h: number) => libMaterial(fe, tex[fe.id], w, h) : undefined }
}
