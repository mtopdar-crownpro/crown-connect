import 'package:intl/intl.dart';

/// Money stays a decimal string from the API to the screen, never a double.
String formatMoney(String value, {String currency = 'INR'}) {
  final parts = value.split('.');
  var fraction = parts.length > 1 ? parts[1] : '';
  while (fraction.length > 2 && fraction.endsWith('0')) {
    fraction = fraction.substring(0, fraction.length - 1);
  }
  fraction = fraction.padRight(2, '0');
  final inr = currency == 'INR';
  // Indian grouping: the last three digits, then pairs.
  final commas = inr ? RegExp(r'(?<=\d)(?=(\d\d)*\d{3}$)') : RegExp(r'(?<=\d)(?=(\d{3})+$)');
  final whole = parts[0].replaceAll(commas, ',');
  return '${inr ? '₹' : '$currency '}$whole.$fraction';
}

/// Drops surplus trailing zeros: "74531.540000" to "74531.54".
String trimDecimal(String value) =>
    value.contains('.') ? value.replaceFirst(RegExp(r'\.?0+$'), '') : value;

final _decimal = RegExp(r'^\d{0,9}(\.\d{1,6})?$');

/// Turns typed text into a decimal string for the API, or null if it is not a
/// non-negative number of at most nine whole digits and six decimals.
String? parseDecimal(String text) {
  final s = text
      .replaceAll(RegExp(r'[,\s]'), '')
      .replaceAllMapped(RegExp('[०-९]'), (m) => '${m[0]!.codeUnitAt(0) - 0x966}');
  if (s.isEmpty || !_decimal.hasMatch(s)) return null;
  return s.startsWith('.') ? '0$s' : s;
}

bool isZeroDecimal(String decimal) => !decimal.contains(RegExp('[1-9]'));

/// Time in the market's own zone, always naming the zone.
String formatTime(DateTime time, String marketTimezone, String locale) {
  final (local, zone) = _inZone(time, marketTimezone);
  return '${DateFormat('d MMM y, h:mm a', locale).format(local)} $zone';
}

String formatDay(DateTime time, String marketTimezone, String locale) =>
    DateFormat('d MMM', locale).format(_inZone(time, marketTimezone).$1);

(DateTime, String) _inZone(DateTime time, String timezone) =>
    timezone == 'Asia/Kolkata' || timezone == 'Asia/Calcutta'
    // India has one zone and no daylight saving, so a fixed offset is exact.
    ? (time.toUtc().add(const Duration(hours: 5, minutes: 30)), 'IST')
    : (time.toUtc(), 'UTC');

String? karatLabel(String metal, int fineness) => metal != 'gold'
    ? null
    : const {999: '24K', 916: '22K', 875: '21K', 750: '18K', 585: '14K', 375: '9K'}[fineness];
