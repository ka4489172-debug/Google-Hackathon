// Shared TypeScript types for GreenWave.
//
// `supabase.gen.ts` is the auto-generated DB schema — regenerate via
// `pnpm --filter=@greenwave/db gen-types` after each migration. Until that
// runs for the first time, this re-exports nothing.

// export type * from './supabase.gen';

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
