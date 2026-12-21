import 'package:material_ui/material_ui.dart';

import '../api/client.dart';
import '../api/models.dart';
import '../format.dart';
import '../labels.dart';
import '../widgets/calculator_parts.dart';
import '../widgets/common.dart';

/// FR-04: making charge by percentage, per gram or fixed, with wastage stated separately.
class MakingCalculator extends StatefulWidget {
  const MakingCalculator({super.key});

  @override
  State<MakingCalculator> createState() => _MakingCalculatorState();
}

class _MakingCalculatorState extends State<MakingCalculator> with CalculatorState {
  final _metalValue = TextEditingController();
  final _percentage = TextEditingController();
  final _perGram = TextEditingController();
  final _fixed = TextEditingController();
  final _net = TextEditingController();
  final _gross = TextEditingController();
  final _wastage = TextEditingController();
  final _ratePerGram = TextEditingController();
  final _discount = TextEditingController();
  String _method = 'percentage';
  String _weightBasis = 'net';
  String _wastageBasis = 'value';

  // Only the inputs that the chosen method needs are shown, checked and sent.
  bool get _hasWastage => _wastage.text.trim().isNotEmpty;
  bool get _wastageByWeight => _hasWastage && _wastageBasis == 'weight';
  bool get _needsMetalValue => _method == 'percentage' || (_hasWastage && _wastageBasis == 'value');
  bool get _needsNet => (_method == 'per_gram' && _weightBasis == 'net') || _wastageByWeight;
  bool get _needsGross => _method == 'per_gram' && _weightBasis == 'gross';

  @override
  void dispose() {
    for (final c in [
      _metalValue,
      _percentage,
      _perGram,
      _fixed,
      _net,
      _gross,
      _wastage,
      _ratePerGram,
      _discount,
    ]) {
      c.dispose();
    }
    super.dispose();
  }

  @override
  Future<CalcResult> submit(ApiClient api) => api.calculateMaking({
    'method': _method,
    if (_method == 'percentage') 'percentage': decimalOf(_percentage),
    if (_method == 'per_gram') ...{
      'per_gram_fee': decimalOf(_perGram),
      'weight_basis': _weightBasis,
    },
    if (_method == 'fixed') 'fixed_amount': decimalOf(_fixed),
    if (_needsMetalValue) 'metal_value': decimalOf(_metalValue),
    if (_needsNet) 'net_weight_g': decimalOf(_net),
    if (_needsGross) 'gross_weight_g': decimalOf(_gross),
    if (_hasWastage) ...{'wastage_percent': decimalOf(_wastage), 'wastage_basis': _wastageBasis},
    if (_wastageByWeight) 'rate_per_gram': decimalOf(_ratePerGram),
    'discount': ?decimalOf(_discount),
  });

  NumberField _number(
    String label,
    TextEditingController controller,
    Check check, {
    bool optional = false,
  }) => NumberField(
    key: ValueKey(label),
    label: label,
    controller: controller,
    check: check,
    optional: optional,
    onChanged: inputsChanged,
  );

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    return buildCalculator(
      fields: [
        ChoiceRow(
          label: l10n.makingMethod,
          value: _method,
          options: [
            ('percentage', l10n.methodPercentage),
            ('per_gram', l10n.methodPerGram),
            ('fixed', l10n.methodFixed),
          ],
          onChanged: (v) {
            _method = v;
            inputsChanged();
          },
        ),
        if (_method == 'percentage') _number(l10n.percentage, _percentage, percent),
        if (_method == 'per_gram') ...[
          _number(l10n.perGramFee, _perGram, atLeast0),
          ChoiceRow(
            label: l10n.weightBasis,
            value: _weightBasis,
            options: [('net', l10n.basisNet), ('gross', l10n.basisGross)],
            onChanged: (v) {
              _weightBasis = v;
              inputsChanged();
            },
          ),
        ],
        if (_method == 'fixed') _number(l10n.fixedAmount, _fixed, atLeast0),
        _number(l10n.wastagePercent, _wastage, percent, optional: true),
        if (_hasWastage)
          ChoiceRow(
            label: l10n.wastageBasis,
            value: _wastageBasis,
            options: [('value', l10n.basisValue), ('weight', l10n.basisWeight)],
            onChanged: (v) {
              _wastageBasis = v;
              inputsChanged();
            },
          ),
        if (_needsMetalValue) _number(l10n.metalValueInput, _metalValue, above0),
        if (_needsNet) _number(l10n.netWeightG, _net, above0),
        if (_needsGross) _number(l10n.grossWeightG, _gross, above0),
        if (_wastageByWeight) _number(l10n.metalRatePerGram, _ratePerGram, above0),
        _number(l10n.discountOnMaking, _discount, atLeast0, optional: true),
      ],
      resultRows: (r) => [
        ValueRow(l10n.calcMaking, formatMoney(r['making_charge'])),
        ValueRow(l10n.wastage, formatMoney(r['wastage_charge'])),
        ValueRow(l10n.discount, '− ${formatMoney(r['discount'])}'),
        ValueRow(l10n.total, formatMoney(r['total']), strong: true),
      ],
    );
  }
}
