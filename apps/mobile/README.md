# @greenwave/mobile

Expo (React Native + TypeScript) app. Two modes in one binary:

- **Driver mode** — map view, listens for notifications, one-tap acknowledge.
- **Dispatcher mode** — spawn an incident, watch the corridor unfold.

## Setup

```bash
cd apps/mobile
pnpm install
cp .env.example .env       # fill in Supabase + Maps key when ready
pnpm dev                   # opens Expo dev server
```

Press `a` to launch on an Android emulator or scan the QR code with **Expo Go** on a real device.

## Configuration

1. Fill in `EXPO_PUBLIC_SUPABASE_URL` and `EXPO_PUBLIC_SUPABASE_ANON_KEY` in `.env`.
2. For native Maps to render, paste your Google Maps SDK for Android key into `app.json` at `expo.android.config.googleMaps.apiKey`.

## Layout

```
app/
├── _layout.tsx           # root navigator
├── index.tsx             # mode picker (Driver / Dispatcher)
├── (driver)/
│   ├── _layout.tsx
│   └── index.tsx         # map + notification banner
└── (dispatcher)/
    ├── _layout.tsx
    └── index.tsx         # spawn incident + watch traces
lib/
├── supabase.ts           # singleton client
└── types.ts              # local types (replace with generated once DB is up)
```

## Building an APK

```bash
npx eas-cli build --platform android --profile preview
```

First time you'll need an Expo account (free). Output is an `.apk` you can side-load on any Android device.
