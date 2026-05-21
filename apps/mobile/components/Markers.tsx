import { MaterialCommunityIcons } from '@expo/vector-icons';
import { useEffect, useRef } from 'react';
import { Animated, StyleSheet, Text, View } from 'react-native';
import { Marker } from 'react-native-maps';

import type { Light, NotifySeverity } from '../lib/types';

type LatLng = { latitude: number; longitude: number };

interface HospitalProps {
  position: LatLng;
  name: string;
}
export function HospitalMarker({ position, name }: HospitalProps) {
  return (
    <Marker coordinate={position} title={name} anchor={{ x: 0.5, y: 0.5 }}>
      <View style={[markerStyles.dot, markerStyles.hospital]}>
        <MaterialCommunityIcons name="hospital-box" size={14} color="#fff" />
      </View>
    </Marker>
  );
}

interface DriverProps {
  position: LatLng;
  label?: string | null;
  language?: 'en' | 'ur';
  inConflict?: boolean;
  severity?: NotifySeverity | null;
}
export function DriverMarker({ position, label, language, inConflict, severity }: DriverProps) {
  const tint = inConflict
    ? severity === 'urgent'
      ? '#ff5252'
      : severity === 'warning'
        ? '#ffb454'
        : '#9ad'
    : language === 'ur'
      ? '#7ba0e0'
      : '#a09a7b';
  return (
    <Marker coordinate={position} title={label ?? 'Driver'} anchor={{ x: 0.5, y: 0.5 }}>
      <View
        style={[
          markerStyles.dot,
          { backgroundColor: tint, width: inConflict ? 20 : 14, height: inConflict ? 20 : 14 },
        ]}
      >
        {inConflict ? (
          <MaterialCommunityIcons name="car" size={11} color="#fff" />
        ) : null}
      </View>
    </Marker>
  );
}

interface LightProps {
  position: LatLng;
  state: Light['state'];
  label?: string | null;
}
export function LightMarker({ position, state, label }: LightProps) {
  const pulse = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    if (state !== 'held') return;
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulse, { toValue: 1, duration: 700, useNativeDriver: true }),
        Animated.timing(pulse, { toValue: 0, duration: 700, useNativeDriver: true }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [pulse, state]);

  const color =
    state === 'green' || state === 'held'
      ? '#4ade80'
      : state === 'red'
        ? '#ef4444'
        : state === 'yellow'
          ? '#fbbf24'
          : '#888';

  const haloScale = pulse.interpolate({ inputRange: [0, 1], outputRange: [1, 2.2] });
  const haloOpacity = pulse.interpolate({ inputRange: [0, 1], outputRange: [0.6, 0] });

  return (
    <Marker coordinate={position} title={label ?? 'Light'} anchor={{ x: 0.5, y: 0.5 }}>
      <View style={markerStyles.lightWrap}>
        {state === 'held' && (
          <Animated.View
            style={[
              markerStyles.lightHalo,
              { transform: [{ scale: haloScale }], opacity: haloOpacity },
            ]}
          />
        )}
        <View style={[markerStyles.lightInner, { backgroundColor: color }]} />
      </View>
    </Marker>
  );
}

interface AmbulanceProps {
  position: LatLng;
  headingDeg: number;
  speedKph?: number;
}
export function AmbulanceMarker({ position, headingDeg, speedKph }: AmbulanceProps) {
  return (
    <Marker
      coordinate={position}
      anchor={{ x: 0.5, y: 0.5 }}
      title={`Ambulance${speedKph ? `  ·  ${speedKph} kph` : ''}`}
      flat
      rotation={headingDeg}
    >
      <View style={markerStyles.ambulance}>
        <View style={markerStyles.ambulanceHalo} />
        <View style={markerStyles.ambulanceBody}>
          <MaterialCommunityIcons name="ambulance" size={18} color="#fff" />
        </View>
        <View style={markerStyles.ambulanceArrow} />
      </View>
    </Marker>
  );
}

interface CalloutChipProps {
  text: string;
  color?: string;
}
export function CalloutChip({ text, color = '#7be0b3' }: CalloutChipProps) {
  return (
    <View style={[markerStyles.chip, { borderColor: color }]}>
      <Text style={[markerStyles.chipText, { color }]}>{text}</Text>
    </View>
  );
}

const markerStyles = StyleSheet.create({
  dot: {
    width: 14,
    height: 14,
    borderRadius: 999,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 2,
    borderColor: '#0f1115',
  },
  hospital: {
    width: 24,
    height: 24,
    backgroundColor: '#22d3ee',
    borderColor: '#fff',
  },
  lightWrap: {
    width: 28,
    height: 28,
    alignItems: 'center',
    justifyContent: 'center',
  },
  lightHalo: {
    position: 'absolute',
    width: 16,
    height: 16,
    borderRadius: 999,
    backgroundColor: '#4ade80',
  },
  lightInner: {
    width: 14,
    height: 14,
    borderRadius: 999,
    borderWidth: 2,
    borderColor: '#0f1115',
  },
  ambulance: {
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
  },
  ambulanceHalo: {
    position: 'absolute',
    width: 40,
    height: 40,
    borderRadius: 999,
    backgroundColor: 'rgba(239, 68, 68, 0.25)',
  },
  ambulanceBody: {
    width: 30,
    height: 30,
    borderRadius: 999,
    backgroundColor: '#dc2626',
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 2,
    borderColor: '#fff',
  },
  ambulanceArrow: {
    position: 'absolute',
    top: -3,
    width: 0,
    height: 0,
    borderLeftWidth: 5,
    borderRightWidth: 5,
    borderBottomWidth: 8,
    borderLeftColor: 'transparent',
    borderRightColor: 'transparent',
    borderBottomColor: '#dc2626',
  },
  chip: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 4,
    borderWidth: 1,
    backgroundColor: 'rgba(0,0,0,0.7)',
  },
  chipText: {
    fontSize: 11,
    fontWeight: '700',
  },
});
