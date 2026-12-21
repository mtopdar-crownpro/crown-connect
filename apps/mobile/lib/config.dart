/// Set at build time: --dart-define=CC_API_BASE_URL=https://host/crown
/// On the web it may also be a path on the same site, such as /crown.
const configuredApiBaseUrl = String.fromEnvironment(
  'CC_API_BASE_URL',
  defaultValue: 'http://localhost:8000',
);

/// The address that `/v1/...` is appended to, without a trailing slash.
Uri resolveApiBaseUrl(String configured, Uri page) {
  final trimmed = configured.trim().replaceFirst(RegExp(r'/+$'), '');
  final uri = Uri.parse(trimmed);
  if (uri.hasScheme && uri.host.isNotEmpty) return uri;
  if (!page.isScheme('http') && !page.isScheme('https')) {
    throw ArgumentError.value(
      configured,
      'CC_API_BASE_URL',
      'must be a full address such as https://host/crown outside the web build',
    );
  }
  return Uri.parse('${page.origin}$trimmed');
}
