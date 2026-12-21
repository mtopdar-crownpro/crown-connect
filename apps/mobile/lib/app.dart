import 'dart:async';

import 'package:material_ui/material_ui.dart';

import 'l10n/app_localizations.dart';
import 'labels.dart';
import 'screens/account_screen.dart';
import 'screens/calculators_screen.dart';
import 'screens/rates_screen.dart';
import 'state/app_state.dart';
import 'theme.dart';

class CrownApp extends StatefulWidget {
  const CrownApp({super.key, required this.state});
  final AppState state;

  @override
  State<CrownApp> createState() => _CrownAppState();
}

class _CrownAppState extends State<CrownApp> {
  @override
  void initState() {
    super.initState();
    unawaited(widget.state.restoreSession());
    unawaited(widget.state.rates.refresh());
  }

  @override
  Widget build(BuildContext context) => AppScope(
    state: widget.state,
    child: Builder(
      builder: (context) => MaterialApp(
        onGenerateTitle: (context) => context.l10n.appTitle,
        debugShowCheckedModeBanner: false,
        theme: buildTheme(Brightness.light),
        darkTheme: buildTheme(Brightness.dark),
        locale: AppScope.of(context).locale,
        supportedLocales: AppState.supportedLocales,
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        home: const _Shell(),
      ),
    ),
  );
}

class _Shell extends StatefulWidget {
  const _Shell();

  @override
  State<_Shell> createState() => _ShellState();
}

class _ShellState extends State<_Shell> {
  static const _refreshEvery = Duration(minutes: 1);
  int _tab = 0;
  late final Timer _timer;
  late final AppLifecycleListener _lifecycle;

  void _refreshRates() =>
      unawaited(context.getInheritedWidgetOfExactType<AppScope>()!.notifier!.rates.refresh());

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(_refreshEvery, (_) => _refreshRates());
    _lifecycle = AppLifecycleListener(onResume: _refreshRates);
  }

  @override
  void dispose() {
    _timer.cancel();
    _lifecycle.dispose();
    super.dispose();
  }

  void _select(int tab) => setState(() => _tab = tab);

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final wide = MediaQuery.sizeOf(context).width >= 840;
    final destinations = [
      (Icons.show_chart, l10n.navRates),
      (Icons.calculate_outlined, l10n.navCalculators),
      (Icons.person_outline, l10n.navAccount),
    ];
    final body = IndexedStack(
      index: _tab,
      children: const [RatesScreen(), CalculatorsScreen(), AccountScreen()],
    );
    return Scaffold(
      appBar: AppBar(
        title: Text(l10n.appTitle),
        actions: [
          if (_tab == 0)
            IconButton(
              tooltip: l10n.refresh,
              onPressed: _refreshRates,
              icon: const Icon(Icons.refresh),
            ),
          const _LanguageMenu(),
        ],
      ),
      body: SafeArea(
        child: wide
            ? Row(
                children: [
                  NavigationRail(
                    selectedIndex: _tab,
                    onDestinationSelected: _select,
                    labelType: NavigationRailLabelType.all,
                    destinations: [
                      for (final (icon, label) in destinations)
                        NavigationRailDestination(icon: Icon(icon), label: Text(label)),
                    ],
                  ),
                  const VerticalDivider(width: 1),
                  Expanded(child: body),
                ],
              )
            : body,
      ),
      bottomNavigationBar: wide
          ? null
          : NavigationBar(
              selectedIndex: _tab,
              onDestinationSelected: _select,
              destinations: [
                for (final (icon, label) in destinations)
                  NavigationDestination(icon: Icon(icon), label: label),
              ],
            ),
    );
  }
}

class _LanguageMenu extends StatelessWidget {
  const _LanguageMenu();

  @override
  Widget build(BuildContext context) => PopupMenuButton<Locale>(
    tooltip: context.l10n.language,
    icon: const Icon(Icons.translate),
    onSelected: (locale) => unawaited(AppScope.of(context).setLocale(locale)),
    itemBuilder: (context) => [
      for (final locale in AppState.supportedLocales)
        CheckedPopupMenuItem(
          value: locale,
          checked: locale.languageCode == context.localeName,
          child: Text(lookupAppLocalizations(locale).languageName),
        ),
    ],
  );
}
