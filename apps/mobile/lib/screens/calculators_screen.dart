import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../api/client.dart';
import '../api/models.dart';
import '../labels.dart';
import '../state/app_state.dart';
import 'jewellery_calculator.dart';
import 'making_calculator.dart';
import 'metal_calculator.dart';

class CalculatorsScreen extends StatefulWidget {
  const CalculatorsScreen({super.key});

  @override
  State<CalculatorsScreen> createState() => _CalculatorsScreenState();
}

class _CalculatorsScreenState extends State<CalculatorsScreen> with SingleTickerProviderStateMixin {
  late final _tabs = TabController(length: 3, vsync: this);
  CalculatorConfig? _config;
  ApiException? _configError;

  @override
  void initState() {
    super.initState();
    unawaited(_loadConfig());
  }

  @override
  void dispose() {
    _tabs.dispose();
    super.dispose();
  }

  Future<void> _loadConfig() async {
    final api = context.getInheritedWidgetOfExactType<AppScope>()!.notifier!.api;
    try {
      final config = await api.calculatorConfig();
      if (mounted) {
        setState(() {
          _config = config;
          _configError = null;
        });
      }
    } on ApiException catch (e) {
      if (mounted) setState(() => _configError = e);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    return Column(
      children: [
        TabBar(
          controller: _tabs,
          isScrollable: true,
          tabAlignment: TabAlignment.center,
          tabs: [
            for (final label in [l10n.calcMetal, l10n.calcMaking, l10n.calcJewellery])
              Tab(text: label),
          ],
        ),
        Expanded(
          child: ListenableBuilder(
            listenable: _tabs,
            builder: (context, _) => IndexedStack(
              index: _tabs.index,
              children: [
                MetalCalculator(config: _config),
                const MakingCalculator(),
                JewelleryCalculator(
                  config: _config,
                  configError: _configError,
                  onRetryConfig: _loadConfig,
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}
