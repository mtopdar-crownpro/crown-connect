import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../format.dart';
import '../labels.dart';
import '../state/app_state.dart';
import '../state/rates_controller.dart';
import '../theme.dart';
import '../widgets/common.dart';
import 'history_screen.dart';

class RatesScreen extends StatelessWidget {
  const RatesScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final rates = AppScope.of(context).rates;
    return ListenableBuilder(
      listenable: rates,
      builder: (context, _) => RefreshIndicator(
        onRefresh: rates.refresh,
        child: PageBody(maxWidth: 1080, children: _content(context, rates)),
      ),
    );
  }

  List<Widget> _content(BuildContext context, RatesController rates) {
    final l10n = context.l10n;
    final quotes = rates.quotes;
    final error = rates.error;
    final market = rates.selected;
    return [
      if (quotes != null && quotes.any((q) => q.isSample)) Notice(l10n.sampleBanner),
      if (error != null && quotes != null && market != null)
        Notice(
          l10n.refreshFailed(formatTime(rates.fetchedAt!, market.timezone, context.localeName)),
          kind: NoticeKind.warning,
          onRetry: rates.refresh,
        ),
      if (market != null)
        Align(
          alignment: AlignmentDirectional.centerStart,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 420),
            child: Dropdown<Market>(
              label: l10n.market,
              value: market,
              options: [for (final m in rates.markets) (m, m.name)],
              onChanged: rates.select,
            ),
          ),
        ),
      if (quotes == null)
        error == null || rates.loading
            ? const Loading()
            : ErrorNotice(error, onRetry: rates.refresh)
      else if (quotes.isEmpty || market == null)
        Notice(l10n.noRates)
      else ...[
        _Board(quotes: quotes, market: market),
        Text(l10n.ratesNote, style: Theme.of(context).textTheme.bodySmall),
      ],
    ];
  }
}

/// One section per metal: side by side when there is room, stacked on a phone.
class _Board extends StatelessWidget {
  const _Board({required this.quotes, required this.market});
  final List<Quote> quotes;
  final Market market;

  @override
  Widget build(BuildContext context) {
    final metals = {for (final q in quotes) q.metal}.toList();
    final sections = [
      for (final metal in metals)
        Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 8,
          children: [
            Row(
              spacing: 8,
              children: [
                DecoratedBox(
                  decoration: BoxDecoration(color: metalColor(metal), shape: BoxShape.circle),
                  child: const SizedBox.square(dimension: 14),
                ),
                Expanded(
                  child: Semantics(
                    header: true,
                    child: Text(
                      context.l10n.metalName(metal),
                      style: Theme.of(context).textTheme.titleLarge,
                    ),
                  ),
                ),
              ],
            ),
            for (final q in quotes.where((q) => q.metal == metal))
              _QuoteCard(quote: q, market: market),
          ],
        ),
    ];
    return LayoutBuilder(
      builder: (context, box) => box.maxWidth >= 800
          ? Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              spacing: 16,
              children: [for (final s in sections) Expanded(child: s)],
            )
          : Column(crossAxisAlignment: CrossAxisAlignment.stretch, spacing: 24, children: sections),
    );
  }
}

class _QuoteCard extends StatelessWidget {
  const _QuoteCard({required this.quote, required this.market});
  final Quote quote;
  final Market market;

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final theme = Theme.of(context);
    final text = theme.textTheme;
    final quiet = text.bodySmall!.copyWith(color: theme.colorScheme.onSurfaceVariant);
    return Card(
      clipBehavior: Clip.antiAlias,
      child: Semantics(
        button: true,
        hint: l10n.viewHistory,
        child: InkWell(
          onTap: () => Navigator.of(context).push(
            MaterialPageRoute<void>(
              builder: (_) => HistoryScreen(quote: quote, market: market),
            ),
          ),
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              spacing: 4,
              children: [
                Wrap(
                  alignment: WrapAlignment.spaceBetween,
                  spacing: 12,
                  runSpacing: 6,
                  children: [
                    Text(l10n.purity(quote), style: text.titleMedium),
                    Wrap(
                      spacing: 6,
                      runSpacing: 6,
                      children: [
                        if (quote.stale)
                          Tooltip(message: l10n.staleHint, child: const RateBadge.stale()),
                        if (quote.isManual) const RateBadge.manual(),
                        if (quote.isSample) const RateBadge.sample(),
                      ],
                    ),
                  ],
                ),
                Wrap(
                  crossAxisAlignment: WrapCrossAlignment.end,
                  spacing: 8,
                  children: [
                    Text(
                      formatMoney(quote.pricePer10g, currency: quote.currency),
                      style: text.headlineMedium!.copyWith(
                        fontWeight: FontWeight.w600,
                        fontFeatures: const [FontFeature.tabularFigures()],
                      ),
                    ),
                    Padding(
                      padding: const EdgeInsets.only(bottom: 5),
                      child: Text(l10n.per10g, style: text.bodyMedium),
                    ),
                  ],
                ),
                Text(
                  l10n.perGramPrice(formatMoney(quote.pricePerGram, currency: quote.currency)),
                  style: text.bodyMedium,
                ),
                const SizedBox(height: 4),
                Text(l10n.basis(quote), style: quiet),
                Text(l10n.sourceLine(quote.provider), style: quiet),
                Text(
                  l10n.asOfLine(formatTime(quote.asOf, market.timezone, context.localeName)),
                  style: quiet,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
