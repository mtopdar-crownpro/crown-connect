import 'package:material_ui/material_ui.dart';

import '../api/client.dart';
import '../api/models.dart';
import '../format.dart';
import '../labels.dart';
import '../widgets/calculator_parts.dart';
import '../widgets/common.dart';

class _MetalLine {
  final inputs = RateInputs();
  final weight = TextEditingController();

  void dispose() {
    inputs.dispose();
    weight.dispose();
  }
}

class _StoneLine {
  bool byCarat = true;
  final amount = TextEditingController();
  final rate = TextEditingController();
  final weight = TextEditingController();

  void dispose() {
    amount.dispose();
    rate.dispose();
    weight.dispose();
  }
}

/// FR-05: indicative price from metals, stones, charges and an optional tax preset.
class JewelleryCalculator extends StatefulWidget {
  const JewelleryCalculator({
    super.key,
    required this.config,
    required this.configError,
    required this.onRetryConfig,
  });
  final CalculatorConfig? config;
  final ApiException? configError;
  final VoidCallback onRetryConfig;

  @override
  State<JewelleryCalculator> createState() => _JewelleryCalculatorState();
}

class _JewelleryCalculatorState extends State<JewelleryCalculator> with CalculatorState {
  final _gross = TextEditingController();
  final _making = TextEditingController();
  final _other = TextEditingController();
  final _discount = TextEditingController();
  final _metals = [_MetalLine()];
  final _stones = <_StoneLine>[];
  TaxPreset? _tax;

  @override
  void dispose() {
    for (final c in [_gross, _making, _other, _discount]) {
      c.dispose();
    }
    for (final m in _metals) {
      m.dispose();
    }
    for (final s in _stones) {
      s.dispose();
    }
    super.dispose();
  }

  void _change(VoidCallback edit) {
    edit();
    inputsChanged();
  }

  /// Removes a line, and frees its text controllers once its fields are off the screen.
  void _remove<T>(List<T> lines, T line, VoidCallback dispose) {
    _change(() => lines.remove(line));
    WidgetsBinding.instance.addPostFrameCallback((_) => dispose());
  }

  void _quotePicked() {
    final hadAnswer = result != null;
    inputsChanged();
    if (hadAnswer) calculate();
  }

  @override
  Future<CalcResult> submit(ApiClient api) {
    final metals = {for (final m in _metals) m.inputs.metal};
    return api.calculateJewellery({
      'category': metals.length == 1 ? metals.single : 'mixed',
      'gross_weight_g': decimalOf(_gross),
      'metal_lines': [
        for (final m in _metals)
          {
            'metal': m.inputs.metal,
            'weight_g': decimalOf(m.weight),
            'fineness': m.inputs.finenessValue,
            'rate': decimalOf(m.inputs.rate),
            'rate_unit': m.inputs.rateUnit,
            'reference_fineness': m.inputs.referenceValue,
          },
      ],
      if (_stones.isNotEmpty)
        'stone_lines': [
          for (final s in _stones)
            if (s.byCarat)
              {'carat': decimalOf(s.amount), 'rate_per_carat': decimalOf(s.rate)}
            else
              {
                'quantity': decimalOf(s.amount),
                'rate_per_piece': decimalOf(s.rate),
                'weight_g': ?decimalOf(s.weight),
              },
        ],
      'making': ?decimalOf(_making),
      'other_charges': ?decimalOf(_other),
      'discount': ?decimalOf(_discount),
      if (_tax != null)
        'tax_lines': [
          for (final t in _tax!.lines) {'name': t.name, 'rate_percent': t.ratePercent},
        ],
    });
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    return buildCalculator(
      fields: [
        NumberField(
          label: l10n.grossWeightG,
          controller: _gross,
          onChanged: inputsChanged,
          check: above0,
        ),
        for (final (i, line) in _metals.indexed) _metalCard(context, i, line),
        _addButton(l10n.addMetal, () => _metals.add(_MetalLine())),
        for (final (i, line) in _stones.indexed) _stoneCard(context, i, line),
        _addButton(l10n.addStone, () => _stones.add(_StoneLine())),
        SectionTitle(l10n.charges),
        for (final (label, controller) in [
          (l10n.makingAmount, _making),
          (l10n.otherCharges, _other),
          (l10n.discountAmount, _discount),
        ])
          NumberField(
            label: label,
            controller: controller,
            onChanged: inputsChanged,
            check: atLeast0,
            optional: true,
          ),
        if (widget.configError case final error?)
          ErrorNotice(error, onRetry: widget.onRetryConfig)
        else
          Dropdown<TaxPreset?>(
            label: l10n.tax,
            value: _tax,
            options: [
              (null, l10n.noTax),
              for (final p in widget.config?.taxPresets ?? const <TaxPreset>[])
                (p, '${_taxName(p)} (${p.version})'),
            ],
            onChanged: (p) => _change(() => _tax = p),
          ),
        if (_tax != null) Notice(l10n.taxVerify),
      ],
      resultRows: (r) => [
        ValueRow(l10n.metals, formatMoney(r['metal_value'])),
        ValueRow(l10n.stones, formatMoney(r['stone_value'])),
        ValueRow(l10n.calcMaking, formatMoney(r['making'])),
        ValueRow(l10n.other, formatMoney(r['other_charges'])),
        ValueRow(l10n.discount, '− ${formatMoney(r['discount'])}'),
        const Divider(),
        ValueRow(l10n.subtotal, formatMoney(r['subtotal'])),
        for (final t in r.taxes) ValueRow('${t.name} ${t.ratePercent}%', formatMoney(t.amount)),
        ValueRow(l10n.total, formatMoney(r['total']), strong: true),
        for (final m in _metals) RateProvenance(m.inputs),
      ],
    );
  }

  static String _taxName(TaxPreset p) =>
      p.lines.map((l) => '${l.name} ${l.ratePercent}%').join(' + ');

  Widget _addButton(String label, VoidCallback add) => Align(
    alignment: AlignmentDirectional.centerStart,
    child: OutlinedButton.icon(
      onPressed: () => _change(add),
      icon: const Icon(Icons.add),
      label: Text(label),
    ),
  );

  Widget _card(Object line, List<Widget> children) => Card(
    key: ObjectKey(line),
    child: Padding(
      padding: const EdgeInsets.all(12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        spacing: 16,
        children: children,
      ),
    ),
  );

  Widget _metalCard(BuildContext context, int i, _MetalLine line) {
    final l10n = context.l10n;
    return _card(line, [
      SectionTitle(
        l10n.metalNumber('${i + 1}'),
        onRemove: _metals.length == 1 ? null : () => _remove(_metals, line, line.dispose),
      ),
      MetalPicker(inputs: line.inputs, onChanged: inputsChanged),
      NumberField(
        label: l10n.metalWeightG,
        controller: line.weight,
        onChanged: inputsChanged,
        check: above0,
      ),
      RateFields(
        inputs: line.inputs,
        config: widget.config,
        onChanged: inputsChanged,
        onQuotePicked: _quotePicked,
      ),
    ]);
  }

  Widget _stoneCard(BuildContext context, int i, _StoneLine line) {
    final l10n = context.l10n;
    return _card(line, [
      SectionTitle(
        l10n.stoneNumber('${i + 1}'),
        onRemove: () => _remove(_stones, line, line.dispose),
      ),
      ChoiceRow(
        label: l10n.pricedBy,
        value: line.byCarat,
        options: [(true, l10n.byCarat), (false, l10n.byPiece)],
        onChanged: (v) => _change(() => line.byCarat = v),
      ),
      NumberField(
        label: line.byCarat ? l10n.carats : l10n.pieces,
        controller: line.amount,
        onChanged: inputsChanged,
        check: above0,
      ),
      NumberField(
        label: line.byCarat ? l10n.ratePerCarat : l10n.ratePerPiece,
        controller: line.rate,
        onChanged: inputsChanged,
        check: atLeast0,
      ),
      if (!line.byCarat)
        NumberField(
          label: l10n.stoneWeightG,
          controller: line.weight,
          onChanged: inputsChanged,
          check: above0,
          optional: true,
        ),
    ]);
  }
}
