import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api/client.dart';
import 'api/token_store.dart';
import 'app.dart';
import 'config.dart';
import 'state/app_state.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final api = ApiClient(
    baseUrl: resolveApiBaseUrl(configuredApiBaseUrl, Uri.base),
    tokens: SecureTokenStore(),
  );
  runApp(
    CrownApp(
      state: AppState(api: api, prefs: await SharedPreferences.getInstance()),
    ),
  );
}
