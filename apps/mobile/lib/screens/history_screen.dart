import 'dart:async';

import 'package:fl_chart/fl_chart.dart';
import 'package:material_ui/material_ui.dart';

import '../api/client.dart';
import '../api/models.dart';
import '../format.dart';
import '../labels.dart';
import '../state/app_state.dart';
import '../widgets/common.dart';

class HistoryScreen extends StatefulWidget {
  const HistoryScreen({super.key, required this.quote, required this.market});
  final Quote quote;
  final Market market;

  @override
  State<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends State<HistoryScreen> {
  String _period = '30d';
  List<HistoryPoint>? _points;
  ApiException? _error;
  int _request = 0;
  late final ApiClient _api;

  @override
  void initState() {
    super.initState();
    _api = context.getInheritedWidgetOfExactType<AppScope>()!.notifier!.api;
    unawaited(_load());
  }

  void _setPeriod(String period) {
    if (period == _period) return;
    _period = period;
    unawaited(_load());
  }

  Future<void> _load() async {
    final request = ++_request;
    setState(() {
      _points = null;
      _error = null;
    });
    try {
      final points = await _api.rateHistory(
        marketId: widget.market.id,
        metal: widget.quote.metal,
        fineness: widget.quote.fineness,
        period: _period,
      );
      if (mounted && request == _request) setState(() => _points = points);
    } on ApiException catch (e) {
      if (mounted && request == _request) setState(() => _error = e);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final text = Theme.of(context).textTheme;
    final quote = widget.quote;
    final points = _points;
    return Scaffold(
      appBar: AppBar(title: Text(l10n.historyTitle)),
      body: SafeArea(
        child: PageBody(
          maxWidth: 840,
          children: [
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${l10n.metalName(quote.metal)} ${l10n.purity(quote)}',
                  style: text.headlineSmall,
                ),
                Text('${widget.market.name} · ${l10n.basis(quote)}', style: text.bodyMedium),
                Text(l10n.sourceLine(quote.provider), style: text.bodySmall),
              ],
            ),
            if (quote.isSample) Notice(l10n.sampleBanner),
            ChoiceRow(
              value: _period,
              onChanged: _setPeriod,
              options: [
                ('1d', l10n.period1d),
                ('7d', l10n.period7d),
                ('30d', l10n.period30d),
                ('90d', l10n.period90d),
                ('1y', l10n.period1y),
              ],
            ),
            if (_error != null)
              ErrorNotice(_error!, onRetry: _load)
            else if (points == null)
              const Loading()
            else if (points.isEmpty)
              Notice(l10n.noHistory)
            else
              ..._history(context, points),
          ],
        ),
      ),
    );
  }

  List<Widget> _history(BuildContext context, List<HistoryPoint> points) {
    final l10n = context.l10n;
    String price(HistoryPoint p) => formatMoney(p.pricePerGram, currency: widget.quote.currency);
    // Doubles only decide order and position; every price shown is the API's own string.
    double y(HistoryPoint p) => double.parse(p.pricePerGram);
    final high = points.reduce((a, b) => y(b) > y(a) ? b : a);
    final low = points.reduce((a, b) => y(b) < y(a) ? b : a);
    return [
      Text(l10n.historyUnit, style: Theme.of(context).textTheme.labelLarge),
      _Chart(points: points, market: widget.market, price: price, y: y),
      Card(
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              ValueRow(l10n.latest, price(points.last), strong: true),
              ValueRow(l10n.highest, price(high)),
              ValueRow(l10n.lowest, price(low)),
            ],
          ),
        ),
      ),
      ExpansionTile(
        title: Text(l10n.allValues),
        children: [
          SizedBox(
            height: 320,
            child: ListView.builder(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              itemCount: points.length,
              itemBuilder: (context, i) {
                final p = points[points.length - 1 - i];
                return ValueRow(
                  formatTime(p.asOf, widget.market.timezone, context.localeName),
                  price(p),
                );
              },
            ),
          ),
        ],
      ),
    ];
  }
}

class _Chart extends StatelessWidget {
  const _Chart({required this.points, required this.market, required this.price, required this.y});
  final List<HistoryPoint> points;
  final Market market;
  final String Function(HistoryPoint) price;
  final double Function(HistoryPoint) y;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final locale = context.localeName;
    final axis = theme.textTheme.bodySmall!.copyWith(color: scheme.onSurfaceVariant);
    final sameDay = points.last.asOf.difference(points.first.asOf) < const Duration(days: 2);
    String end(HistoryPoint p) => sameDay
        ? formatTime(p.asOf, market.timezone, locale)
        : formatDay(p.asOf, market.timezone, locale);

    final values = points.map(y);
    final low = values.reduce((a, b) => a < b ? a : b);
    final high = values.reduce((a, b) => a > b ? a : b);
    final step = _niceStep((high - low) / 3);
    final minY = (low / step).floorToDouble() * step;
    final maxY = (high / step).floorToDouble() * step + step;
    final decimals = step >= 1 ? 0 : 2;
    final labelWidth = MediaQuery.textScalerOf(context).scale(64);

    return Semantics(
      image: true,
      label:
          '${context.l10n.historyTitle}: ${end(points.first)} ${price(points.first)}, '
          '${end(points.last)} ${price(points.last)}',
      excludeSemantics: true,
      child: Column(
        spacing: 4,
        children: [
          SizedBox(
            height: 240,
            child: LineChart(
              duration: Duration.zero,
              LineChartData(
                minY: minY,
                maxY: maxY,
                borderData: FlBorderData(show: false),
                gridData: FlGridData(
                  drawVerticalLine: false,
                  horizontalInterval: step,
                  getDrawingHorizontalLine: (_) =>
                      FlLine(color: scheme.outlineVariant, strokeWidth: 1),
                ),
                titlesData: FlTitlesData(
                  topTitles: const AxisTitles(),
                  rightTitles: const AxisTitles(),
                  bottomTitles: const AxisTitles(),
                  leftTitles: AxisTitles(
                    sideTitles: SideTitles(
                      showTitles: true,
                      interval: step,
                      reservedSize: labelWidth,
                      getTitlesWidget: (v, meta) => SideTitleWidget(
                        meta: meta,
                        child: Text(
                          formatMoney(v.toStringAsFixed(decimals))
                              .replaceFirst(decimals == 0 ? '.00' : '', ''),
                          style: axis,
                        ),
                      ),
                    ),
                  ),
                ),
                lineTouchData: LineTouchData(
                  touchTooltipData: LineTouchTooltipData(
                    fitInsideHorizontally: true,
                    fitInsideVertically: true,
                    maxContentWidth: 220,
                    getTooltipColor: (_) => scheme.inverseSurface,
                    getTooltipItems: (spots) => [
                      for (final s in spots)
                        LineTooltipItem(
                          '${price(points[s.spotIndex])}\n'
                          '${formatTime(points[s.spotIndex].asOf, market.timezone, locale)}',
                          theme.textTheme.bodySmall!.copyWith(color: scheme.onInverseSurface),
                        ),
                    ],
                  ),
                ),
                lineBarsData: [
                  LineChartBarData(
                    spots: [
                      for (final p in points)
                        FlSpot(p.asOf.millisecondsSinceEpoch.toDouble(), y(p)),
                    ],
                    color: scheme.primary,
                    barWidth: 2,
                    isStrokeCapRound: true,
                    isStrokeJoinRound: true,
                    belowBarData: BarAreaData(
                      show: true,
                      color: scheme.primary.withValues(alpha: 0.1),
                    ),
                    dotData: FlDotData(
                      checkToShowDot: (spot, bar) => spot == bar.spots.last,
                      getDotPainter: (_, _, _, _) => FlDotCirclePainter(
                        radius: 4,
                        color: scheme.primary,
                        strokeWidth: 2,
                        strokeColor: scheme.surface,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
          Padding(
            padding: EdgeInsetsDirectional.only(start: labelWidth),
            child: Row(
              children: [
                if (points.length > 1) Expanded(child: Text(end(points.first), style: axis)),
                Expanded(
                  child: Text(end(points.last), style: axis, textAlign: TextAlign.end),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  /// The smallest of 1, 2, 5 × 10^n that is at least [raw], so gridlines land on round prices.
  static double _niceStep(double raw) {
    var magnitude = 0.01;
    while (true) {
      for (final m in const [1, 2, 5]) {
        if (magnitude * m >= raw) return magnitude * m;
      }
      magnitude *= 10;
    }
  }
}
