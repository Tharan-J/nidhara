import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nidhara/app/nidhara_app.dart';
import 'package:nidhara/shared/widgets/nidhara_logo_mark.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues(<String, Object>{});
  });

  testWidgets('NidharaApp renders Splash screen cleanly', (tester) async {
    await tester.pumpWidget(const ProviderScope(child: NidharaApp()));
    await tester.pump(const Duration(milliseconds: 200));

    expect(find.byType(NidharaLogoMark), findsOneWidget);
    expect(find.bySemanticsLabel('NIDHARA'), findsOneWidget);
    expect(find.text('Your Business. Our Support.'), findsOneWidget);

    await tester.pump(const Duration(seconds: 3));
    await tester.pump(const Duration(milliseconds: 300));
  });

  testWidgets('Splash respects reduced-motion accessibility preference', (
    tester,
  ) async {
    await tester.pumpWidget(
      const ProviderScope(
        child: MediaQuery(
          data: MediaQueryData(disableAnimations: true),
          child: NidharaApp(),
        ),
      ),
    );
    await tester.pump(const Duration(milliseconds: 100));

    expect(find.byType(NidharaLogoMark), findsOneWidget);
    expect(find.text('Your Business. Our Support.'), findsOneWidget);

    await tester.pump(const Duration(seconds: 1));
    await tester.pump(const Duration(milliseconds: 300));
  });
}
