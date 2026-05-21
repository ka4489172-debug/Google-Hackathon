import { useEffect, useMemo, useState } from 'react';

import { isConfigured, supabase } from './supabase';
import type {
  Ambulance,
  Hospital,
  Light,
  Notification,
} from './types';

// ============================================================
// Public types
// ============================================================
export interface SeededDriver {
  id: string;
  label: string | null;
  lat: number;
  lng: number;
  heading_deg: number;
  language: 'en' | 'ur';
}

export interface ActiveIncident {
  id: string;
  status: string;
  severity: 'critical' | 'urgent' | 'routine' | null;
  route_polyline: Array<[number, number]> | null;
  eta_initial_s: number | null;
  eta_final_s: number | null;
  eta_baseline_no_corridor_s: number | null;
  dispatched_at: string;
  arrived_at: string | null;
}

export interface AgentTrace {
  id: string;
  agent_name: string;
  monitor_tick: number;
  reasoning: string | null;
  success: boolean;
  latency_ms: number | null;
  created_at: string;
}

export interface LightHold {
  id: string;
  light_id: string;
  monitor_tick: number;
  hold_duration_s: number;
  cross_traffic_delay_s: number;
  time_saved_s: number;
  natural_green_at_arrival: boolean;
  justification: string | null;
  created_at: string;
}

interface RealtimeReturn {
  hospitals: Hospital[];
  drivers: SeededDriver[];
  lights: Map<string, Light>;
  ambulances: Map<string, Ambulance>;
  activeIncident: ActiveIncident | null;
  traces: AgentTrace[];
  holds: LightHold[];
  allNotifications: Notification[];
  latestNotification: Notification | null;
  clearNotification: () => void;
  loaded: boolean;
}

// ============================================================
// Hook
// ============================================================
export function useRealtimeState(driverId?: string): RealtimeReturn {
  const [hospitals, setHospitals] = useState<Hospital[]>([]);
  const [drivers, setDrivers] = useState<SeededDriver[]>([]);
  const [lights, setLights] = useState<Map<string, Light>>(new Map());
  const [ambulances, setAmbulances] = useState<Map<string, Ambulance>>(new Map());
  const [activeIncident, setActiveIncident] = useState<ActiveIncident | null>(null);
  const [traces, setTraces] = useState<AgentTrace[]>([]);
  const [holds, setHolds] = useState<LightHold[]>([]);
  const [allNotifications, setAllNotifications] = useState<Notification[]>([]);
  const [latestNotification, setLatestNotification] = useState<Notification | null>(null);
  const [loaded, setLoaded] = useState(false);

  // ---------- initial fetch + seeded-table subs ----------
  useEffect(() => {
    if (!isConfigured) return;

    let cancelled = false;

    const fetchInitial = async () => {
      const [hRes, dRes, lRes, aRes, iRes] = await Promise.all([
        supabase.from('hospitals').select('id, name, position'),
        supabase.from('drivers').select('id, label, position, heading_deg, language'),
        supabase.from('lights').select('id, label, position, state, default_cycle_s'),
        supabase.from('ambulances').select('*'),
        supabase
          .from('incidents')
          .select(
            'id, status, severity, route_polyline, eta_initial_s, eta_final_s, eta_baseline_no_corridor_s, dispatched_at, arrived_at',
          )
          .order('dispatched_at', { ascending: false })
          .limit(1),
      ]);

      if (cancelled) return;

      setHospitals(
        (hRes.data ?? []).map((h: any) => ({ id: h.id, name: h.name, ...parsePoint(h.position) })),
      );
      setDrivers(
        (dRes.data ?? []).map((d: any) => ({
          id: d.id,
          label: d.label,
          heading_deg: d.heading_deg,
          language: d.language,
          ...parsePoint(d.position),
        })),
      );
      const lm = new Map<string, Light>();
      for (const l of lRes.data ?? []) {
        lm.set(l.id, {
          id: l.id,
          label: l.label,
          state: l.state,
          default_cycle_s: l.default_cycle_s,
          ...parsePoint(l.position),
        });
      }
      setLights(lm);
      const am = new Map<string, Ambulance>();
      for (const a of aRes.data ?? []) am.set(a.id, parseAmbulance(a));
      setAmbulances(am);
      const inc = (iRes.data?.[0] as ActiveIncident | undefined) ?? null;
      setActiveIncident(inc);
      setLoaded(true);
    };

    fetchInitial();

    const lightsChan = supabase
      .channel('rt:lights')
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'lights' },
        (payload) => {
          setLights((prev) => {
            const next = new Map(prev);
            const row = (payload.new ?? payload.old) as any;
            if (payload.eventType === 'DELETE') next.delete(row.id);
            else
              next.set(row.id, {
                id: row.id,
                label: row.label,
                state: row.state,
                default_cycle_s: row.default_cycle_s,
                ...parsePoint(row.position),
              });
            return next;
          });
        },
      )
      .subscribe();

    const ambChan = supabase
      .channel('rt:ambulances')
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'ambulances' },
        (payload) => {
          setAmbulances((prev) => {
            const next = new Map(prev);
            const row = (payload.new ?? payload.old) as any;
            if (payload.eventType === 'DELETE') next.delete(row.id);
            else next.set(row.id, parseAmbulance(row));
            return next;
          });
        },
      )
      .subscribe();

    const incChan = supabase
      .channel('rt:incidents')
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'incidents' },
        (payload) => {
          const row = payload.new as any;
          if (!row) return;
          const ai: ActiveIncident = {
            id: row.id,
            status: row.status,
            severity: row.severity,
            route_polyline: row.route_polyline,
            eta_initial_s: row.eta_initial_s,
            eta_final_s: row.eta_final_s,
            eta_baseline_no_corridor_s: row.eta_baseline_no_corridor_s,
            dispatched_at: row.dispatched_at,
            arrived_at: row.arrived_at,
          };
          // Always swap to the freshest dispatched/in_transit. For "arrived"
          // we keep showing it so the dispatcher sees the outcome card.
          setActiveIncident((prev) => {
            if (!prev) return ai;
            if (ai.dispatched_at >= prev.dispatched_at) return ai;
            return prev;
          });
        },
      )
      .subscribe();

    return () => {
      cancelled = true;
      supabase.removeChannel(lightsChan);
      supabase.removeChannel(ambChan);
      supabase.removeChannel(incChan);
    };
  }, []);

  // ---------- per-incident subs (traces, holds, all notifications) ----------
  useEffect(() => {
    if (!isConfigured || !activeIncident) {
      setTraces([]);
      setHolds([]);
      setAllNotifications([]);
      return;
    }
    const incidentId = activeIncident.id;
    let cancelled = false;

    const fetchExisting = async () => {
      const [tRes, hRes, nRes] = await Promise.all([
        supabase
          .from('agent_traces')
          .select('id, agent_name, monitor_tick, reasoning, success, latency_ms, created_at')
          .eq('incident_id', incidentId)
          .order('created_at', { ascending: true }),
        supabase
          .from('light_holds')
          .select(
            'id, light_id, monitor_tick, hold_duration_s, cross_traffic_delay_s, time_saved_s, natural_green_at_arrival, justification, created_at',
          )
          .eq('incident_id', incidentId)
          .order('created_at', { ascending: true }),
        supabase
          .from('notifications')
          .select('*')
          .eq('incident_id', incidentId)
          .order('created_at', { ascending: true }),
      ]);
      if (cancelled) return;
      setTraces((tRes.data ?? []) as AgentTrace[]);
      setHolds((hRes.data ?? []) as LightHold[]);
      setAllNotifications((nRes.data ?? []) as Notification[]);
    };
    fetchExisting();

    // Note: agent_traces and light_holds aren't on the realtime publication
    // (they're service-role-only tables). The dispatcher's incident card
    // would still see them if added to the publication, but for now we poll.
    const poll = setInterval(fetchExisting, 2000);

    const notifChan = supabase
      .channel(`rt:notifications:incident:${incidentId}`)
      .on(
        'postgres_changes',
        {
          event: '*',
          schema: 'public',
          table: 'notifications',
          filter: `incident_id=eq.${incidentId}`,
        },
        (payload) => {
          if (payload.eventType === 'INSERT') {
            const incoming = payload.new as Notification;
            setAllNotifications((prev) => {
              // Strict Mode runs effects twice in dev → subscriptions can
              // fire the same INSERT twice. Polling also racing with
              // Realtime can land the same row. Dedupe by id.
              if (prev.some((n) => n.id === incoming.id)) return prev;
              return [...prev, incoming];
            });
          } else if (payload.eventType === 'UPDATE') {
            setAllNotifications((prev) =>
              prev.map((n) =>
                n.id === (payload.new as Notification).id ? (payload.new as Notification) : n,
              ),
            );
          } else if (payload.eventType === 'DELETE') {
            const id = (payload.old as any).id;
            setAllNotifications((prev) => prev.filter((n) => n.id !== id));
          }
        },
      )
      .subscribe();

    return () => {
      cancelled = true;
      clearInterval(poll);
      supabase.removeChannel(notifChan);
    };
  }, [activeIncident?.id]);

  // ---------- per-driver notification sub ----------
  useEffect(() => {
    if (!isConfigured || !driverId) return;
    const chan = supabase
      .channel(`rt:notifications:driver:${driverId}`)
      .on(
        'postgres_changes',
        {
          event: 'INSERT',
          schema: 'public',
          table: 'notifications',
          filter: `driver_id=eq.${driverId}`,
        },
        (payload) => setLatestNotification(payload.new as Notification),
      )
      .subscribe();

    return () => {
      supabase.removeChannel(chan);
    };
  }, [driverId]);

  return useMemo(
    () => ({
      hospitals,
      drivers,
      lights,
      ambulances,
      activeIncident,
      traces,
      holds,
      allNotifications,
      latestNotification,
      clearNotification: () => setLatestNotification(null),
      loaded,
    }),
    [
      hospitals,
      drivers,
      lights,
      ambulances,
      activeIncident,
      traces,
      holds,
      allNotifications,
      latestNotification,
      loaded,
    ],
  );
}

// ============================================================
// PostGIS WKB hex decoding
// ============================================================
function parsePoint(raw: unknown): { lat: number; lng: number } {
  if (typeof raw === 'string') {
    if (raw.startsWith('0101') || raw.startsWith('00')) return decodeWkbPoint(raw);
    const m = raw.match(/POINT\s*\(\s*(-?\d+\.?\d*)\s+(-?\d+\.?\d*)\s*\)/i);
    if (m) return { lat: parseFloat(m[2]), lng: parseFloat(m[1]) };
  }
  if (raw && typeof raw === 'object') {
    const coords = (raw as any).coordinates;
    if (Array.isArray(coords) && coords.length >= 2) {
      return { lat: coords[1], lng: coords[0] };
    }
  }
  return { lat: 0, lng: 0 };
}

function decodeWkbPoint(hex: string): { lat: number; lng: number } {
  const cleaned = hex.replace(/^\\x/, '');
  const hasSrid = cleaned.length >= 50;
  const offset = hasSrid ? 9 : 5;
  const bytes = new Uint8Array(
    (cleaned.match(/.{1,2}/g) ?? []).map((b) => parseInt(b, 16)),
  );
  const view = new DataView(bytes.buffer);
  const lng = view.getFloat64(offset, true);
  const lat = view.getFloat64(offset + 8, true);
  return { lat, lng };
}

function parseAmbulance(row: any): Ambulance {
  const { lat, lng } = parsePoint(row.position);
  return {
    id: row.id,
    incident_id: row.incident_id,
    lat,
    lng,
    heading_deg: row.heading_deg ?? 0,
    speed_kph: row.speed_kph ?? 0,
    updated_at: row.updated_at,
  };
}
