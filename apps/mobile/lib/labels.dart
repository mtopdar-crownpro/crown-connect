import 'package:flutter/widgets.dart';

import 'api/client.dart';
import 'api/models.dart';
import 'format.dart';
import 'l10n/app_localizations.dart';

/// Translated names for the codes the API uses.
extension Labels on AppLocalizations {
  String metalName(String metal) => switch (metal) {
    'gold' => metalGold,
    'silver' => metalSilver,
    'platinum' => metalPlatinum,
    _ => metal,
  };

  String unitName(String unit) => switch (unit) {
    'g' => unitG,
    '10g' => unit10g,
    'kg' => unitKg,
    'troy_oz' => unitTroyOz,
    _ => unit,
  };

  String rateTypeName(String type) => switch (type) {
    'bid' => rateBid,
    'ask' => rateAsk,
    'indicative' => rateIndicative,
    _ => type,
  };

  String purity(Quote q) => ['${q.fineness}', ?karatLabel(q.metal, q.fineness)].join(' · ');

  String basis(Quote q) =>
      '${rateTypeName(q.rateType)} · ${q.taxInclusive ? taxInclusive : taxExclusive}';

  String describeError(ApiException e) => switch (e.code) {
    ApiException.offline => errOffline,
    ApiException.unauthenticated => errSignInAgain,
    'FORBIDDEN' => errForbidden,
    'INVALID_CREDENTIALS' => errCredentials,
    'ACCOUNT_EXISTS' => errAccountExists,
    'VALIDATION_FAILED' => e.fields.contains('email') ? enterEmail : errCheckInput,
    'CALCULATION_INVALID' => switch (e.fields.firstOrNull) {
      'metal_lines' => errMetalOverGross,
      'stone_lines' => errStonesOverGross,
      'discount' => errDiscountTooBig,
      'net_weight_g' => errNetOverGross,
      _ => errCheckInput,
    },
    _ => errServer,
  };
}

extension ContextL10n on BuildContext {
  AppLocalizations get l10n => AppLocalizations.of(this);
  String get localeName => Localizations.localeOf(this).languageCode;
}
