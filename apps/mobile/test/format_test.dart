import 'package:crown_connect/config.dart';
import 'package:crown_connect/format.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:intl/date_symbol_data_local.dart';

void main() {
  setUpAll(initializeDateFormatting);

  group('formatMoney', () {
    test('groups rupees the Indian way', () {
      expect(formatMoney('12345678.90'), '₹1,23,45,678.90');
      expect(formatMoney('64120.00'), '₹64,120.00');
      expect(formatMoney('92.01'), '₹92.01');
    });
    test('always shows at least two decimals and drops only surplus zeros', () {
      expect(formatMoney('7000'), '₹7,000.00');
      expect(formatMoney('6412.000000'), '₹6,412.00');
      expect(formatMoney('6418.418418'), '₹6,418.418418');
    });
    test('keeps digits a double would lose', () {
      expect(formatMoney('99999999999999999.99'), '₹99,99,99,99,99,99,99,999.99');
    });
    test('names other currencies by code with thousands grouping', () {
      expect(formatMoney('1234567.5', currency: 'USD'), 'USD 1,234,567.50');
    });
  });

  group('parseDecimal', () {
    test('accepts Indian commas and Devanagari digits', () {
      expect(parseDecimal(' 1,00,000.50 '), '100000.50');
      expect(parseDecimal('१२.५'), '12.5');
      expect(parseDecimal('.5'), '0.5');
    });
    test('rejects text, negatives and numbers too large for the API', () {
      for (final bad in ['', 'abc', '-1', '1.2.3', '1e5', '1000000000', '1.1234567']) {
        expect(parseDecimal(bad), isNull, reason: bad);
      }
    });
    test('isZeroDecimal recognises zero in any spelling', () {
      expect(isZeroDecimal('0.00'), isTrue);
      expect(isZeroDecimal('0.01'), isFalse);
    });
  });

  group('formatTime', () {
    final t = DateTime.parse('2026-12-21T20:00:00Z');
    test('shows Indian markets in IST, with the zone named', () {
      expect(formatTime(t, 'Asia/Kolkata', 'en'), '22 Dec 2026, 1:30 AM IST');
    });
    test('falls back to labelled UTC for a zone it does not know', () {
      expect(formatTime(t, 'Asia/Dubai', 'en'), '21 Dec 2026, 8:00 PM UTC');
    });
  });

  test('karatLabel names the common gold purities only', () {
    expect(karatLabel('gold', 916), '22K');
    expect(karatLabel('gold', 900), isNull);
    expect(karatLabel('silver', 916), isNull);
  });

  group('resolveApiBaseUrl', () {
    final page = Uri.parse('https://shop.example/crown/index.html?x=1#/rates');
    test('uses an absolute address as given, without a trailing slash', () {
      expect(
        resolveApiBaseUrl('https://api.example/crown/', page).toString(),
        'https://api.example/crown',
      );
    });
    test('resolves a path against the site that served the page', () {
      expect(resolveApiBaseUrl('/crown', page).toString(), 'https://shop.example/crown');
    });
    test('rejects a path when there is no web page to resolve against', () {
      expect(() => resolveApiBaseUrl('/crown', Uri.parse('file:///')), throwsArgumentError);
    });
  });
}
