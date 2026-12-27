import { useEffect, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import type { Memory, Point } from './memories'
import { PUBLIC } from './session'

type Props = {
  items: Memory[]
  pin?: Point
  selected?: Memory
  canEdit: boolean
  onPick: (point: Point) => void
  onOpen: (item: Memory) => void
}

export function Atlas({items, pin, selected, canEdit, onPick, onOpen}: Props) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<L.Map | null>(null)
  useEffect(() => {
    const instance = L.map(container.current!, {zoomControl:false, minZoom:2, maxZoom:19})
      .setView([52.237,21.023], 13)
    // The demo entries are spread over the world.
    if (PUBLIC) instance.setView([20,20], 2)
    map.current = instance
    L.control.zoom({position:'bottomright'}).addTo(instance)
    if (import.meta.env.VITE_OFFLINE !== '1') {
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        maxZoom:19
      }).addTo(instance)
    }
    const observer = new ResizeObserver(() => instance.invalidateSize())
    observer.observe(container.current!)
    return () => { observer.disconnect(); instance.remove() }
  }, [])

  useEffect(() => {
    const instance = map.current!
    const markers = L.layerGroup().addTo(instance)
    const pick = (latlng: L.LatLng) => {
      const {lat,lng} = latlng.wrap()
      onPick({latitude:lat, longitude:lng})
    }
    const click = (e: L.LeafletMouseEvent) => pick(e.latlng)
    if (canEdit) instance.on('click',click)
    function mark(p: Point, label: string, highlight: boolean) {
      return L.marker([p.latitude,p.longitude], {
        title: label, alt: label,
        icon: L.divIcon({className:highlight ? 'pin active':'pin',iconSize:[30,30],iconAnchor:[15,30]})
      }).addTo(markers)
    }
    for (const item of items) {
      mark(item,item.title,selected?.id === item.id).on('click',() => onOpen(item))
    }
    if (pin) mark(pin,'New memory',true)
    return () => { instance.off('click',click); markers.remove() }
  }, [items,pin,selected,canEdit,onPick,onOpen])

  useEffect(() => {
    if (!selected) return
    const zoom = map.current!.getZoom()
    map.current!.setView([selected.latitude,selected.longitude], PUBLIC ? Math.max(zoom,12) : zoom, {animate:false})
  }, [selected])

  return <section className="atlas" aria-label="Map">
    <div className={canEdit ? 'map' : 'map view-only'} ref={container} aria-label={canEdit ? 'Choose a location' : 'Entries on the map'} />
    {canEdit && <button className="locate" onClick={() => {
      const {lat,lng} = map.current!.getCenter().wrap()
      onPick({latitude:lat,longitude:lng})
    }}><span aria-hidden="true">⌖</span> Pin map centre</button>}
  </section>
}
