import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../api/client.dart';
import '../labels.dart';
import '../state/app_state.dart';
import '../widgets/common.dart';

class AccountScreen extends StatelessWidget {
  const AccountScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final state = AppScope.of(context);
    final signOut = OutlinedButton(onPressed: state.signOut, child: Text(l10n.signOut));
    return PageBody(
      maxWidth: 480,
      children: switch (state.session) {
        SessionStatus.loading => const [Loading()],
        SessionStatus.unavailable => [
          Notice(l10n.accountUnavailable, kind: NoticeKind.error, onRetry: state.restoreSession),
          signOut,
        ],
        SessionStatus.signedIn => [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(state.user!.fullName, style: Theme.of(context).textTheme.titleLarge),
                  Text(state.user!.email),
                ],
              ),
            ),
          ),
          signOut,
        ],
        SessionStatus.signedOut => const [_AuthForm()],
      },
    );
  }
}

class _AuthForm extends StatefulWidget {
  const _AuthForm();

  @override
  State<_AuthForm> createState() => _AuthFormState();
}

class _AuthFormState extends State<_AuthForm> {
  final _form = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _email = TextEditingController();
  final _phone = TextEditingController();
  final _password = TextEditingController();
  bool _registering = false;
  bool _consent = false;
  bool _showPassword = false;
  bool _busy = false;
  ApiException? _error;

  @override
  void dispose() {
    for (final c in [_name, _email, _phone, _password]) {
      c.dispose();
    }
    super.dispose();
  }

  void _setMode(bool registering) => setState(() {
    _registering = registering;
    _error = null;
    _form.currentState?.reset();
  });

  Future<void> _submit() async {
    if (_busy || !_form.currentState!.validate()) return;
    final state = AppScope.of(context);
    setState(() {
      _busy = true;
      _error = null;
    });
    final email = _email.text.trim();
    final phone = _phone.text.trim();
    try {
      if (_registering) {
        await state.register(
          email: email,
          password: _password.text,
          fullName: _name.text.trim(),
          phone: phone.isEmpty ? null : phone,
          language: context.localeName,
          marketingConsent: _consent,
        );
      } else {
        await state.signIn(email, _password.text);
      }
      TextInput.finishAutofillContext();
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e);
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final action = _registering ? l10n.register : l10n.signIn;
    return Form(
      key: _form,
      child: AutofillGroup(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 16,
          children: [
            Text(l10n.accountIntro),
            ChoiceRow(
              value: _registering,
              options: [(false, l10n.signIn), (true, l10n.register)],
              onChanged: _setMode,
            ),
            if (_registering)
              TextFormField(
                controller: _name,
                decoration: InputDecoration(labelText: l10n.fullName),
                autofillHints: const [AutofillHints.name],
                textInputAction: TextInputAction.next,
                maxLength: 120,
                buildCounter: _noCounter,
                validator: (v) => v!.trim().isEmpty ? l10n.required : null,
              ),
            TextFormField(
              controller: _email,
              decoration: InputDecoration(labelText: l10n.email),
              keyboardType: TextInputType.emailAddress,
              autocorrect: false,
              autofillHints: const [AutofillHints.email],
              textInputAction: TextInputAction.next,
              validator: (v) => RegExp(r'^[^\s@]+@[^\s@]+\.[^\s@]+$').hasMatch(v!.trim())
                  ? null
                  : l10n.enterEmail,
            ),
            if (_registering)
              TextFormField(
                controller: _phone,
                decoration: InputDecoration(labelText: l10n.phoneOptional),
                keyboardType: TextInputType.phone,
                autofillHints: const [AutofillHints.telephoneNumber],
                textInputAction: TextInputAction.next,
                maxLength: 20,
                buildCounter: _noCounter,
              ),
            TextFormField(
              controller: _password,
              decoration: InputDecoration(
                labelText: l10n.password,
                helperText: _registering ? l10n.passwordHint : null,
                suffixIcon: IconButton(
                  tooltip: _showPassword ? l10n.hidePassword : l10n.showPassword,
                  onPressed: () => setState(() => _showPassword = !_showPassword),
                  icon: Icon(_showPassword ? Icons.visibility_off : Icons.visibility),
                ),
              ),
              obscureText: !_showPassword,
              maxLength: 128,
              buildCounter: _noCounter,
              autofillHints: [_registering ? AutofillHints.newPassword : AutofillHints.password],
              onFieldSubmitted: (_) => unawaited(_submit()),
              validator: (v) => v!.isEmpty
                  ? l10n.required
                  : _registering && v.length < 8
                  ? l10n.enterPassword8
                  : null,
            ),
            if (_registering)
              CheckboxListTile(
                value: _consent,
                onChanged: (v) => setState(() => _consent = v!),
                title: Text(l10n.marketingConsent),
                controlAffinity: ListTileControlAffinity.leading,
                contentPadding: EdgeInsets.zero,
              ),
            if (_error != null) ErrorNotice(_error!),
            FilledButton(onPressed: _busy ? null : _submit, child: Text(action)),
          ],
        ),
      ),
    );
  }

  static Widget? _noCounter(
    BuildContext context, {
    required int currentLength,
    required int? maxLength,
    required bool isFocused,
  }) => null;
}
