import 'dart:async';

/// Keeps Flutter's solid-block test font: the contrast check samples pixels and misreads the
/// thin, antialiased strokes of a real font as faint text.
Future<void> testExecutable(FutureOr<void> Function() testMain) async => testMain();
