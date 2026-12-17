# Savemom Employee App (Flutter)

Employee mobile app: login, dashboard, attendance check-in/out + history,
leave (balances/apply/cancel/track), permission requests, wellness dashboard
(progress rings for steps/sleep/water/workout, meals + reminder windows,
challenges, leaderboard, history, auto vs manual data source), Silver/Gold/
Diamond awards with progress + share card data, profile, notifications, logout.
All data comes from the FastAPI backend — goals and award rules configured in
the web portal appear in the app with no app update.

## Build the APK

> **Status in this handover: APK NOT built.** The build machine for this
> submission had no Flutter/Android SDK installed (`which flutter` → not
> found), so only complete, API-mirroring source is delivered. The steps below
> produce the installable APK on any machine with Flutter 3.22+.

```bash
cd mobile
flutter create . --project-name savemom_employee_app   # regenerates android/ ios/ scaffolding
flutter pub get
# Point the app at your deployed API (emulator default: http://10.0.2.2:8000):
flutter build apk --release --dart-define=API_URL=https://your-api.example.com
# Output: build/app/outputs/flutter-apk/app-release.apk
flutter install   # or copy the APK to a physical Android device and install
```

For a quick debug APK: `flutter build apk --debug --dart-define=API_URL=...`

## Wearable / health data

`pubspec.yaml` includes the `health` package (Health Connect on Android,
HealthKit on iOS). Rows synced from a wearable/health app must be posted to
`POST /wellness/logs` with `"source": "auto"`; manual entries use
`"source": "manual"`. The backend, web portal and this app all label the
source. Platform permission setup (Health Connect permissions in
AndroidManifest, HealthKit capability in Xcode) still needs to be done during
the first device build — it is **not** verified in this handover.

## Test account

`employee@acme.example` / `Employee@123` (seeded by the backend).
