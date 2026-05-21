import { MaterialCommunityIcons } from '@expo/vector-icons';
import { useEffect, useMemo, useRef } from 'react';
import {
  Animated,
  Pressable,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import MapView, { Marker, Polyline, PROVIDER_GOOGLE } from 'react-native-maps';

import {
  AmbulanceMarker,
  LightMarker,
} from '../../components/Markers';
import { formatDistance } from '../../lib/format';
import { isConfigured, supabase } from '../../lib/supabase';
import type { NotifyAction, NotifySeverity } from '../../lib/types';
import { useRealtimeState } from '../../lib/useRealtimeState';

// Demo driver — production reads from auth.uid(). D7 is in the mock conflicts.
const DEMO_DRIVER_ID = '22222222-2222-2222-2222-000000000007';
const DEMO_DRIVER_POSITION = { latitude: 33.6678, longitude: 73.0410 };

const INITIAL_REGION = {
  latitude: DEMO_DRIVER_POSITION.latitude,
  longitude: DEMO_DRIVER_POSITION.longitude,
  latitudeDelta: 0.012,
  longitudeDelta: 0.012,
};

export default function DriverScreen() {
  const {
    lights,
    ambulances,
    activeIncident,
    latestNotification,
    clearNotification,
  } = useRealtimeState(DEMO_DRIVER_ID);
  const pulse = useRef(new Animated.Value(0)).current;

  const polylineCoords = useMemo(() => {
    if (!activeIncident?.route_polyline) return [];
    return activeIncident.route_polyline.map(([lat, lng]) => ({
      latitude: lat,
      longitude: lng,
    }));
  }, [activeIncident?.route_polyline]);

  const ambulance = useMemo(() => {
    if (!activeIncident) return null;
    for (const a of ambulances.values()) {
      if (a.incident_id === activeIncident.id) return a;
    }
    return null;
  }, [ambulances, activeIncident]);

  // Pulse the driver "you are here" dot when a corridor is active.
  useEffect(() => {
    if (!activeIncident) return;
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulse, { toValue: 1, duration: 900, useNativeDriver: true }),
        Animated.timing(pulse, { toValue: 0, duration: 900, useNativeDriver: true }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [activeIncident, pulse]);

  const acknowledge = async () => {
    if (!latestNotification) return;
    await supabase
      .from('notifications')
      .update({ acknowledged_at: new Date().toISOString() })
      .eq('id', latestNotification.id);
    clearNotification();
  };

  const haloScale = pulse.interpolate({ inputRange: [0, 1], outputRange: [1, 2] });
  const haloOpacity = pulse.interpolate({ inputRange: [0, 1], outputRange: [0.5, 0] });

  const hasNotification = !!latestNotification;
  const notification = latestNotification;

  return (
    <View style={styles.container}>
      <MapView
        provider={PROVIDER_GOOGLE}
        style={StyleSheet.absoluteFill}
        initialRegion={INITIAL_REGION}
        customMapStyle={DARK_MAP_STYLE}
        showsCompass={false}
        showsScale={false}
        rotateEnabled={false}
      >
        {/* Driver's "you are here" pulsing dot */}
        <Marker
          coordinate={DEMO_DRIVER_POSITION}
          anchor={{ x: 0.5, y: 0.5 }}
          title="You"
        >
          <View style={styles.youWrap}>
            {activeIncident && (
              <Animated.View
                style={[
                  styles.youHalo,
                  { transform: [{ scale: haloScale }], opacity: haloOpacity },
                ]}
              />
            )}
            <View style={styles.youInner} />
          </View>
        </Marker>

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

      {/* ====================== NOTIFICATION BANNER (turn-by-turn style) */}
      {hasNotification && notification && (
        <View
          style={[
            styles.notificationCard,
            { backgroundColor: bannerColor(notification.severity) },
          ]}
        >
          <View style={styles.notifTopRow}>
            <Text style={styles.notifKicker}>AMBULANCE CORRIDOR</Text>
            <Text style={styles.notifKicker}>
              {notification.distance_m != null ? formatDistance(notification.distance_m) : ''}
            </Text>
          </View>
          <View style={styles.notifMainRow}>
            <View style={styles.actionIcon}>
              <MaterialCommunityIcons
                name={actionIcon(notification.action)}
                size={56}
                color="#fff"
              />
            </View>
            <View style={styles.notifTextWrap}>
              <Text style={styles.notifAction}>
                {actionTitle(notification.action)}
              </Text>
              <Text style={styles.notifEn} numberOfLines={2}>
                {notification.message_en}
              </Text>
              <Text style={styles.notifUr} numberOfLines={2}>
                {notification.message_ur}
              </Text>
            </View>
          </View>
          <Pressable style={styles.ackButton} onPress={acknowledge}>
            <MaterialCommunityIcons name="check-bold" size={16} color="#0b3d2e" />
            <Text style={styles.ackText}>I've moved</Text>
          </Pressable>
        </View>
      )}

      {/* ====================== IDLE OVERLAY (no notification) */}
      {!hasNotification && (
        <View style={styles.statusBar}>
          {activeIncident ? (
            <View style={styles.statusRow}>
              <View style={styles.statusDotPulse} />
              <View style={{ flex: 1 }}>
                <Text style={styles.statusTitle}>
                  Ambulance approaching
                </Text>
                <Text style={styles.statusSub}>
                  {activeIncident.severity?.toUpperCase() ?? 'CORRIDOR'} corridor active  ·  watching for alerts on your route
                </Text>
              </View>
              <MaterialCommunityIcons name="ambulance" size={20} color="#7be0b3" />
            </View>
          ) : (
            <View style={styles.statusRow}>
              <View style={styles.statusDotIdle} />
              <View style={{ flex: 1 }}>
                <Text style={styles.statusTitle}>Watching for alerts</Text>
                <Text style={styles.statusSub}>
                  No active corridor. You'll be notified if an ambulance approaches.
                </Text>
              </View>
            </View>
          )}
        </View>
      )}

      {!isConfigured && (
        <View style={styles.warning}>
          <Text style={styles.warningText}>
            Supabase env not configured.
          </Text>
        </View>
      )}

      {/* Driver identity chip — useful in demos so you know which seeded driver this is */}
      <View style={styles.driverChip}>
        <Text style={styles.driverChipText}>Driver D7  ·  Urdu</Text>
      </View>
    </View>
  );
}

function bannerColor(s: NotifySeverity | null): string {
  switch (s) {
    case 'urgent':
      return '#b91c1c';
    case 'warning':
      return '#b45309';
    case 'info':
      return '#1d4ed8';
    default:
      return '#1d4ed8';
  }
}

function actionTitle(a: NotifyAction): string {
  switch (a) {
    case 'move_right':
      return 'MOVE RIGHT';
    case 'move_left':
      return 'MOVE LEFT';
    case 'stop':
      return 'STOP';
    case 'hold_at_green':
      return 'HOLD AT GREEN';
    case 'clear_lane':
      return 'CLEAR LANE';
  }
}

function actionIcon(a: NotifyAction): keyof typeof MaterialCommunityIcons.glyphMap {
  switch (a) {
    case 'move_right':
      return 'arrow-right-bold';
    case 'move_left':
      return 'arrow-left-bold';
    case 'stop':
      return 'octagon';
    case 'hold_at_green':
      return 'traffic-light';
    case 'clear_lane':
      return 'exit-run';
  }
}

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

const styles = StyleSheet.create({
  container: { flex: 1 },

  // Driver "you are here"
  youWrap: {
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
  },
  youHalo: {
    position: 'absolute',
    width: 32,
    height: 32,
    borderRadius: 999,
    backgroundColor: 'rgba(59, 130, 246, 0.4)',
  },
  youInner: {
    width: 16,
    height: 16,
    borderRadius: 999,
    backgroundColor: '#3b82f6',
    borderWidth: 3,
    borderColor: '#fff',
  },

  // Notification card
  notificationCard: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    paddingTop: 14,
    paddingBottom: 14,
    paddingHorizontal: 16,
    gap: 10,
    elevation: 8,
    shadowColor: '#000',
    shadowOpacity: 0.4,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 4 },
  },
  notifTopRow: { flexDirection: 'row', justifyContent: 'space-between' },
  notifKicker: {
    color: 'rgba(255,255,255,0.75)',
    fontSize: 11,
    fontWeight: '800',
    letterSpacing: 2,
  },
  notifMainRow: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  actionIcon: {
    width: 72,
    height: 72,
    borderRadius: 12,
    backgroundColor: 'rgba(0,0,0,0.25)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  notifTextWrap: { flex: 1, gap: 2 },
  notifAction: {
    color: '#fff',
    fontSize: 24,
    fontWeight: '800',
    letterSpacing: 1,
  },
  notifEn: { color: '#fff', fontSize: 14, fontWeight: '600' },
  notifUr: { color: 'rgba(255,255,255,0.85)', fontSize: 15, fontWeight: '500' },
  ackButton: {
    backgroundColor: '#fff',
    paddingVertical: 10,
    borderRadius: 8,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
  },
  ackText: { color: '#0b3d2e', fontWeight: '800', fontSize: 14, letterSpacing: 0.5 },

  // Idle status bar at bottom
  statusBar: {
    position: 'absolute',
    bottom: 24,
    left: 16,
    right: 16,
    backgroundColor: 'rgba(15,17,21,0.92)',
    paddingVertical: 12,
    paddingHorizontal: 14,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: '#1f2937',
  },
  statusRow: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  statusDotPulse: {
    width: 10,
    height: 10,
    borderRadius: 999,
    backgroundColor: '#7be0b3',
  },
  statusDotIdle: {
    width: 10,
    height: 10,
    borderRadius: 999,
    backgroundColor: '#475569',
  },
  statusTitle: { color: '#fff', fontSize: 14, fontWeight: '700' },
  statusSub: { color: '#94a3b8', fontSize: 11, marginTop: 2 },

  // Top-left driver chip
  driverChip: {
    position: 'absolute',
    top: 16,
    left: 16,
    backgroundColor: 'rgba(15,17,21,0.88)',
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: '#1f2937',
  },
  driverChipText: { color: '#cfd2d8', fontSize: 11, fontWeight: '600', letterSpacing: 0.5 },

  warning: {
    position: 'absolute',
    bottom: 80,
    left: 16,
    right: 16,
    padding: 10,
    backgroundColor: 'rgba(0,0,0,0.85)',
    borderRadius: 8,
  },
  warningText: { color: '#ffb', fontSize: 12 },
});
