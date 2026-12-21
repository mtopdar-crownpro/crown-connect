import 'package:material_ui/material_ui.dart';

import '../api/client.dart';
import '../api/models.dart';
import '../format.dart';
import '../l10n/app_localizations.dart';
import '../labels.dart';
import '../state/app_state.dart';
import 'common.dart';

/// Validation, submission and result handling shared by the three calculators.
///
/// All arithmetic happens in the API, so the app and the API always agree (FR-03).
mixin CalculatorState<T extends StatefulWidget> on State<T> {
  final formKey = GlobalKey<FormState>();
  final _resultKey = GlobalKey();
  CalcResult? result;
  ApiException? _error;
  bool _busy = false;
  int _run = 0;

  Future<CalcResult> submit(ApiClient api);

  /// Call when any input changes: an answer must never sit beside inputs it was not made from.
  void inputsChanged() => setState(() {
    _run++;
    _busy = false;
    result = null;
    _error = null;
  });

  Future<void> calculate() async {
    if (_busy) return;
    final invalid = formKey.currentState!.validateGranularly();
    if (invalid.isNotEmpty) {
      await _reveal(invalid.first.context);
      return;
    }
    final run = ++_run;
    setState(() {
      _busy = true;
      result = null;
      _error = null;
    });
    try {
      final answer = await submit(AppScope.of(context).api);
      if (!mounted || run != _run) return;
      result = answer;
    } on ApiException catch (e) {
      if (!mounted || run != _run) return;
      _error = e;
    }
    setState(() => _busy = false);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final target = _resultKey.currentContext;
      if (target != null) _reveal(target);
    });
  }

  Future<void> _reveal(BuildContext target) =>
      Scrollable.ensureVisible(target, alignment: 0.1, duration: const Duration(milliseconds: 250));

  Widget buildCalculator({
    required List<Widget> fields,
    required List<Widget> Function(CalcResult) resultRows,
  }) => PageBody(
    children: [
      Form(
        key: formKey,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 16,
          children: fields,
        ),
      ),
      FilledButton(onPressed: _busy ? null : calculate, child: Text(context.l10n.calculate)),
      if (_busy) const Loading(),
      if (_error != null) ErrorNotice(_error!, key: _resultKey),
      if (result case final r?) _ResultCard(key: _resultKey, result: r, rows: resultRows(r)),
    ],
  );
}

class _ResultCard extends StatelessWidget {
  const _ResultCard({super.key, required this.result, required this.rows});
  final CalcResult result;
  final List<Widget> rows;

  @override
  Widget build(BuildContext context) => Card(
    clipBehavior: Clip.antiAlias,
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(
          liveRegion: true,
          container: true,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: rows),
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 12),
          child: Text(context.l10n.estimateOnly, style: Theme.of(context).textTheme.bodySmall),
        ),
        // The steps come from the API in English only.
        ExpansionTile(
          title: Text(context.l10n.howCalculated),
          childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
          expandedCrossAxisAlignment: CrossAxisAlignment.start,
          children: [
            for (final step in result.steps)
              Localizations.override(
                context: context,
                locale: const Locale('en'),
                child: Text(step),
              ),
          ],
        ),
      ],
    ),
  );
}

typedef Check = String? Function(AppLocalizations l10n, String? decimal);

/// Checks for [NumberField]. The value is already parsed; null means it was not a number.
String? above0(AppLocalizations l10n, String? v) =>
    v == null || isZeroDecimal(v) ? l10n.enterPositive : null;
String? atLeast0(AppLocalizations l10n, String? v) => v == null ? l10n.enterNumber : null;
String? percent(AppLocalizations l10n, String? v) =>
    v == null || double.parse(v) > 100 ? l10n.enterPercent : null;
String? finenessCheck(AppLocalizations l10n, String? v) {
  final n = v == null ? null : int.tryParse(v);
  return n == null || n < 1 || n > 1000 ? l10n.enterFineness : null;
}

class NumberField extends StatelessWidget {
  const NumberField({
    super.key,
    required this.label,
    required this.controller,
    required this.onChanged,
    required this.check,
    this.optional = false,
    this.helper,
    this.suffix,
  });
  final String label;
  final TextEditingController controller;
  final VoidCallback onChanged;
  final Check check;
  final bool optional;
  final String? helper;
  final Widget? suffix;

  @override
  Widget build(BuildContext context) => TextFormField(
    controller: controller,
    decoration: InputDecoration(
      labelText: label,
      helperText: helper,
      suffixIcon: suffix,
      errorMaxLines: 3,
    ),
    keyboardType: const TextInputType.numberWithOptions(decimal: true),
    textInputAction: TextInputAction.next,
    onChanged: (_) => onChanged(),
    validator: (text) =>
        optional && text!.trim().isEmpty ? null : check(context.l10n, parseDecimal(text!)),
  );
}

/// The decimal in a validated field, or null when an optional field was left empty.
String? decimalOf(TextEditingController c) => parseDecimal(c.text);

/// The inputs that describe one metal and its rate.
class RateInputs {
  String metal = 'gold';
  final rate = TextEditingController();
  final reference = TextEditingController();
  final fineness = TextEditingController(text: _usualFineness['gold']);
  String rateUnit = 'g';

  /// Set while the rate is an untouched market quote; null means manual.
  Quote? quote;
  Market? market;

  static const _usualFineness = {'gold': '916', 'silver': '999', 'platinum': '950'};

  void setMetal(String value) {
    metal = value;
    quote = null;
    rate.clear();
    reference.clear();
    fineness.text = _usualFineness[value] ?? '';
  }

  void useQuote(Quote q, Market from) {
    quote = q;
    market = from;
    // The provider's own figure and unit, so nothing is rounded on the way.
    rate.text = trimDecimal(q.rawPrice);
    rateUnit = q.rawUnit;
    reference.text = '${q.fineness}';
  }

  int get referenceValue => int.parse(decimalOf(reference)!);
  int get finenessValue => int.parse(decimalOf(fineness)!);

  void dispose() {
    rate.dispose();
    reference.dispose();
    fineness.dispose();
  }
}

const _units = ['g', '10g', 'kg', 'troy_oz'];

class MetalPicker extends StatelessWidget {
  const MetalPicker({super.key, required this.inputs, required this.onChanged});
  final RateInputs inputs;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) => Dropdown<String>(
    label: context.l10n.metal,
    value: inputs.metal,
    options: [
      for (final m in const ['gold', 'silver', 'platinum']) (m, context.l10n.metalName(m)),
    ],
    onChanged: (m) {
      if (m == inputs.metal) return;
      inputs.setMetal(m);
      onChanged();
    },
  );
}

class UnitPicker extends StatelessWidget {
  const UnitPicker({super.key, required this.label, required this.value, required this.onChanged});
  final String label, value;
  final ValueChanged<String> onChanged;

  @override
  Widget build(BuildContext context) => Dropdown<String>(
    label: label,
    value: value,
    options: [for (final u in _units) (u, context.l10n.unitName(u))],
    onChanged: onChanged,
  );
}

/// A number with its unit beside it, or below it when text is large.
class FieldWithUnit extends StatelessWidget {
  const FieldWithUnit({super.key, required this.field, required this.unit});
  final Widget field, unit;

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, box) => MediaQuery.textScalerOf(context).scale(280) > box.maxWidth
        ? Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            spacing: 16,
            children: [field, unit],
          )
        : Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            spacing: 12,
            children: [
              Expanded(flex: 3, child: field),
              Expanded(flex: 2, child: unit),
            ],
          ),
  );
}

/// Rate source, rate, its unit and purity, and the purity of the item.
class RateFields extends StatelessWidget {
  const RateFields({
    super.key,
    required this.inputs,
    required this.config,
    required this.onChanged,
    required this.onQuotePicked,
  });
  final RateInputs inputs;
  final CalculatorConfig? config;
  final VoidCallback onChanged;
  final VoidCallback onQuotePicked;

  void _editedByHand() {
    inputs.quote = null;
    onChanged();
  }

  @override
  Widget build(BuildContext context) {
    final rates = AppScope.of(context).rates;
    return ListenableBuilder(
      listenable: rates,
      builder: (context, _) {
        final l10n = context.l10n;
        final picked = inputs.quote;
        // Calculations are in rupees before tax, so only quotes on that basis fit.
        final usable = [
          for (final q in rates.quotes ?? const <Quote>[])
            if (q.metal == inputs.metal && !q.taxInclusive && q.currency == 'INR') q,
        ];
        final current = usable.where((q) => q.id == picked?.id).firstOrNull;
        final replaced =
            picked != null &&
            current == null &&
            rates.quotes != null &&
            rates.selected?.id == inputs.market?.id;
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 16,
          children: [
            Dropdown<String>(
              label: l10n.rateSource,
              value: picked?.id ?? '',
              options: [
                ('', l10n.manualRate),
                for (final q in [...usable, if (picked != null && current == null) picked])
                  (q.id, _describe(l10n, q)),
              ],
              onChanged: (id) {
                if (id == (picked?.id ?? '')) return;
                final q = usable.where((q) => q.id == id).firstOrNull;
                if (q == null) {
                  _editedByHand();
                } else {
                  inputs.useQuote(q, rates.selected!);
                  onQuotePicked();
                }
              },
            ),
            if (replaced || (current ?? picked)?.stale == true)
              Notice(l10n.rateOutdated, kind: NoticeKind.warning),
            FieldWithUnit(
              field: NumberField(
                label: l10n.rate,
                controller: inputs.rate,
                onChanged: _editedByHand,
                check: above0,
              ),
              unit: UnitPicker(
                label: l10n.rateUnit,
                value: inputs.rateUnit,
                onChanged: (u) {
                  inputs.rateUnit = u;
                  _editedByHand();
                },
              ),
            ),
            _FinenessField(
              label: l10n.rateFineness,
              controller: inputs.reference,
              common: config?.commonFineness[inputs.metal],
              onChanged: _editedByHand,
            ),
            _FinenessField(
              label: l10n.itemFineness,
              controller: inputs.fineness,
              common: config?.commonFineness[inputs.metal],
              onChanged: onChanged,
            ),
          ],
        );
      },
    );
  }

  static String _describe(AppLocalizations l10n, Quote q) => [
    l10n.purity(q),
    '${formatMoney(q.pricePer10g)} ${l10n.per10g}',
    if (q.rateType != 'indicative') l10n.rateTypeName(q.rateType),
  ].join(', ');
}

class _FinenessField extends StatelessWidget {
  const _FinenessField({
    required this.label,
    required this.controller,
    required this.common,
    required this.onChanged,
  });
  final String label;
  final TextEditingController controller;
  final List<int>? common;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) => NumberField(
    label: label,
    controller: controller,
    helper: context.l10n.finenessHint,
    check: finenessCheck,
    onChanged: onChanged,
    suffix: common == null
        ? null
        : PopupMenuButton<int>(
            tooltip: context.l10n.commonPurities,
            icon: const Icon(Icons.arrow_drop_down),
            onSelected: (v) {
              controller.text = '$v';
              onChanged();
            },
            itemBuilder: (_) => [
              for (final f in common!) PopupMenuItem(value: f, child: Text('$f')),
            ],
          ),
  );
}

/// Says where the rate in a result came from.
class RateProvenance extends StatelessWidget {
  const RateProvenance(this.inputs, {super.key});
  final RateInputs inputs;

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final q = inputs.quote;
    final market = inputs.market;
    final style = Theme.of(context).textTheme.bodySmall;
    if (q == null || market == null) return Text(l10n.usedManualRate, style: style);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      spacing: 4,
      children: [
        Text(
          l10n.usedMarketRate(
            q.provider,
            market.name,
            formatTime(q.asOf, market.timezone, context.localeName),
          ),
          style: style,
        ),
        Wrap(
          spacing: 6,
          runSpacing: 6,
          children: [
            if (q.stale) const RateBadge.stale(),
            if (q.isManual) const RateBadge.manual(),
            if (q.isSample) const RateBadge.sample(),
          ],
        ),
      ],
    );
  }
}

class SectionTitle extends StatelessWidget {
  const SectionTitle(this.text, {super.key, this.onRemove});
  final String text;
  final VoidCallback? onRemove;

  @override
  Widget build(BuildContext context) => Row(
    children: [
      Expanded(
        child: Semantics(
          header: true,
          child: Text(text, style: Theme.of(context).textTheme.titleMedium),
        ),
      ),
      if (onRemove != null)
        IconButton(
          tooltip: context.l10n.remove,
          onPressed: onRemove,
          icon: const Icon(Icons.delete_outline),
        ),
    ],
  );
}
