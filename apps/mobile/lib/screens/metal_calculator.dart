import 'package:material_ui/material_ui.dart';

import '../api/client.dart';
import '../api/models.dart';
import '../format.dart';
import '../labels.dart';
import '../widgets/calculator_parts.dart';
import '../widgets/common.dart';

/// FR-03: value of a weight of metal at a given purity.
class MetalCalculator extends StatefulWidget {
  const MetalCalculator({super.key, required this.config});
  final CalculatorConfig? config;

  @override
  State<MetalCalculator> createState() => _MetalCalculatorState();
}

class _MetalCalculatorState extends State<MetalCalculator> with CalculatorState {
  final _inputs = RateInputs();
  final _weight = TextEditingController();
  String _weightUnit = 'g';

  @override
  void dispose() {
    _inputs.dispose();
    _weight.dispose();
    super.dispose();
  }

  @override
  Future<CalcResult> submit(ApiClient api) => api.calculateMetal({
    'metal': _inputs.metal,
    'weight': decimalOf(_weight),
    'weight_unit': _weightUnit,
    'rate': decimalOf(_inputs.rate),
    'rate_unit': _inputs.rateUnit,
    'reference_fineness': _inputs.referenceValue,
    'target_fineness': _inputs.finenessValue,
    'rate_source': _inputs.quote == null ? 'manual' : 'feed',
    'quote_id': ?_inputs.quote?.id,
  });

  void _quotePicked() {
    final hadAnswer = result != null;
    inputsChanged();
    if (hadAnswer) calculate();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    return buildCalculator(
      fields: [
        MetalPicker(inputs: _inputs, onChanged: inputsChanged),
        FieldWithUnit(
          field: NumberField(
            label: l10n.weight,
            controller: _weight,
            onChanged: inputsChanged,
            check: above0,
          ),
          unit: UnitPicker(
            label: l10n.unit,
            value: _weightUnit,
            onChanged: (u) {
              _weightUnit = u;
              inputsChanged();
            },
          ),
        ),
        RateFields(
          inputs: _inputs,
          config: widget.config,
          onChanged: inputsChanged,
          onQuotePicked: _quotePicked,
        ),
      ],
      resultRows: (r) => [
        ValueRow(l10n.calcMetal, formatMoney(r['metal_value']), strong: true),
        ValueRow(l10n.ratePerGramUsed, formatMoney(r['rate_per_gram_target'])),
        ValueRow(l10n.netWeight, l10n.grams(r['net_weight_g'])),
        ValueRow(l10n.fineWeight, l10n.grams(r['fine_weight_g'])),
        RateProvenance(_inputs),
      ],
    );
  }
}
