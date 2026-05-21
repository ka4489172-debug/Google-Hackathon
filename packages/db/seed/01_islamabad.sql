-- Islamabad demo seed data.
-- Corridor: G-10 Markaz → Shifa International Hospital.
-- All UUIDs are stable so we can reference them in tests + fixtures.

-- ============================================================
-- Hospitals
-- ============================================================
INSERT INTO hospitals (id, name, position) VALUES
  ('00000000-0000-0000-0000-000000000001',
   'PIMS Hospital',
   ST_GeogFromText('POINT(73.0510 33.7064)')),
  ('00000000-0000-0000-0000-000000000002',
   'Shifa International Hospital',
   ST_GeogFromText('POINT(73.0683 33.6612)'))
ON CONFLICT (id) DO NOTHING;

-- ============================================================
-- Traffic lights — 7 lights along the G-10 → Shifa corridor
-- Sequenced west → east, roughly along Kashmir Hwy / Jinnah Ave.
-- ============================================================
INSERT INTO lights (id, label, position, default_cycle_s, state) VALUES
  ('11111111-1111-1111-1111-000000000001',
   'L1 — G-10 Markaz',
   ST_GeogFromText('POINT(72.9985 33.6712)'), 60, 'red'),

  ('11111111-1111-1111-1111-000000000002',
   'L2 — Kashmir Hwy / 9th Ave',
   ST_GeogFromText('POINT(73.0145 33.6730)'), 90, 'green'),

  ('11111111-1111-1111-1111-000000000003',
   'L3 — 9th Ave / Margalla Rd',
   ST_GeogFromText('POINT(73.0285 33.6700)'), 60, 'red'),

  ('11111111-1111-1111-1111-000000000004',
   'L4 — Jinnah Ave / 7th Ave',
   ST_GeogFromText('POINT(73.0420 33.6680)'), 75, 'green'),

  ('11111111-1111-1111-1111-000000000005',
   'L5 — F-7 Markaz',
   ST_GeogFromText('POINT(73.0540 33.6655)'), 60, 'red'),

  ('11111111-1111-1111-1111-000000000006',
   'L6 — Faisal Ave / Margalla',
   ST_GeogFromText('POINT(73.0610 33.6630)'), 60, 'red'),

  ('11111111-1111-1111-1111-000000000007',
   'L7 — Shifa approach',
   ST_GeogFromText('POINT(73.0670 33.6615)'), 45, 'green')
ON CONFLICT (id) DO NOTHING;

-- ============================================================
-- Drivers — 12 simulated drivers near the corridor
-- Headings approximate east-bound (~90°) along the corridor except where noted.
-- Languages mixed roughly 60/40 Urdu/English to match Islamabad demographics.
-- ============================================================
INSERT INTO drivers (id, label, position, heading_deg, speed_kph, language) VALUES
  ('22222222-2222-2222-2222-000000000001', 'D1',  ST_GeogFromText('POINT(73.0050 33.6720)'),  88, 35, 'ur'),
  ('22222222-2222-2222-2222-000000000002', 'D2',  ST_GeogFromText('POINT(73.0120 33.6735)'),  90, 30, 'ur'),
  ('22222222-2222-2222-2222-000000000003', 'D3',  ST_GeogFromText('POINT(73.0150 33.6705)'),  92, 40, 'en'),
  ('22222222-2222-2222-2222-000000000004', 'D4',  ST_GeogFromText('POINT(73.0220 33.6720)'),  85, 25, 'ur'),
  ('22222222-2222-2222-2222-000000000005', 'D5',  ST_GeogFromText('POINT(73.0290 33.6695)'), 270, 20, 'ur'),  -- crossing north–south at L3
  ('22222222-2222-2222-2222-000000000006', 'D6',  ST_GeogFromText('POINT(73.0350 33.6685)'),  90, 35, 'en'),
  ('22222222-2222-2222-2222-000000000007', 'D7',  ST_GeogFromText('POINT(73.0410 33.6678)'),  92, 30, 'ur'),
  ('22222222-2222-2222-2222-000000000008', 'D8',  ST_GeogFromText('POINT(73.0445 33.6675)'),  88, 35, 'ur'),
  ('22222222-2222-2222-2222-000000000009', 'D9',  ST_GeogFromText('POINT(73.0500 33.6660)'),  95, 30, 'en'),
  ('22222222-2222-2222-2222-000000000010', 'D10', ST_GeogFromText('POINT(73.0560 33.6650)'),  92, 40, 'ur'),
  ('22222222-2222-2222-2222-000000000011', 'D11', ST_GeogFromText('POINT(73.0620 33.6635)'),  90, 25, 'ur'),
  ('22222222-2222-2222-2222-000000000012', 'D12', ST_GeogFromText('POINT(73.0655 33.6620)'), 180, 15, 'en')   -- crossing south at L7
ON CONFLICT (id) DO NOTHING;
