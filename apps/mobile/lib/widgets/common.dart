import 'package:material_ui/material_ui.dart';

import '../api/client.dart';
import '../labels.dart';

/// Scrolls and keeps content to a readable width on large screens.
class PageBody extends StatelessWidget {
  const PageBody({super.key, required this.children, this.maxWidth = 640});
  final List<Widget> children;
  final double maxWidth;

  @override
  Widget build(BuildContext context) => SingleChildScrollView(
    physics: const AlwaysScrollableScrollPhysics(),
    padding: const EdgeInsets.all(16),
    child: Center(
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: maxWidth),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 16,
          children: children,
        ),
      ),
    ),
  );
}

enum NoticeKind { info, warning, error }

class Notice extends StatelessWidget {
  const Notice(this.text, {super.key, this.kind = NoticeKind.info, this.onRetry});
  final String text;
  final NoticeKind kind;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final (background, foreground, icon) = switch (kind) {
      NoticeKind.info => (scheme.tertiaryContainer, scheme.onTertiaryContainer, Icons.info_outline),
      NoticeKind.warning => (
        StaleColors.of(context).$1,
        StaleColors.of(context).$2,
        Icons.schedule,
      ),
      NoticeKind.error => (scheme.errorContainer, scheme.onErrorContainer, Icons.error_outline),
    };
    return Semantics(
      liveRegion: kind != NoticeKind.info,
      container: true,
      child: DecoratedBox(
        decoration: BoxDecoration(color: background, borderRadius: BorderRadius.circular(12)),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            spacing: 12,
            children: [
              Icon(icon, color: foreground, size: 20),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(text, style: TextStyle(color: foreground)),
                    if (onRetry != null)
                      TextButton(
                        style: TextButton.styleFrom(
                          foregroundColor: foreground,
                          padding: EdgeInsets.zero,
                        ),
                        onPressed: onRetry,
                        child: Text(context.l10n.retry),
                      ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class ErrorNotice extends StatelessWidget {
  const ErrorNotice(this.error, {super.key, this.onRetry});
  final ApiException error;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) =>
      Notice(context.l10n.describeError(error), kind: NoticeKind.error, onRetry: onRetry);
}

class Loading extends StatelessWidget {
  const Loading({super.key});

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.all(32),
    child: Center(child: CircularProgressIndicator(semanticsLabel: context.l10n.loading)),
  );
}

/// Amber background and text for "stale", in light and dark.
abstract final class StaleColors {
  static (Color, Color) of(BuildContext context) => Theme.of(context).brightness == Brightness.light
      ? (const Color(0xFFFFE3A8), const Color(0xFF4A3200))
      : (const Color(0xFF5C4300), const Color(0xFFFFE3A8));
}

class RateBadge extends StatelessWidget {
  const RateBadge._(this.kind, {super.key});
  const RateBadge.sample({Key? key}) : this._('sample', key: key);
  const RateBadge.manual({Key? key}) : this._('manual', key: key);
  const RateBadge.stale({Key? key}) : this._('stale', key: key);
  final String kind;

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final scheme = Theme.of(context).colorScheme;
    final (background, foreground, icon, label) = switch (kind) {
      'sample' => (
        scheme.tertiaryContainer,
        scheme.onTertiaryContainer,
        Icons.science_outlined,
        l10n.sampleBadge,
      ),
      'manual' => (
        scheme.surfaceContainerHighest,
        scheme.onSurface,
        Icons.edit_outlined,
        l10n.manualBadge,
      ),
      _ => (
        StaleColors.of(context).$1,
        StaleColors.of(context).$2,
        Icons.schedule,
        l10n.staleBadge,
      ),
    };
    return DecoratedBox(
      decoration: BoxDecoration(color: background, borderRadius: BorderRadius.circular(6)),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          spacing: 4,
          children: [
            Icon(icon, size: 14, color: foreground),
            Flexible(
              child: Text(
                label,
                style: Theme.of(context).textTheme.labelMedium!.copyWith(color: foreground),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// A labelled value that wraps onto two lines when it does not fit on one.
class ValueRow extends StatelessWidget {
  const ValueRow(this.label, this.value, {super.key, this.strong = false});
  final String label, value;
  final bool strong;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return MergeSemantics(
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: Wrap(
          alignment: WrapAlignment.spaceBetween,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: 16,
          children: [
            Text(label, style: strong ? text.titleMedium : text.bodyMedium),
            Text(
              value,
              style: (strong ? text.headlineSmall : text.bodyLarge)!.copyWith(
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// One choice out of a few, as chips that wrap when text is large.
class ChoiceRow<T> extends StatelessWidget {
  const ChoiceRow({
    super.key,
    required this.value,
    required this.options,
    required this.onChanged,
    this.label,
  });
  final String? label;
  final T value;
  final List<(T, String)> options;
  final ValueChanged<T> onChanged;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    spacing: 4,
    children: [
      if (label != null) Text(label!, style: Theme.of(context).textTheme.labelLarge),
      Wrap(
        spacing: 8,
        runSpacing: 8,
        children: [
          for (final (option, text) in options)
            ChoiceChip(
              label: Text(text),
              selected: option == value,
              onSelected: (_) => onChanged(option),
            ),
        ],
      ),
    ],
  );
}

class Dropdown<T> extends StatelessWidget {
  const Dropdown({
    super.key,
    required this.label,
    required this.value,
    required this.options,
    required this.onChanged,
  });
  final String label;
  final T? value;
  final List<(T, String)> options;
  final ValueChanged<T> onChanged;

  @override
  Widget build(BuildContext context) => MergeSemantics(
    child: InputDecorator(
      decoration: InputDecoration(
        labelText: label,
        // The button inside is 48 high, so the whole field is a comfortable tap target.
        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
      ),
      child: DropdownButtonHideUnderline(
        child: DropdownButton<T>(
          value: value,
          isExpanded: true,
          itemHeight: null,
          onChanged: (v) {
            if (v is T) onChanged(v);
          },
          items: [
            for (final (option, text) in options)
              DropdownMenuItem(
                value: option,
                child: ConstrainedBox(
                  constraints: const BoxConstraints(minHeight: 48),
                  child: Align(alignment: AlignmentDirectional.centerStart, child: Text(text)),
                ),
              ),
          ],
          selectedItemBuilder: (_) => [
            for (final (_, text) in options)
              Align(
                alignment: AlignmentDirectional.centerStart,
                child: Text(text, maxLines: 1, overflow: TextOverflow.ellipsis),
              ),
          ],
        ),
      ),
    ),
  );
}
