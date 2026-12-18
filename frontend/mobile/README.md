# MediGuide mobile app

Expo (SDK 58) React Native app for iOS and Android. It uses the shared API client, types and
English/Khmer strings in `../core`.

```bash
npm ci
EXPO_PUBLIC_API_URL=http://<your-computer-ip>:8000/api/v1 npx expo start
```

- Tokens are stored in the device keychain (`expo-secure-store`).
- After sign-in the app asks for notification permission and registers its Expo push token with
  the API. Android uses two channels: `alerts` (urgent recalls and safety warnings) and `digest`.
  Tapping a notification opens the news item.
- Push needs an EAS project: run `npx eas init`, which fills `extra.eas.projectId` in `app.json`.

Checks:

```bash
npm run lint
npm run typecheck
npm test
EXPO_OFFLINE=1 npx expo export -p android -p web   # bundles build
```

`EXPO_OFFLINE=1` skips the Expo API lookups when the network is restricted.
