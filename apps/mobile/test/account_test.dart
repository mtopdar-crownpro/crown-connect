import 'package:crown_connect/api/token_store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_api.dart';
import 'support/pump_app.dart';

void main() {
  late FakeApi api;
  setUp(() => api = FakeApi());

  Future<void> open(WidgetTester t) async {
    await pumpApp(t, api);
    await t.tapText('Account');
  }

  Future<void> submit(WidgetTester t, String label) async {
    final button = find.widgetWithText(FilledButton, label);
    await t.ensureVisible(button);
    await t.pumpAndSettle();
    await t.tap(button);
    await t.pumpAndSettle();
  }

  testWidgets('signs in and out', (t) async {
    await open(t);
    await t.type('Email', ' asha@example.com ');
    await t.type('Password', 'secret-pass');
    await submit(t, 'Sign in');
    expect(api.lastBody('POST /v1/auth/login'), {
      'email': 'asha@example.com',
      'password': 'secret-pass',
    });
    expect(find.text('Asha Verma'), findsOneWidget);

    await t.tapText('Sign out');
    expect(find.text('Asha Verma'), findsNothing);
    expect(api.tokens.value, isNull);
  });

  testWidgets('says when the password is wrong and keeps the email', (t) async {
    api.overrides['POST /v1/auth/login'] = (_) async => FakeApi.error(401, 'INVALID_CREDENTIALS');
    await open(t);
    await t.type('Email', 'asha@example.com');
    await t.type('Password', 'nope');
    await submit(t, 'Sign in');
    expect(find.text('Email or password is incorrect.'), findsOneWidget);
    expect(find.text('asha@example.com'), findsOneWidget);
  });

  testWidgets('registers, with marketing consent off unless ticked', (t) async {
    await open(t);
    await t.tapText('Create account');
    await t.type('Full name', 'Asha Verma');
    await t.type('Email', 'asha@example.com');
    await t.type('Password', 'secret-pass');
    await submit(t, 'Create account');
    expect(api.lastBody('POST /v1/auth/register'), {
      'email': 'asha@example.com',
      'password': 'secret-pass',
      'full_name': 'Asha Verma',
      'language': 'en',
      'marketing_consent': false,
    });
    expect(find.text('Asha Verma'), findsOneWidget);
  });

  testWidgets('checks the registration form before sending it', (t) async {
    await open(t);
    await t.tapText('Create account');
    await t.type('Email', 'not-an-email');
    await t.type('Password', 'short');
    await submit(t, 'Create account');
    expect(find.text('Required'), findsOneWidget);
    expect(find.text('Enter a valid email address'), findsOneWidget);
    expect(find.text('Use at least 8 characters'), findsOneWidget);
    expect(api.to('POST /v1/auth/register'), isEmpty);
  });

  testWidgets('says when the email already has an account', (t) async {
    api.overrides['POST /v1/auth/register'] = (_) async => FakeApi.error(409, 'ACCOUNT_EXISTS');
    await open(t);
    await t.tapText('Create account');
    await t.type('Full name', 'Asha Verma');
    await t.type('Email', 'asha@example.com');
    await t.type('Password', 'secret-pass');
    await submit(t, 'Create account');
    expect(find.textContaining('already exists'), findsOneWidget);
  });

  testWidgets('restores the account, with a retry when it starts offline', (t) async {
    api.tokens.value = const Tokens('a', 'r');
    api.offline = true;
    await open(t);
    expect(find.textContaining("your account couldn't be loaded"), findsOneWidget);
    api.offline = false;
    await t.tapText('Try again');
    expect(find.text('Asha Verma'), findsOneWidget);
  });
}
