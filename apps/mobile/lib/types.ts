// Local shadows of the DB schema. Replace with `packages/types/src/supabase.gen.ts`
// once the migrations have been applied and `pnpm db:gen-types` has been run.

export type Severity = 'critical' | 'urgent' | 'routine';
export type IncidentStatus =
  | 'dispatched'
  | 'in_transit'
  | 'arrived'
  | 'no_route'
  | 'cancelled';
export type LightState = 'red' | 'yellow' | 'green' | 'held';
export type NotifyAction =
  | 'move_right'
  | 'move_left'
  | 'stop'
  | 'hold_at_green'
  | 'clear_lane';
export type NotifySeverity = 'info' | 'warning' | 'urgent';
export type Language = 'en' | 'ur';

export interface Hospital {
  id: string;
  name: string;
  lat: number;
  lng: number;
}

export interface Light {
  id: string;
  label: string | null;
  lat: number;
  lng: number;
  state: LightState;
  default_cycle_s: number;
}

export interface Ambulance {
  id: string;
  incident_id: string;
  lat: number;
  lng: number;
  heading_deg: number;
  speed_kph: number;
  updated_at: string;
}

export interface Notification {
  id: string;
  incident_id: string;
  driver_id: string;
  monitor_tick: number;
  action: NotifyAction;
  severity: NotifySeverity;
  distance_m: number | null;
  time_to_conflict_s: number | null;
  message_en: string;
  message_ur: string;
  acknowledged_at: string | null;
  created_at: string;
}
