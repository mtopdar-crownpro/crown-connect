# Crown Connect app

Flutter app for Android, iOS and web. It covers sign-in, rates and history (FR-01, FR-02) and the
metal, making-charge and jewellery calculators (FR-03 to FR-05), in English and Hindi. Rates and
calculators work without an account.

Built with Flutter 3.50.3 (stable).

## Run it

Start the API first (see the [main README](../../README.md)), then:

```bash
cd apps/mobile
flutter pub get
flutter run -d chrome
```

`CC_API_BASE_URL` tells the app where the API is. It is set at build time and defaults to
`http://localhost:8000`.

| Target | Command |
| --- | --- |
| Browser or iOS simulator | `flutter run` |
| Android emulator | `flutter run --dart-define=CC_API_BASE_URL=http://10.0.2.2:8000` |
| A real phone | `flutter run --dart-define=CC_API_BASE_URL=https://your-site/crown` |

## Build the web app for /crown/

```bash
flutter build web --base-href /crown/ --no-web-resources-cdn --dart-define=CC_API_BASE_URL=/crown
```

- `--base-href /crown/` makes every file load from under `/crown/`.
- `CC_API_BASE_URL=/crown` calls the API at `/crown/v1/...` on the same site. A path like this
  works on the web only; phone builds need the full address.
- `--no-web-resources-cdn` serves Flutter's engine from the site instead of Google's servers. The
  fonts are bundled too.

The files land in `build/web`. **Not deployed yet.** The current server config
(`deploy/caddy-site-block.txt`) sends everything under `/crown/` to the API, so going live needs
that block split in two, for example:

```
@crown_api path /crown/v1/* /crown/health /crown/docs /crown/openapi.json
handle @crown_api {
	uri strip_prefix /crown
	reverse_proxy 127.0.0.1:9100
}
handle_path /crown/* {
	root * /srv/crown-connect-web
	file_server
}
```

## Check it

```bash
flutter analyze
flutter test
```

The tests run the whole app against a fake API. One test also checks every call the app makes
against `contracts/openapi.json`.

## How it is put together

| Path | What it is |
| --- | --- |
| `lib/api/` | API client, models and token storage |
| `lib/state/` | Session, language and the current market's rates |
| `lib/screens/` | One file per screen |
| `lib/l10n/*.arb` | All text. To add a language, add an `.arb` file and list it in `AppState.supportedLocales` |

- **Money is never a floating-point number.** Amounts stay the exact strings the API sends, and the
  API does all the calculator arithmetic.
- **Sample data** is recognised by the provider name starting with "Sample", because the API has no
  field for it yet.
- **Stale** is decided by the API for each source. If an update fails, the last rates stay on screen
  with the time they were fetched.
