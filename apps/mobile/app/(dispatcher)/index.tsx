import { MaterialCommunityIcons } from '@expo/vector-icons';
import { useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Animated,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import MapView, { Polyline, PROVIDER_GOOGLE } from 'react-native-maps';

import {
  AmbulanceMarker,
  DriverMarker,
  HospitalMarker,
  LightMarker,
} from '../../components/Markers';
import { formatDistance, formatMmSs, formatRelative, shortId } from '../../lib/format';
import { isConfigured, supabase } from '../../lib/supabase';
import type { AgentTrace, LightHold } from '../../lib/useRealtimeState';
import { useRealtimeState } from '../../lib/useRealtimeState';

const HOSPITAL_SHIFA = '00000000-0000-0000-0000-000000000002';
const ORIGIN_G10 = { lat: 33.6712, lng: 72.9985 };
const DEST_SHIFA = { lat: 33.6612, lng: 73.0683 };

const INITIAL_REGION = {
  latitude: 33.665,
  longitude: 73.033,
  latitudeDelta: 0.045,
  longitudeDelta: 0.07,
};

const SCENARIOS = [
  {
    label: 'Cardiac arrest',
    patient: '65yo male, chest pain, BP 80/50, diaphoretic',
  },
  {
    label: 'Trauma',
    patient: 'Motorcycle crash, head injury, GCS 7',
  },
  {
    label: 'Stroke',
    patient: 'F-40s, left-sided weakness, slurred speech, onset 25 min ago',
  },
];

export default function DispatcherScreen() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [scenarioIdx, setScenarioIdx] = useState(0);
  const mapRef = useRef<MapView | null>(null);

  const {
    hospitals,
    drivers,
    lights,
    ambulances,
    activeIncident,
    traces,
    holds,
    allNotifications,
    loaded,
  } = useRealtimeState();

  // Build the polyline once per route change.
  const polylineCoords = useMemo(() => {
    if (!activeIncident?.route_polyline) return [];
    return activeIncident.route_polyline.map(([lat, lng]) => ({
      latitude: lat,
      longitude: lng,
    }));
  }, [activeIncident?.route_polyline]);

  // The ambulance for the active incident, if any.
  const ambulance = useMemo(() => {
    if (!activeIncident) return null;
    for (const a of ambulances.values()) {
      if (a.incident_id === activeIncident.id) return a;
    }
    return null;
  }, [ambulances, activeIncident]);

  // Drivers in conflict — anyone with an unack'd notification for the active incident.
  const conflictedDrivers = useMemo(() => {
    const map = new Map<string, { severity: 'info' | 'warning' | 'urgent' }>();
    for (const n of allNotifications) {
      if (!n.acknowledged_at) map.set(n.driver_id, { severity: n.severity });
    }
    return map;
  }, [allNotifications]);

  const activityFeed = useMemo(
    () => buildActivityFeed(traces, holds, allNotifications, lights),
    [traces, holds, allNotifications, lights],
  );

  const heldCount = useMemo(
    () => Array.from(lights.values()).filter((l) => l.state === 'held').length,
    [lights],
  );

  const dispatchScenario = async () => {
    setBusy(true);
    setError(null);
    try {
      const { error: err } = await supabase.from('incidents').insert({
        patient_condition: SCENARIOS[scenarioIdx].patient,
        caller_description: `Dispatcher console — ${SCENARIOS[scenarioIdx].label}`,
        origin: `POINT(${ORIGIN_G10.lng} ${ORIGIN_G10.lat})`,
        destination: `POINT(${DEST_SHIFA.lng} ${DEST_SHIFA.lat})`,
        hospital_id: HOSPITAL_SHIFA,
        status: 'dispatched',
      });
      if (err) throw err;
      mapRef.current?.animateToRegion(INITIAL_REGION, 800);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={styles.container}>
      {/* ============ MAP ============ */}
      <View style={styles.mapWrap}>
        <MapView
          ref={mapRef}
          provider={PROVIDER_GOOGLE}
          style={styles.map}
          initialRegion={INITIAL_REGION}
          customMapStyle={DARK_MAP_STYLE}
        >
          {hospitals.map((h) => (
            <HospitalMarker
              key={h.id}
              position={{ latitude: h.lat, longitude: h.lng }}
              name={h.name}
            />
          ))}
          {drivers.map((d) => {
            const conflict = conflictedDrivers.get(d.id);
            return (
              <DriverMarker
                key={d.id}
                position={{ latitude: d.lat, longitude: d.lng }}
                label={d.label}
                language={d.language}
                inConflict={!!conflict}
                severity={conflict?.severity ?? null}
              />
            );
          })}
          {Array.from(lights.values()).map((l) => (
            <LightMarker
              key={l.id}
              position={{ latitude: l.lat, longitude: l.lng }}
              state={l.state}
              label={l.label}
            />
          ))}
          {polylineCoords.length > 1 && (
            <Polyline
              coordinates={polylineCoords}
              strokeColor="#7be0b3"
              strokeWidth={5}
              lineCap="round"
            />
          )}
          {ambulance && (
            <AmbulanceMarker
              position={{ latitude: ambulance.lat, longitude: ambulance.lng }}
              headingDeg={ambulance.heading_deg}
              speedKph={ambulance.speed_kph}
            />
          )}
        </MapView>

        {/* Overlay legend top-right */}
        <View style={styles.legendOverlay}>
          <LegendRow color="#22d3ee" label="Hospital" />
          <LegendRow color="#dc2626" label="Ambulance" />
          <LegendRow color="#4ade80" label="Green / held" />
          <LegendRow color="#ef4444" label="Red" />
          <LegendRow color="#ff5252" label="Driver in corridor" />
        </View>

        {/* Active-incident HUD top-left */}
        {activeIncident && (
          <View style={styles.hud}>
            <View style={styles.hudHeader}>
              <Text style={styles.hudKicker}>Active corridor</Text>
              <View style={[styles.sevPill, severityPillStyle(activeIncident.severity)]}>
                <Text style={styles.sevPillText}>
                  {(activeIncident.severity ?? '...').toUpperCase()}
                </Text>
              </View>
            </View>
            <Text style={styles.hudId}>{shortId(activeIncident.id, 8)}</Text>
          </View>
        )}
      </View>

      {/* ============ BOTTOM PANEL ============ */}
      <ScrollView style={styles.panel} contentContainerStyle={styles.panelContent}>
        {!isConfigured && (
          <Text style={styles.warning}>Supabase env not configured.</Text>
        )}

        {!loaded && isConfigured && (
          <View style={styles.row}>
            <ActivityIndicator color="#7be0b3" />
            <Text style={styles.muted}>Loading state…</Text>
          </View>
        )}

        {/* KPI strip */}
        {activeIncident && (
          <View style={styles.kpiRow}>
            <KpiCell
              label="ETA"
              value={activeIncident.eta_initial_s ? formatMmSs(activeIncident.eta_initial_s) : '—'}
            />
            <KpiCell
              label="Speed"
              value={ambulance ? String(ambulance.speed_kph) : '—'}
              unit="kph"
            />
            <KpiCell label="Lights held" value={`${heldCount} / ${lights.size}`} />
            <KpiCell
              label="Notified"
              value={String(new Set(allNotifications.map((n) => n.driver_id)).size)}
            />
          </View>
        )}

        {/* Outcome card when arrived */}
        {activeIncident?.status === 'arrived' && activeIncident.eta_baseline_no_corridor_s && (
          <View style={styles.outcomeCard}>
            <View style={styles.outcomeHeader}>
              <MaterialCommunityIcons name="check-circle" size={18} color="#7be0b3" />
              <Text style={styles.outcomeTitle}>Trip complete</Text>
            </View>
            <Text style={styles.outcomeLine}>
              Saved{' '}
              <Text style={styles.outcomeBig}>
                {formatMmSs(
                  (activeIncident.eta_baseline_no_corridor_s ?? 0) -
                    (activeIncident.eta_final_s ?? activeIncident.eta_initial_s ?? 0),
                )}
              </Text>{' '}
              vs no-corridor baseline
            </Text>
            <Text style={styles.outcomeSub}>
              corridor: {formatMmSs(activeIncident.eta_final_s ?? activeIncident.eta_initial_s ?? 0)}
              {'   '}·{'   '}baseline: {formatMmSs(activeIncident.eta_baseline_no_corridor_s)}
            </Text>
          </View>
        )}

        {/* Activity feed */}
        <View style={styles.feedHeader}>
          <Text style={styles.sectionTitle}>Live activity</Text>
          {activityFeed.length > 0 && (
            <Text style={styles.muted}>{activityFeed.length} events</Text>
          )}
        </View>
        <View style={styles.feed}>
          {activityFeed.length === 0 && (
            <Text style={styles.muted}>
              No activity yet — pick a scenario below and dispatch to begin.
            </Text>
          )}
          {activityFeed.slice(0, 20).map((e) => (
            <FeedRow key={e.key} event={e} />
          ))}
        </View>

        {/* Dispatch controls */}
        <View style={styles.controls}>
          <Text style={styles.sectionTitle}>Spawn a scenario</Text>
          <View style={styles.scenarioRow}>
            {SCENARIOS.map((s, i) => (
              <Pressable
                key={s.label}
                onPress={() => setScenarioIdx(i)}
                style={[
                  styles.scenarioChip,
                  scenarioIdx === i && styles.scenarioChipActive,
                ]}
              >
                <Text
                  style={[
                    styles.scenarioChipText,
                    scenarioIdx === i && styles.scenarioChipTextActive,
                  ]}
                >
                  {s.label}
                </Text>
              </Pressable>
            ))}
          </View>
          <Text style={styles.patient}>{SCENARIOS[scenarioIdx].patient}</Text>
          <Pressable
            style={[styles.button, (busy || !isConfigured) && styles.buttonDisabled]}
            onPress={dispatchScenario}
            disabled={busy || !isConfigured}
          >
            {busy ? (
              <ActivityIndicator color="#fff" />
            ) : (
              <View style={styles.buttonInner}>
                <MaterialCommunityIcons name="ambulance" size={20} color="#fff" />
                <Text style={styles.buttonText}>Dispatch ambulance</Text>
              </View>
            )}
          </Pressable>
          {error && <Text style={styles.error}>{error}</Text>}
        </View>

        <Text style={styles.routeFooter}>
          G-10 Markaz → Shifa International   ·   8.4 km
        </Text>
      </ScrollView>
    </View>
  );
}

// ============================================================
// Activity feed
// ============================================================
type FeedKind = 'agent' | 'hold' | 'notify';
interface FeedEvent {
  key: string;
  kind: FeedKind;
  at: string;
  title: string;
  detail?: string;
  color: string;
  icon: keyof typeof MaterialCommunityIcons.glyphMap;
}

function buildActivityFeed(
  traces: AgentTrace[],
  holds: LightHold[],
  notifications: ReturnType<typeof useRealtimeState>['allNotifications'],
  lights: Map<string, { label?: string | null }>,
): FeedEvent[] {
  // Use a Map keyed by composite key so any upstream duplicates collapse.
  const eventsByKey = new Map<string, FeedEvent>();

  for (const t of traces) {
    if (!t.success) continue;
    const meta = agentMeta(t.agent_name);
    eventsByKey.set(`t:${t.id}`, {
      key: `t:${t.id}`,
      kind: 'agent',
      at: t.created_at,
      title: `${meta.label} (tick ${t.monitor_tick})`,
      detail: t.reasoning ?? undefined,
      color: meta.color,
      icon: meta.icon,
    });
  }

  for (const h of holds) {
    if (h.hold_duration_s === 0 && h.natural_green_at_arrival) continue;
    const light = lights.get(h.light_id);
    eventsByKey.set(`h:${h.id}`, {
      key: `h:${h.id}`,
      kind: 'hold',
      at: h.created_at,
      title: `Light hold: ${light?.label ?? h.light_id.slice(-4)}  ·  +${h.hold_duration_s}s`,
      detail: h.justification ?? undefined,
      color: '#4ade80',
      icon: 'traffic-light',
    });
  }

  for (const n of notifications) {
    const last4 = n.driver_id.slice(-4);
    eventsByKey.set(`n:${n.id}`, {
      key: `n:${n.id}`,
      kind: 'notify',
      at: n.created_at,
      title: `Notify ${last4}: ${n.action.replace(/_/g, ' ')}`,
      detail: n.message_en,
      color: n.severity === 'urgent' ? '#ff5252' : '#fbbf24',
      icon: 'message-alert',
    });
  }

  return Array.from(eventsByKey.values()).sort((a, b) =>
    a.at < b.at ? 1 : -1,
  );
}

function agentMeta(name: string) {
  switch (name) {
    case 'triage':
      return { label: 'Triage decided', color: '#a78bfa', icon: 'medical-bag' as const };
    case 'dispatch':
      return { label: 'Dispatch routed', color: '#60a5fa', icon: 'map-marker-path' as const };
    case 'conflict':
      return { label: 'Conflicts found', color: '#f59e0b', icon: 'car-multiple' as const };
    case 'signal':
      return { label: 'Signal decided', color: '#34d399', icon: 'traffic-light' as const };
    case 'notify':
      return { label: 'Drivers notified', color: '#fbbf24', icon: 'message-alert' as const };
    case 'post_incident':
      return { label: 'Outcome', color: '#7be0b3', icon: 'check-decagram' as const };
    default:
      return { label: name, color: '#94a3b8', icon: 'circle-medium' as const };
  }
}

// ============================================================
// Helper components
// ============================================================
function FeedRow({ event }: { event: FeedEvent }) {
  return (
    <View style={styles.feedRow}>
      <View style={[styles.feedDot, { backgroundColor: event.color }]}>
        <MaterialCommunityIcons name={event.icon} size={11} color="#0f1115" />
      </View>
      <View style={styles.feedBody}>
        <View style={styles.feedTitleRow}>
          <Text style={styles.feedTitle}>{event.title}</Text>
          <Text style={styles.feedAt}>{formatRelative(event.at)}</Text>
        </View>
        {event.detail && (
          <Text style={styles.feedDetail} numberOfLines={3}>
            {event.detail}
          </Text>
        )}
      </View>
    </View>
  );
}

function KpiCell({ label, value, unit }: { label: string; value: string; unit?: string }) {
  return (
    <View style={styles.kpiCell}>
      <Text style={styles.kpiLabel}>{label}</Text>
      <Text style={styles.kpiValue}>
        {value}
        {unit ? <Text style={styles.kpiUnit}>{` ${unit}`}</Text> : null}
      </Text>
    </View>
  );
}

function LegendRow({ color, label }: { color: string; label: string }) {
  return (
    <View style={styles.legendItem}>
      <View style={[styles.legendDot, { backgroundColor: color }]} />
      <Text style={styles.legendLabel}>{label}</Text>
    </View>
  );
}

function severityPillStyle(s: string | null) {
  switch (s) {
    case 'critical':
      return { backgroundColor: '#dc2626' };
    case 'urgent':
      return { backgroundColor: '#d97706' };
    case 'routine':
      return { backgroundColor: '#2563eb' };
    default:
      return { backgroundColor: '#334155' };
  }
}

// ============================================================
// Dark map style for the Google Map
// ============================================================
const DARK_MAP_STYLE = [
  { elementType: 'geometry', stylers: [{ color: '#1d2330' }] },
  { elementType: 'labels.text.fill', stylers: [{ color: '#8e9aaf' }] },
  { elementType: 'labels.text.stroke', stylers: [{ color: '#0f1115' }] },
  { featureType: 'road', elementType: 'geometry', stylers: [{ color: '#2c3445' }] },
  { featureType: 'road', elementType: 'geometry.stroke', stylers: [{ color: '#1a1f2c' }] },
  { featureType: 'water', elementType: 'geometry', stylers: [{ color: '#0a1929' }] },
  { featureType: 'poi', stylers: [{ visibility: 'off' }] },
  { featureType: 'transit', stylers: [{ visibility: 'off' }] },
];

// ============================================================
// Styles
// ============================================================
const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#0f1115' },
  mapWrap: { flex: 1.1, position: 'relative' },
  map: { flex: 1 },

  hud: {
    position: 'absolute',
    top: 12,
    left: 12,
    backgroundColor: 'rgba(15,17,21,0.92)',
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 8,
    borderLeftWidth: 3,
    borderLeftColor: '#7be0b3',
  },
  hudHeader: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  hudKicker: {
    color: '#7be0b3',
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 1,
    textTransform: 'uppercase',
  },
  hudId: { color: '#94a3b8', fontSize: 10, fontFamily: 'monospace', marginTop: 2 },

  sevPill: { paddingHorizontal: 6, paddingVertical: 2, borderRadius: 4 },
  sevPillText: { color: '#fff', fontSize: 10, fontWeight: '800', letterSpacing: 1 },

  legendOverlay: {
    position: 'absolute',
    top: 12,
    right: 12,
    backgroundColor: 'rgba(15,17,21,0.92)',
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderRadius: 6,
    gap: 4,
  },
  legendItem: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  legendDot: { width: 8, height: 8, borderRadius: 999 },
  legendLabel: { color: '#cfd2d8', fontSize: 11 },

  panel: { flex: 1, backgroundColor: '#0f1115', borderTopWidth: 1, borderTopColor: '#1f2937' },
  panelContent: { padding: 12, gap: 14 },

  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  warning: { color: '#ffb', fontSize: 12 },
  muted: { color: '#6b7280', fontSize: 11 },
  error: { color: '#ff8b8b', fontSize: 12, marginTop: 4 },

  kpiRow: { flexDirection: 'row', gap: 8 },
  kpiCell: {
    flex: 1,
    backgroundColor: '#1a1f2c',
    paddingVertical: 8,
    paddingHorizontal: 10,
    borderRadius: 6,
  },
  kpiLabel: {
    color: '#6b7280',
    fontSize: 10,
    textTransform: 'uppercase',
    letterSpacing: 1,
  },
  kpiValue: { color: '#fff', fontSize: 20, fontWeight: '700', marginTop: 2 },
  kpiUnit: { color: '#6b7280', fontSize: 12, fontWeight: '400' },

  outcomeCard: {
    backgroundColor: '#0f2a1d',
    borderColor: '#1f5a3a',
    borderWidth: 1,
    borderRadius: 8,
    padding: 12,
    gap: 4,
  },
  outcomeHeader: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  outcomeTitle: { color: '#7be0b3', fontWeight: '700' },
  outcomeLine: { color: '#cfd2d8', fontSize: 14 },
  outcomeBig: { color: '#7be0b3', fontSize: 22, fontWeight: '800' },
  outcomeSub: { color: '#6b7280', fontSize: 11 },

  feedHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-end',
  },
  sectionTitle: { color: '#cfd2d8', fontSize: 14, fontWeight: '700' },
  feed: { gap: 8 },
  feedRow: { flexDirection: 'row', gap: 8 },
  feedDot: {
    width: 18,
    height: 18,
    borderRadius: 999,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 1,
  },
  feedBody: { flex: 1 },
  feedTitleRow: { flexDirection: 'row', justifyContent: 'space-between' },
  feedTitle: { color: '#fff', fontSize: 13, fontWeight: '600' },
  feedAt: { color: '#6b7280', fontSize: 11 },
  feedDetail: { color: '#94a3b8', fontSize: 12, marginTop: 2, lineHeight: 16 },

  controls: { gap: 8, marginTop: 6 },
  scenarioRow: { flexDirection: 'row', gap: 6, flexWrap: 'wrap' },
  scenarioChip: {
    paddingVertical: 6,
    paddingHorizontal: 10,
    borderRadius: 999,
    backgroundColor: '#1a1f2c',
  },
  scenarioChipActive: { backgroundColor: '#1f5a3a' },
  scenarioChipText: { color: '#94a3b8', fontSize: 12, fontWeight: '600' },
  scenarioChipTextActive: { color: '#fff' },
  patient: { color: '#cfd2d8', fontSize: 13, fontStyle: 'italic' },
  button: {
    backgroundColor: '#1a4a3a',
    paddingVertical: 14,
    borderRadius: 10,
    alignItems: 'center',
  },
  buttonInner: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  buttonDisabled: { opacity: 0.5 },
  buttonText: { color: '#fff', fontSize: 15, fontWeight: '700' },

  routeFooter: { color: '#6b7280', fontSize: 11, textAlign: 'center', marginTop: 4 },
});
