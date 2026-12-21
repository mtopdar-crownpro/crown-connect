import 'package:flutter_test/flutter_test.dart';

import 'support/fake_api.dart';
import 'support/pump_app.dart';

void main() {
  late FakeApi api;
  setUp(() => api = FakeApi());

  Future<void> open(WidgetTester t, [String? tab]) async {
    await pumpApp(t, api);
    await t.tapText('Calculators');
    if (tab != null) await t.tapText(tab);
  }

  group('metal value', () {
    Future<void> fillSpecExample(WidgetTester t) async {
      await t.type('Weight', '10');
      await t.type('Rate (₹)', '7,000');
      await t.type('Purity the rate is for', '1000');
      await t.type('Purity of the item', '916');
    }

    testWidgets('sends the FR-03 example as exact strings and shows the answer', (t) async {
      await open(t);
      await fillSpecExample(t);
      await t.tapText('Calculate');
      expect(api.lastBody('POST /v1/calculations/metal'), {
        'metal': 'gold',
        'weight': '10',
        'weight_unit': 'g',
        'rate': '7000',
        'rate_unit': 'g',
        'reference_fineness': 1000,
        'target_fineness': 916,
        'rate_source': 'manual',
      });
      expect(find.text('₹64,120.00'), findsOneWidget);
      expect(find.text('9.160 g'), findsOneWidget);
      expect(find.text('Rate entered manually'), findsOneWidget);
    });

    testWidgets('fills in a market rate exactly as quoted and names its source', (t) async {
      await open(t);
      await t.choose('Rate source', '916');
      await t.type('Weight', '10');
      await t.tapText('Calculate');
      final body = api.lastBody('POST /v1/calculations/metal');
      expect(body, containsPair('rate', '68339.26'));
      expect(body, containsPair('rate_unit', '10g'));
      expect(body, containsPair('reference_fineness', 916));
      expect(body, containsPair('rate_source', 'feed'));
      expect(body, containsPair('quote_id', 'q-gold-916'));
      expect(
        find.textContaining('Market rate: Sample data (not live), India, as of'),
        findsOneWidget,
      );
    });

    testWidgets('calls the rate manual once it is edited', (t) async {
      await open(t);
      await t.choose('Rate source', '916');
      await t.type('Rate (₹)', '70000');
      await t.type('Weight', '10');
      await t.tapText('Calculate');
      final body = api.lastBody('POST /v1/calculations/metal');
      expect(body['rate_source'], 'manual');
      expect(body, isNot(contains('quote_id')));
    });

    testWidgets('recalculates when another market rate is picked', (t) async {
      await open(t);
      await t.choose('Rate source', '916');
      await t.type('Weight', '10');
      await t.tapText('Calculate');
      await t.choose('Rate source', '999');
      expect(api.to('POST /v1/calculations/metal'), hasLength(2));
      expect(find.text('₹64,120.00'), findsOneWidget);
    });

    testWidgets('removes the old answer when an input changes', (t) async {
      await open(t);
      await fillSpecExample(t);
      await t.tapText('Calculate');
      await t.type('Weight', '11');
      expect(find.text('₹64,120.00'), findsNothing);
    });

    testWidgets('warns when the picked market rate is stale', (t) async {
      api.national[1]['stale'] = true;
      await open(t);
      await t.choose('Rate source', '916');
      expect(find.textContaining('stale or has been replaced'), findsOneWidget);
    });

    testWidgets('does not offer tax-inclusive rates as a base price', (t) async {
      api.national = [
        FakeApi.quote(
          id: 'inc',
          fineness: 916,
          per10g: '70000.00',
          perGram: '7000.00',
          taxBasis: 'tax_inclusive',
        ),
      ];
      await open(t);
      await t.tap(find.text('Rate source'), warnIfMissed: false);
      await t.pumpAndSettle();
      expect(find.textContaining('70,000'), findsNothing);
    });

    testWidgets('refuses zero, negative and impossible inputs without calling the API', (t) async {
      await open(t);
      await t.type('Weight', '0');
      await t.type('Rate (₹)', '-5');
      await t.type('Purity the rate is for', '1001');
      await t.type('Purity of the item', '');
      await t.tapText('Calculate');
      expect(find.text('Enter a number above 0'), findsNWidgets(2));
      expect(find.text('Enter a whole number from 1 to 1000'), findsNWidgets(2));
      expect(api.to('POST /v1/calculations/metal'), isEmpty);
    });
  });

  group('making charge', () {
    testWidgets('percentage of metal value', (t) async {
      await open(t, 'Making charge');
      await t.type('Metal value (₹)', '64120');
      await t.type('Making (%)', '8');
      await t.tapText('Calculate');
      expect(api.lastBody('POST /v1/calculations/making'), {
        'method': 'percentage',
        'metal_value': '64120',
        'percentage': '8',
      });
      expect(find.text('₹5,129.60'), findsWidgets);
    });

    testWidgets('per gram on the chosen weight, sending nothing from other methods', (t) async {
      await open(t, 'Making charge');
      await t.type('Making (%)', '8');
      await t.tapText('Per gram');
      await t.type('Making per gram (₹)', '500');
      await t.tapText('Gross weight');
      await t.type('Gross weight (g)', '10');
      await t.tapText('Calculate');
      expect(api.lastBody('POST /v1/calculations/making'), {
        'method': 'per_gram',
        'per_gram_fee': '500',
        'weight_basis': 'gross',
        'gross_weight_g': '10',
      });
    });

    testWidgets('fixed amount with wastage by weight and a discount', (t) async {
      await open(t, 'Making charge');
      await t.tapText('Fixed amount');
      await t.type('Making amount (₹)', '3000');
      await t.type('Wastage (%), optional', '2');
      await t.tapText('Weight');
      await t.type('Net weight (g)', '10');
      await t.type('Metal rate per gram (₹)', '6412');
      await t.type('Discount on making (₹), optional', '100');
      await t.tapText('Calculate');
      expect(api.lastBody('POST /v1/calculations/making'), {
        'method': 'fixed',
        'fixed_amount': '3000',
        'wastage_percent': '2',
        'wastage_basis': 'weight',
        'net_weight_g': '10',
        'rate_per_gram': '6412',
        'discount': '100',
      });
    });

    testWidgets('rejects a percentage above 100', (t) async {
      await open(t, 'Making charge');
      await t.type('Metal value (₹)', '64120');
      await t.type('Making (%)', '101');
      await t.tapText('Calculate');
      expect(find.text('Enter a number from 0 to 100'), findsOneWidget);
      expect(api.to('POST /v1/calculations/making'), isEmpty);
    });
  });

  group('jewellery price', () {
    Future<void> fillMetal(WidgetTester t) async {
      await t.type('Gross weight (g)', '12');
      await t.type('Metal weight (g)', '10');
      await t.type('Rate (₹)', '7000');
      await t.type('Purity the rate is for', '1000');
      await t.type('Purity of the item', '916');
    }

    testWidgets('sends the FR-05 example and shows tax separately', (t) async {
      await open(t, 'Jewellery price');
      await fillMetal(t);
      await t.tapText('Add stone');
      await t.type('Weight (carat)', '1');
      await t.type('Rate per carat (₹)', '8000');
      await t.type('Making charge (₹), optional', '5000');
      await t.type('Discount (₹), optional', '1000');
      await t.choose('Tax', 'GST 3%');
      await t.tapText('Calculate');
      expect(api.lastBody('POST /v1/calculations/jewellery'), {
        'category': 'gold',
        'gross_weight_g': '12',
        'metal_lines': [
          {
            'metal': 'gold',
            'weight_g': '10',
            'fineness': 916,
            'rate': '7000',
            'rate_unit': 'g',
            'reference_fineness': 1000,
          },
        ],
        'stone_lines': [
          {'carat': '1', 'rate_per_carat': '8000'},
        ],
        'making': '5000',
        'discount': '1000',
        'tax_lines': [
          {'name': 'GST', 'rate_percent': '3'},
        ],
      });
      expect(find.text('₹76,120.00'), findsOneWidget);
      expect(find.text('GST 3%'), findsWidgets);
      expect(find.text('₹2,283.60'), findsOneWidget);
      expect(find.text('₹78,403.60'), findsOneWidget);
      expect(find.textContaining('Indicative estimate only'), findsOneWidget);
    });

    testWidgets('adds no tax unless asked', (t) async {
      await open(t, 'Jewellery price');
      await fillMetal(t);
      await t.tapText('Calculate');
      expect(api.lastBody('POST /v1/calculations/jewellery'), isNot(contains('tax_lines')));
    });

    testWidgets('prices stones by piece', (t) async {
      await open(t, 'Jewellery price');
      await fillMetal(t);
      await t.tapText('Add stone');
      await t.tapText('Piece');
      await t.type('Number of pieces', '4');
      await t.type('Rate per piece (₹)', '250');
      await t.tapText('Calculate');
      expect(api.lastBody('POST /v1/calculations/jewellery')['stone_lines'], [
        {'quantity': '4', 'rate_per_piece': '250'},
      ]);
    });

    testWidgets('needs a rate for every stone before calling the API', (t) async {
      await open(t, 'Jewellery price');
      await fillMetal(t);
      await t.tapText('Add stone');
      await t.type('Weight (carat)', '1');
      await t.tapText('Calculate');
      expect(find.text('Enter a number, 0 or more'), findsOneWidget);
      expect(api.to('POST /v1/calculations/jewellery'), isEmpty);
    });

    testWidgets('sends every metal line and drops a removed one', (t) async {
      await open(t, 'Jewellery price');
      await fillMetal(t);
      await t.tapText('Add metal');
      await t.choose('Metal', 'Silver', at: 1);
      await t.type('Metal weight (g)', '1', at: 1);
      await t.type('Rate (₹)', '92', at: 1);
      await t.type('Purity the rate is for', '999', at: 1);
      await t.tapText('Calculate');
      final body = api.lastBody('POST /v1/calculations/jewellery');
      expect(body['category'], 'mixed');
      expect(body['metal_lines'], hasLength(2));

      await t.ensureVisible(find.byTooltip('Remove').first);
      await t.pumpAndSettle();
      await t.tap(find.byTooltip('Remove').first);
      await t.pumpAndSettle();
      await t.tapText('Calculate');
      final lines = api.lastBody('POST /v1/calculations/jewellery')['metal_lines'] as List;
      expect(lines.single, containsPair('metal', 'silver'));
    });

    testWidgets('explains a weight mismatch reported by the API', (t) async {
      api.overrides['POST /v1/calculations/jewellery'] = (_) async =>
          FakeApi.error(422, 'CALCULATION_INVALID', field: 'metal_lines');
      await open(t, 'Jewellery price');
      await fillMetal(t);
      await t.tapText('Calculate');
      expect(find.text("Metal weight can't be more than the gross weight."), findsOneWidget);
    });
  });

  testWidgets('keeps typed values when switching calculators', (t) async {
    await open(t);
    await t.type('Weight', '10');
    await t.tapText('Making charge');
    await t.tapText('Metal value');
    expect(find.text('10'), findsOneWidget);
  });
}
